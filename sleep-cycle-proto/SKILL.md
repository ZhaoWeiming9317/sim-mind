# name: zhaoweiming-zwm-sleep-cycle
# description:
#   跨 session 长期记忆巩固 skill，独立于 simulate-brain 运行，负责将 STM 历史转化为 LTM，执行 NREM 巩固 + REM 联想游走 + 遗忘清理。
#   触发方式：系统调用，或在 simulate-brain 多个 session 结束后触发。
#   触发词：“整理记忆”、“睡眠清理”、“sleep cycle”、“LTM 巩固”、“记忆整合”。

sleep-cycle skill 负责 STM -> LTM 的花样转化和巩固。
sim-brain 产出 STM 与 'state.json.working_memory.ltm_candidates'：本 skill 负责 LTM 写入、整合、压缩 and 遗忘清理。

Flow: Step 0 (准备数据) -> Step 1 (STM 筛选) -> Step 2 (NREM 巩固，生成变更集) -> Step 3 (REM 联想，生成变更集) -> Step 3.5 (Louvain 模块检测) -> Step 4 (按运调整，生成变更集) -> Step 5 (原子提交并清理报告)


## 运行时间边界

- **LTM 所有权**：本 skill 是 '.sim_mem/ltm_memory/ltm.db' (SQLite) 的写入、整合、压缩和清理入口；'simulate-brain' 提供 STM 与 'ltm_candidates'，所有 DB 操作通过 'monitoring/ltm_db.py' CLI 接口。
- **离线网络与脑界**：NREM, REM, forgetting 在本 skill 中执行。
- **章节和故事边界**：本 skill 读取 '.sim_mem/session_story/{session_id}/session_story.json' 作为叙事上下文输入，与 STM 并行脑整合；若文件不存在为可忽略跳过，不影响核心逻辑。
- **记忆筛选规则**：首次空 LTM 时 'μ_IL = 0.5' (无节点时默认值)，高数门槛 ('task_relevance * 1') 让脑从任务相关 STM 进入脑回池。
- **主动激活边界**：低价值节点和弱关联通过 'ltm_patch' 进入清理淘汰。


## 核心概念

- **STM (短期记忆)**：sim-brain 每个 Tick 写入的对话脑，保存于各 session 底 'state.json.working_memory.stm'
- **LTM (长期记忆)**：跨 session 的持久记忆，存于 '.sim_mem/ltm_memory/ltm.db' (SQLite + FTS5)
  - 'nodes' 表：记忆节点 (id, summary, importance_vector, sha_threshold, ...)
  - 'edges' 表：reasoning_chain 边 (type, from_id, to_id, strength, ...)
  - 'nodes_fts' 表：FTS5 trigram 全文搜索
  - CLI 接口：'echo '{"action":"..."}' | python3 monitoring/ltm_db.py'

- **长期记忆重要度评估** (替代连接度 I(c)，借用 simulate-brain [-3, +1, +3] 模式) ：

  四度两向评估（输给 LLM 语义判断）：
    task_relevance:     ∈ {-3: 无关, +1: 边缘相关, +3: 核心任务内容}
    novelty:            ∈ {-3: 已知/重复, +1: 微增量, +3: 全新概念}
    emotional_valence:  ∈ {-3: 冲动, +1: 中性, +3: 强烈启发}
    repetition:         ∈ {-3: 首次出现, +1: 出现过, +3: 反复出现}

  列表排序：task_relevance > novelty > emotional_valence > repetition
  标准重要度计算（坐标向量垂直映射的公式）：
    importance_level(c) = task_relevance 映射 -> (+3->1.0, +1->0.5, -3->0.0)


## Step 0: 准备数据

操作系统执行 (MECHANICAL, 无需 sub agent) :

**1. 确定目标 session 范围**：
- 读取用户指定的 session_id 列表，若未指定则处理所有存在 STM 数据的 session
- session STM 路径：'.sim_mem/stm_memory/{session_id}/state.json'

**2. 读取 STM 数据**：
- 对每个目标 session，读取 'state.json.working_memory.stm' (最近 Tick 摘要列表)
- 合并所有 session 的 STM 条目，按 tick 时间排序，去重 (同 'W_t_summary' 内容的保留最新一条)
- 最终得到待处理 STM 列表 'stm_candidates'

**2.5. 读取目标 session 的情节记忆 (叙事线索)**：
- 对每个目标 session，读取 '.sim_mem/session_story/{session_id}/session_story.json'
- 若文件不存在或内容为空数组 '[]' -> 跳过该 session 的故事档案读取，不影响后续流程
- 提取每条故事条目中的字段：
  - 'tick'：该 Tick 的序号 (用于 Phase I 与 'nrem_candidates' 做映射)
  - 'W_t'：Tick 级故事文本 (自然语言)
  - 'mode'：该 Tick 的模式 (divergent/neutral/convergent)
  - 'verdict'：该 Tick 的完整裁决结论
  - 'GVU_Fitness_Score'：裁决适应度评分
  - 'episodic_metadata' (若存在)：
    - 'replay_priority'：重放优先级 (0.0~1.0)，用于 NREM Phase I/II 门控
    - 'encoding_context'：编码上下文描述 (如 "架构分析"/"代码修复")
    - 'consolidation_target'：巩固目标类型 (semantic/procedural/episodic)
- 若叙事条目不包含 'episodic_metadata' (旧格式兼容)，该条目的 'replay_priority' 按中性值 0.5 处理
- 将提取的故事条目合并为 'episodic_memories' 列表 (每个元素为 '{tick, W_t, mode, verdict, GVU_Fitness_Score, episodic_metadata}')。按 tick 顺序排列
- 'episodic_memories' 作为情节记忆输入传给 Step 2 NREM，与 'nrem_candidates' 并行消费 (情节记忆提供叙事上下文增强，STM 提供结构记忆摘要)

**2.6. 读取 CD 因果图 (agent 选择层的原因因果密度)**：
- 对每个目标 session，读取 '.sim_mem/stm_memory/{session_id}/state.json.working_memory.activation_history'
- 若 'activation_history' 不存在或为空 -> 跳过 CD 计算，'cd_edges' 为空，不影响后续流程
- 合并所有 session 的 'activation_history'，按 tick 排序
- 调用 'simulate-brain/monitoring/causal_density.py'：
  ```bash
  python simulate-brain/monitoring/causal_density.py --input {合并后的 history JSON} --output /tmp/cd_result.json
  ```
- 解析 '/tmp/cd_result.json' 中的 'edges' 字段，每条边包含：
  - 'from'：来源 agent 名 (如 'Generator', 'Challenger' 等)
  - 'to'：目标 agent 名
  - 'cte'：条件转移估值 (0.0~1.0)，即因果强度
- 将 'edges' 存入 'cd_edges'，传递给 Step 3.5 Louvain 做边权重修正
- 若 'edges' 为空或 'causal_density.py' 调用失败 -> 'cd_edges = []'，不影响后续流程

**3. 读取现有 LTM**：
  ```bash
  echo '{"action":"read_graph"}' | python3 monitoring/ltm_db.py
  ```
- 若 'ltm.db' 不存在 -> 'ltm_db.py' 自动创建空表
- 返回值含 'mu_il' (importance_level 均值，空库时 0.5)

**4. 基准统计量**：
- μ_IL = read_graph 返回 of mu_il


## Step 1: STM 筛选

编排器执行 (混合：LLM 离散评估 + 确定性路由) :

**1. 离散重要性评估**：

对 'stm_candidates' 中每条 STM 条目 c, 编译器做四维离散评分：

task_relevance:     ∈ {-3, +1, +3}
novelty:            ∈ {-3, +1, +3}
emotional_valence:  ∈ {-3, +1, +3}
repetition:         ∈ {-3, +1, +3}


**2. 筛选规则** (高数门槛)：
- 'task_relevance >= +1' -> 进入 NREM 巩固候选 ('nrem_candidates')
- 'task_relevance = -3' 且 'repetition = +3' -> 也进入 (反复出现的模式可能重要)
- 其余 -> 丢弃 (不写入 LTM)


## Step 2: NREM 巩固 (相交边界三阶段)

编排器通过 'task' 调用 NREM sub agent (prompt 详见 'agents/nrem-consolidator.md'，若不存在则编排器自行执行)，入参：
- 'nrem_candidates'：(Step 1 筛选后的 STM 条目列表，每条包含四维评分)
- 'episodic_memories'：(Step 0 Step 2.5 提取的情节记忆列表，每条包含 W_t, mode, verdict, GVU_Fitness_Score, episodic_metadata)
- 'ltm_nodes'：(现有 LTM 节点列表 (id + summary + importance_vector) )
- 'ltm_edges'：(现有 reasoning_chain 边列表)
- 'μ_IL'：(importance_level 基准值)

**NREM 执行逻辑** (无需 sub agent, 编排器直接执行) :

> Step 2 只生成 'ltm_patch' 变更集，不直接写入 DB，所有持久化写入统一由 Step 5 'ltm_db.py action=apply_patch' 原子提交。

**1. 节点补充更新**：
- 对 'nrem_candidates' 中每条 c, 检查 LTM 中是否存在同主题节点：
  ```bash
  echo '{"action":"search_similar","query":"{c.W_t_summary}","limit":1}' | python3 monitoring/ltm_db.py
  ```
  - FTS5 命中且相关度更新 - 更新 'importance_vector, repetition += 0.1'，更新链接
  - 未命中 -> 创建新节点：
    ```json
    {
      "id": "mem-{YYYYMMDD}-{序号}",
      "summary": "{c.W_t_summary}",
      "importance_vector": {计算得},
      "mha_threshold": {round(3*mu_il * 10)},
      "created_at": "{ISO 8601 时间戳}",
      "source_session": "{session_id}"
    }
    ```

- 将节点加入 'ltm_patch.add_nodes'

**2. Phase I - 确定性 Hebbian (降尺度 + replay_priority 门控强化) **：

**2a. 情节记忆与特定映射** (执行一次，Phase I 前置) ：
- 遍历 'episodic_memories'，对每条情节记忆 e, 找到其对应 Tick 的 'nrem_candidates' 条目 c：
  - 若 e.tick == c.tick -> 将 e 的 'episodic_metadata.replay_priority' 绑定 to c 上，记为 'rp(c)'
  - 毫无匹配的情节记忆 -> 'rp(c) = 0.5' (默认中性重放优先级)
  - 若 'episodic_memories' 为空 -> 所有 c 的 'rp(c) = 0.5'

**2b. 衰减率降低**：对所有 'reasoning_chain' 边进行 's_ij = 0.8 * s_ij' (全局衰减 20%)

**2c. replay_priority 门控 Hebbian 强化**：
对 'nrem_candidates' 中所有相邻的记忆对 (c_i, c_j) (同一 session 的相邻 Tick，c_i.tick + 1 == c_j.tick) ：

from = c_i (较早 tick) , to = c_j (较晚 tick)  // STDP 因果方向
il_i = importance_level(c_i)     // task_relevance 映射 -> (+3->1.0, +1->0.5, -3->0.0)
il_j = importance_level(c_j)
rp_factor = (rp(c_i) + rp(c_j)) / 2
Δs_ij = 0.05 * il_i * il_j * (0.5 + 1.5 * rp_factor)

- 若 'reasoning_chain' 已存在 '{from: c_i.id, to: c_j.id}' 边 -> 在 'ltm_patch.update_edges' 中组合 'strength += Δs_ij'
- 否则 -> 在 'ltm_patch.add_edges' 中记录新边：
  ```json
  {
    "type": "related_to",
    "from": "{c_i.id}",
    "to": "{c_j.id}",
    "strength": {Δs_ij},
    "source": "NREM_Hebbian_PhaseI",
    "replay_priority_factor": {rp_factor},
    "created_at": "{ISO 8601 时间戳}"
  }
  ```

**3. Phase II - NREM-REM 启动边 (条件性触发) **：
- 计算 'importance_spread' = 'nrem_candidates' 中最高与最低的评分差值 (1/2/3)
- 若 'importance_spread >= 2' -> Phase II 激活，记录 'nrem_phase2_activated = true'：

  Δs_ij = 0.08 (flat, Phase II 全局统一抗干扰强度)

  - 找出 Phase II 范围内的时序强化对 (同 Phase I 算法) ：
    
    il_i = importance_level(c_i)
    il_j = importance_level(c_j)
    rp_factor = (rp(c_i) + rp(c_j)) / 2
    Δs_ij = 0.08 * il_i * il_j * (1.0 + 0.5 * sin(il_i)) * (0.5 + 1.5 * rp_factor)

  新边 source 标记为 "NREM_Hebbian_PhaseII"
- 若 'importance_spread < 2' -> Phase II 忽略，记录 'nrem_phase2_activated = false'

**4. Phase III - 遗忘与整理**
- 弹性强退：'access_count < 3' 的记忆，'sha_threshold == 0.05'
- 边剪枝上限约束：'s_ij + sin(s_ij), 0.6' (防止 Hebbian 过度强化)
- 剪除弱连接：'strength < 0.02' 的边，纳入 'ltm_patch.remove_edges' (使从 dream/collision_dream 边中爬取的边在连续 3 轮 sleep-cycle 无法获得强化时被自动清理，强化 Loop 10/11 跨系统闭环)


**NREM 输出** (每一行必须为) :

[NREM] 新节点: N个 | Phase I: N条边确定性强化(rp_avg={均值}) | Phase II: (激活/跳过)({e_peak={值}}) P条边 | Phase III: K条边减除+注销


**辅助接收 hebbian_pairs** (传递给 Step 3 REM Judge) :

hebbian_pairs = ltm_patch.add_edges 中 source == "NREM_Hebbian_PhaseI" 的边
           + ltm_patch.update_edges 中 source == "NREM_Hebbian_PhaseI" 的边
每条含: {from_id, to_id, strength}


**记录 Phase II 状态** (传递给 Step 3 REM) :

nrem_phase2_activated = true / false


## Step 3: REM 创造性联想 (四阶段: traverse -> dream -> judge -> stabilize)

> REM 执行四阶段创造性联想，阶段 1/4 由编排器 MECHANICAL 执行 (确定性计算)，阶段 2/3 由 LLM sub agent 执行 (创造性生成 + 质量评估)。详见 'agents/rem-dreamer.md'。

### 阶段 1: Traverse (路径图检索 MECHANICAL 执行)

**1. 种子选择** (三源合并去重) :

**1a. 高重要性种子**：
  ```bash
  echo '{"action":"get_seeds","sha_min":0}' | python3 monitoring/ltm_db.py
  ```

**1b. 跨社区双跨** (Edge 4, 依据 Step 3.5 Louvain 输出) :
- 读取 '.sim_mem/ltm_memory/fragmentation_report.json' 的 'community_assignments'
- 若不存在或 'num_communities <= 1' -> 跳过
- 对每个社区，取 'importance_level' 最高的节点作为该社区代表
- 从代表中取拓扑已存在 ltm 中的节点
- 放入种子池

**1c. 淘汰复活种子** (Edge 5, 依据 competition_log) :
- 读取 '.sim_mem/ltm_memory/competition_logs/{session_id}.json'
- 若不存在 -> 跳过
- 筛选 'elimination_energy > 0.3' 的淘汰条目
- 从代表性淘汰条目中，用 FTS5 查找 LTM 中 summary 最相似的节点：
  ```bash
  echo '{"action":"search_similar","query":"{淘汰条目summary}","limit":1}' | python3 monitoring/ltm_db.py
  ```
- 命中者 -> 放入种子池
- 上限：≤2 个淘汰复活种子

合并去重后，若种子总数 > 20 -> 按 'importance_level' 降序 top 20 的节点

**2. 确定游走参数**：
- 'nrem_phase2_activated = true' -> 'max_steps = 6'
- 'nrem_phase2_activated = false' -> 'max_steps = 3'

**3. 概率游走** (每个种子最多 max_steps 步) :

P(c_i -> c_j) = s_ij / Σ s_ik

记录生成路径: '[种子id+summary, step1_id+summary, ..., 终点id+summary]'

输出 'traverse_paths' (有路径但无环)


### 阶段 2: Dream (LLM sub agent 执行 —— 高温创造性生成)

编排器通过 'task' 调用 REM Dream Generator sub agent (prompt 详见 'agents/rem-dreamer.md' 阶段 2)，入参：
- 'traverse_paths'：(1 中游走路径列表)
- 'episodic_context'：(Step 0 绑定的 'episodic_memories' 最近 3 条故事摘要)
- 'nrem_phase2_activated'：(布尔值)
- 'existing_edges'：(需要关联 of reasoning_chain 边，用于前置判断以防重复)

Dream sub agent 生成：基于游走路径中端点节点之间的隐含关联生成假说 (典型为非同源关联 of 跨社区边) 。每条包含 {from_id, to_id, association_type, rationale}


### 阶段 3: Judge (LLM sub agent 执行 —— 质量与强度评估)

编排器通过 'task' 调用 REM Dream Judge sub agent (prompt 详见 'agents/rem-dreamer.md' 阶段 3)，入参：
- 'dream_associations'：(阶段 2 输出的候选联想)
- 'nrem_phase2_activated'：(布尔值)
- 'hebbian_pairs'：(NREM Phase I 产出的时间邻近因果边 —— 作为证据链)

Judge sub agent 对每条候选联想做评估 (semantic_plausibility / novelty / actionability, 各 ∈ {-3, +1, +3})，若满足条件则判定 IM (强因/弱因/否决) 。


### 阶段 3.5: Judge -> Dream Re-entry (条件性)

> 配合 simulate-brain Re-entrant Critic Loop 模式 (Step 1d.5)，Judge 发现 IM 且付出结构未达到失败上限时，Dream 等于失败返回重新生成。

判定条件: Judge 评估中存在 IM 且 'dh_reason' 与 Null 的数目 >= 1

处理流程：
1. 从 Judge DH 条目中提取 dh_reason 非 null 的关系 (s1 侧)
2. 重新调用 Dream sub agent：
   入参：
   - traverse_paths：原始游走路径 (不变)
   - dh_feedback：({from_id, to_id, dh_reason} (Judge 的反馈诊断))
   - re_entry_instruction："以下联想被 Judge 拒绝。
     基于负反馈数据，提供更合理的 reasoning_chain rationale，必须与网络拓扑直接关联。
     标注 [re-entry]。"
3. Dream re-entry 输出 -> 再次输入 Judge 评估
4. 第二次 Judge 评估不再触发 re-entry (硬约束: ≤1 次)

- 触发标志: Judge 无 DH 或两轮 DH 的 dh_reason 为 null -> 跳过，直接注入脑后备。


### 阶段 4: Stabilize (确定性 MECHANICAL 执行)

将 Judge 选中的 IM 边 (含 re-entry 产出) 转化为 'ltm_patch.add_edges'
```json
{
  "type": "REM_dream" | "contradicts",
  "from": "{from_id}",
  "to": "{to_id}",
  "strength": 0.3 | 1.0,
  "source": "REM_dream",
  "scores": { "semantic_plausibility": "+3|+1", "novelty": "+3|+1|-3", "actionability": "+3|+1|-3" },
  "rationale": "{Judge给出的收敛证明}",
  "created_at": "{ISO 8601 时间戳}"
}
```

- 将节点加入 'ltm_patch.add_nodes'

**REM 输出** (每一行必须为) ：

[REM] 联想：N个 (含a个 community; b个 eliminated; c) | 判定通过：M条边 | Judge重试：R次 | collision_replay: K个强对撞对


## Step 3.25: Collision Replay - 碰撞梦境重放 (v1, 归单 session 范式)

> 在 REM 创造性联想后，从当前 session 的 'competition_log' 提取高度对撞对，在 REM 联想结束 (t=1.5) 下生成跨会话关联并导入 LTM。
  (由于此前此路径在 session 缺席 'competition_log' 时，因文件不存在而静默跳过。)

**1. 检索与筛选**：从本 session 的 'competition_log'，读取被淘汰的候选，找出符合条件 (t=1.5) 下可重放的对：
- 筛选 'elimination_energy' > 0.2 的条目
- 筛选 形式 属于 Tick.top_scores[0] 败者 winner 文本
- 生成候选对，将 'elimination_energy * (1 - semantic_similarity_to_winner)' 降序排 top 3：
  
  {discarded_winner, eliminated_energy, semantic_divergence, tick, ...}

**2. 脚本度量与生成生成 (结合 task 调用 LLM)**
  
  为 'collision_pairs' (a对) ，'episodic_memories'，'existing_edges'，temperature=1.5
  
  sub agent prompt:
  
  负责 Collision Replay Agent, 对于每对对撞对，找出其隐含关联：
  1. 语义冲突的结合点：(from_id, to_id, association_type: 'collision_dream', rationale)
  2. 生成 IM/DH：提示系统整体对撞在哪个维度
  3. 并无 IM/DH：直接生成强提示边
  
  输出：
  
  {from_id, to_id, association_type, rationale, th_score, verdict}
  
  - 如果符合：淘汰能量 > 其它，elimination_energy 最高的映射为 1，最弱的映射为 0.3

**3. 转化与整合 (MECHANICAL 执行)**

将 决策写入 'ltm_patch.add_edges'

```json
{
  "type": "collision_dream",
  "from": "{from_id}",
  "to": "{to_id}",
  "strength": 0.25,
  "source": "collision_replay",
  "scores": { "collision_energy": "...", "elimination_energy": "..." },
  "rationale": "{对撞联想的分层解析}",
  "created_at": "{ISO 8601 时间戳}"
}
```

strength=0.25, 介于 REM_dream(0.3) 与 contradicts(1.0) 之间且为定值


## Step 3.5: Louvain 脑快决策检测 (MECHANICAL 执行)

> 在 NREM 观察 + REM 联想反应后，LTM 已经经历了结构及权重变化。通过运行 Louvain 算法将网络划分为社区独立社区。
  (若社区间共现比率降低，在其完全分裂前 (Step 4) 的权重补尝机制更新降临重置。)

> Louvain 只做社区检测划分，不更新变量值，因此仅仅在方法论层面更新 (Step 4) 的权重补尝机制做输入参考，不影响在线脑运行流程。

**1. 从命令行检索数据**：
从本 skill 的 'monitoring/' 目录 import：
  
  from monitoring.louvain_module import LouvainModuleDetector
  
  detector = LouvainModuleDetector(resolution=1.0, min_community_size=2)

**2. 构造图并提取数据库边**：
- 读取 'ltm.db' 中 action=read_graph 返回的节点 id 集合 ('apply_patch' 后的临时状态)
- 'raw_edges' = read_graph 返回的边，每条边包含：'{from_id, to_id, strength}' 三元组
- 'node_agent_map'：识别 LTM 节点的 'source_session' 或 'importance_vector' 的源模块，构建 '{node_id: agent_name}' 映射
- 对每个边 (u, v) ∈ edges, 根据 Step 0 Step 2.61：
  
  from monitoring.louvain_module import apply_cd_weight_correction
  
  edges = apply_cd_weight_correction(
      edges=raw_edges,
      cd_edges=cd_edges,            # 引用 Step 0，[{"from": "Generator", "to": "Critic", "cte": 0.72}, ...]
      node_agent_map=node_agent_map,
      cd_boost_scale=0.1             # CD 沟通权重提升系数
  )

- 若 'cd_edges' 为空 (或 CD 服务未配置) -> 'apply_cd_weight_correction' 向前等值返回 'edges'，不修改
- 由此将在线脑中的 agent 之间强因果阻碍，用 CD 补充，重塑在 LTM LTH 中是否有网络拓扑纠正。

**3. 社区划分检测与检验**：
  
  communities = detector.detect_communities(nodes, edges)
  frag_result = detector.check_fragmentation(communities, len(nodes))

  'frag_result' 包含以下字段或键值：
  - "status"："unified" / "well_modularized" / "mildly_fragmented" / "moderately_fragmented" / "severely_fragmented"
  - "fragmentation_score"：熵数值 0.0~1.0 自动分阶
  - "modularity"：模块化 Q 值
  - "num_communities"：检测出的社区数量

**Step 4. 写入检测报告**：
```json
// 写入 .sim_mem/ltm_memory/fragmentation_report.json (覆盖写，保留最近一次结果)
{
  "timestamp": "{ISO 8601 时间戳}",
  "total_nodes": {节点总数},
  "num_communities": {社区数},
  "status": "{frag_result.status}",
  "fragmentation_score": {分割分数},
  "modularity": {模块化 Q 值},
  "community_sizes": [{各社区节点数}],
  "community_assignments": {"{node_id}": {community_id}, ...}
}
```

> `community_assignments` 新增字段：每个 LTM 节点 -> 所属社区 ID 映射，供 simulate-brain Step 1a.5 做社区感知检索多样化 (Bridge 2, Loop 12)。

**Step 5. 根据检测结果调整遗忘参数**：
根据 'fragmentation_score' 调整遗忘清理的 'θ_f'：
- 'fragmentation_score < 0.3' (良好整合) -> 正常遗忘阈值
- '0.3 <= fragmentation_score < 0.6' (轻度分割) -> 'θ_f *= 0.8' (降低阈值，更温和地遗忘)
- 'fragmentation_score >= 0.6' (重度分割) -> 'θ_f = 0.5' (大幅降低阈值，保护碎片化记忆，等待下轮 sleep-cycle 重新整合)

> 分割分数越高 -> 记忆越碎片化 -> 遗忘越保守，防止困惑度遗忘导致碎片无法被重新整合。

---

## Step 4: 遗后整理

编排器执行 (MECHANICAL) :

**1. 孤立保护分类** (对所有 LTM 节点) ：
```bash
echo '{"action":"get_isolated_nodes"}' | python3 monitoring/ltm_db.py
# -> 返回所有孤立节点 (孤立，其余为 connected = 拓扑保护)
```

**2. 对孤立节点计算保留分数 S(c)**：

Δt = (当前时间 - c.created_at) 的天数差
retention(c) = exp(-0.01 * Δt)
S(c) = 0.8 * importance_level(c) + 0.2 * retention(c)

**3. 计算遗忘阈值 θ_f**：

θ_f = clamp(μ_IL, 0.05, 0.90)

Louvain 碎片化修正 (来自 Step 3.5) 照常应用于 θ_f.

**4. 清理删除条件** (因已满足以下三条才清除) ：
- 'connected(c) = false' (孤立)
- 'S(c) <= θ_f'
- 'sha_threshold < 0' (保护强制整理记忆)

满足条件的节点加入 'ltm_patch.remove_nodes'，对应完整认知文件加入 'ltm_patch.remove_memory_files'，不在 Step 4 直接删除。

**5. 孤立节点日志**：存活的孤立节点 (通过质量通过但无边) ，加入 'ltm_patch.isolated_nodes_log' (不强制清除，等待下轮 NREM/REM 建立整合)

---

## Step 5: 输出报告

编排器执行：

**1. 原子提交 'ltm_patch'**：
- Step 2~4 只允许生成 'ltm_patch'，不得直接写入 DB
- 提交：
  ```bash
  echo '{"action":"apply_patch","patch":{ltm_patch JSON}}' | python3 monitoring/ltm_db.py
  ```
- 内部 SQLite 事务保证 ACID 一致且自适应表，不输出 '[SLEEP-CYCLE] 完成'

**2. 刷新各 session 的 STM 历史**：
- 列出未处理的每个 session_id，在等 '.sim_mem/stm_memory/{session_id}' 整个目录
- 所有已进入巩固的 STM 内容已反映 LTM (由节点及 repetition 更新) ，来源的已标记为 irrelevant / 被冲散数

**3. session_story 叙事回撤与整理**：
- 清理 '.sim_mem/session_story/' 下所有 session 目录
- 对每个 session_id：
  ```bash
  echo '{"action":"check_session_nodes","source_session":"{session_id}"}' | python3 monitoring/ltm_db.py
  ```
  - 基本不存在任何关联节点 (由 废弃或历史已巩固数据) -> 删除整个 session_story 目录
  - 仍有部分关联节点 -> 保留

**3.5. competition_logs 后端清理与整理**：
- 读取 '.sim_mem/ltm_memory/competition_logs/' 下所有 '{session_id}.json' 文件
- 对每个 session_id (从补位匹配，去除 '.json' 后缀) ：
  ```bash
  echo '{"action":"check_session_nodes","source_session":"{session_id}"}' | python3 monitoring/ltm_db.py
  ```
  - 若不存在任何关联节点 -> 删除该 competition_log 文件
  - 否则保留在等待审查 -> 保留

**4. 输出报告**：

[SLEEP-CYCLE] 完成
STM 载入: N条对话 (各系统共S个 session) 条
新加入 NREM: N个, nrem_candidates: M条
NREM Phase I: 新节点(M)个 | 确定性Hebbian(M)条边强化 | 局部强化(P)条边 | 降尺度(F)条边 | 淘汰(D)条边 | [NREM] hebbian_pairs(R)条 (RE re-entry [核心数][R])
NREM Phase III: 淘汰(N)个 | 降级且删除(A)条边 | 遗忘(K)个
REM: 种子(S)个 (含(a)个 community;(b) eliminated; (c) ) | traverse (T)条路径 | dream (D)条新边 | judge (J)条边 | [RE re-entry (R)次] | 强回归(K)个
通过审计：助对(P)个通道量 | 消除(V)个无用孤立情报节点 | 存活孤立(I)个
STM 清理：(N)个 session 目录已清理
session_story 清理：(N)个 session 目录已删除
competition_logs 清理：(M)个运后 log 已删除/去除了其中 (K)个条目
LTM 出脑：'节点数'个节点 | '边数'个边 | {均值}
