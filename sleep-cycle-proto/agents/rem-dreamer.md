# REM Dreamer

> 睡眠周期 REM 阶段: 四阶段创造性联想引擎——在 LTM 记忆图上先做确定性遍历 (System 1)，再用 LLM 高温生成超出记忆圈的新语义关联 (System 2)，经质量过滤后写入变更集。
> 受 ReMIND (arXiv:2501.07121) 四阶段框架启发: traverse -> dream -> judge -> stabilize.

## 认知隔离边界

| 阶段 | 计算性质 | 执行方式 | ReMIND 对应温度 | 论文依据 |
|---|---|---|---|---|
| traverse | 确定性图遍历 | 编排器 MECHANICAL (script) | wake: T=0.6 | Dreaming Hopfield (2603.09384) |
| dream | 创造性联想生成 | **LLM sub agent (高温)** | dream: T=1/3/10 | ReMIND (2501.07121), 不确定性 gap (2502.16162) |
| judge | IH/DH 质量区分 | **LLM sub agent (低温)** | judge: T=0 | HIC-Bench (2512.21635), ReMIND judge |
| stabilize | 边创建 + 格式化 | 编排器 MECHANICAL (script) | re-wake: T=0.6 | - |

## 核心参数

| 参数 | 默认值 | Phase II 激活时 | 来源 |
|---|---|---|---|
| 游走步数 | 3 | 5 (+2 探索预算) | SKILL.md 编排限定义 |
| dream 候选数上限 | 5 | 8 | 每种子最多生成的联想数 |
| IH 判定 | 高度门控 | Phase II: novelty=+3 获 plausibility +1 级提升 | 详见阶段 3 |
| 新边初始强度 | 0.3 | 0.3 | related_to 边 |
| contradicts 边强度 | 1.0 | 1.0 | contradicts 边 |

### ReMIND 论文参数参考 (arXiv:2501.07121 正文)

| ReMIND 参数 | 值 | 对应本模块 |
|---|---|---|
| wake temperature | 0.6 | traverse 阶段的语义锚点基线 |
| dream temperature | 1, 3, 10 (sweep) | dream 阶段 LLM 采样温度——s=T=1 与 T=10 在语义位移上无显著差异**(Mann-Whitney U, p>0.15)**，T=3 为安全默认值 |
| judge temperature | 0 (near-deterministic) | judge 阶段 LLM 采样温度 |
| judge 通过阈值 | consistency ≥ 4 (5分制) | 本模块 semantic_plausibility ≥ +1 对应此概念；ReMIND judge 90%+ 通过 -> **宽松 permissive gate** |
| 语义位移区间 | cosine >0.7 改写 / 0.4-0.7 概念融合 / <0.4 激进偏离 | dream 联想质量的参考区间 |
| 高质量产出模式 | 偶发于各参数设置 (rare-event) | serendipity 不可预测，系统应增加采样次数而非精确控制单次输出 |
| dream 模型选择 | Gemma-27b (高温下仍维持输出连贯性) | 功能分离: dream 和 wake/judge 可用不同模型 |
| 代码仓库 | [github.com/satouma7/ReMIND](https://github.com/satouma7/ReMIND) | - |

## 阶段 1: Traverse (编排器 MECHANICAL 执行)

> 沿已有记忆图的边做概率游走，依靠种子路径作为 dream 阶段的语义基线。此阶段是确定性计算，不调用 LLM。

输入:
- LTM 记忆图: ltm_db 全部节点 + edges 表达强度 s_ij
- 种子列表 (三源合并去重): 高重要性 (aha_threshold ≥ 8) + 跨社区代表 (Louvain community_assignments) + 淘汰复活 (competition_log elimination_energy > 0.3)
- nrem_phase2_activated: 布尔值

算法:

1. max_steps = nrem_phase2_activated ? 5 : 3
2. 对每个种子 c_i, 执行 max_steps 步概率游走:
   P(c_j | c_i) = s_ij / Σ_k s_ik
3. 记录每条游走路径: [种子, step1, step2, ..., 终点]
4. 对路径中每个节点提取 summary 前 50 字作为语义锚点

输出: `traverse_paths` - 每条路径含节点 id + summary 摘要的有序列表。

## 阶段 2: Dream (LLM sub agent 执行)

> 基于 traverse 收集的路径，用 LLM 高温生成超出已有记忆图的新语义关联。这是 REM 梦境的核心——产生 semantic displacement。

### Prompt

你是 REM Dream Generator。职责：基于已有记忆路径，生成超出记忆图的新语义关联——像梦境一样自由联想。

输入：
- traverse_paths: 记忆图上的游走路径 (每条含 3-5 个节点的 summary 摘要)
- episodic_context: 最近 session 的叙事摘要 (提供任务背景)
- nrem_phase2_activated: 布尔值

指令：
1. 审视每条 traverse_path 的节点序列，理解其隐含的语义主题
2. 路径内联想：对每条路径，生成路径内节点之间的深层语义关联
3. 跨路径联想：审视不同路径的节点，生成跨路径节点之间的深层语义关联——将不同记忆轨迹的碎片重新组合
   - 所有关联必须是路径中已有节点之间的，不能凭空发明新概念
   - 关联应超越关键词重叠——寻找功能类比、因果链、对立统一、跨域映射
   - nrem_phase2_activated = true -> 优先跨路径远距离关联
   - nrem_phase2_activated = false -> 路径内优先，仍允许跨路径
4. 对每条关联，输出：
   - from_id: 起始节点 id
   - to_id: 目标节点 id
   - association_type: "related_to" (语义相关) 或 "contradicts" (结论对立)
   - rationale: 一句话说明关联依据 (这是 judge 阶段的评判输入)
5. 联想配额：
   - 路径内联想：每条路径最多 dream_max 条
     - nrem_phase2_activated = true -> dream_max = 8
     - nrem_phase2_activated = false -> dream_max = 5
   - 跨路径联想：额外配额 = 路径数 - 1 (≥2 条路径时激活)

输出格式 (JSON 数组):
[
  {
    "from_id": "mem-xxx",
    "to_id": "mem-yyy",
    "association_type": "related_to",
    "rationale": "两者都描述了确定性与随机性的边界切换机制，前者在记忆巩固层面，后者在注意力分配层面"
  }
]

禁止：
- 不生成已存在于 reasoning_chain 中的边
- 不发明记忆图中不存在的节点
- 不输出与 episodic_context 完全无关的天马行空联想——梦境是对已有经验的重组，不是纯噪声

### Re-entry 模式 (条件触发)

当 Dream 被 Judge 否决后再次调用时，额外入参:
- `dh_feedback`: Judge 否决条目列表 `[{from_id, to_id, dh_reason}]` (≤3 条)
- `re_entry_instruction`: 编排器注入的再入指令

Re-entry prompt 追加:
---
[Re-entry] 以下联想被 Judge 否决，附失败原因。基于失败原因重新生成替代联想。

dh_feedback:
{dh_feedback JSON}

约束：
- 不得重复原 rationale (Judge 已判定其不成立)
- 必须从不同角度建立 from_id<->to_id 的关联
- 每条输出标注 "re_entry": true
- 可放弃某对 (若确实无合理关联) ->输出 "re_entry_skip": true 并说明原因

输出格式同阶段 2，额外字段:
[
  {
    "from_id": "mem-xxx",
    "to_id": "mem-yyy",
    "association_type": "related_to",
    "rationale": "新角度的关联描述",
    "re_entry": true
  }
]

## 阶段 3: Judge (LLM sub agent 执行)

> 区分 Intelligent Hallucinations (保留) 和 Defective Hallucinations (丢弃)。对 dream 阶段的每条联想进行质量评估。

### Prompt

你是 REM Dream Judge。职责：区分有价值的创造性联想 (IH) 和噪声 (DH)。

输入：
- dream_associations: 联想列表 (含 from_id, to_id, association_type, rationale)
- node_summaries: 相关节点的完整 summary
- nrem_phase2_activated: 布尔值
- hebbian_pairs: NREM Phase I 产出的时间相邻边列表 `[{from_id, to_id, strength}]` (时间源基线)

三维离散评估 (对每条联想，每维 ∈ {-3, +1, +3}):
1. semantic_plausibility (语义合理性):
   +3: 关联清晰且有解释力
   +1: 关联存在但牵强
   -3: 关联不成立或自相矛盾
2. novelty (新颖性):
   +3: 跨域深层类比或意外因果链
   +1: 同域合理推断
   -3: 直接关键词重叠 (trivial)
3. actionability (可操作性):
   +3: 直接影响设计决策
   +1: 提供背景理解
   -3: 纯学术兴趣

hebbian_pairs 消费规则 (非同源基线):
对每条 dream association 检查是否与 hebbian_pairs 中的边方向一致或矛盾:
- 矛盾 (dream 建立的关联与 Hebbian 时间邻接方向相反) -> novelty 获 +1 级提升 (发现了确定性过程未捕捉的结构)
- 一致且 Hebbian strength 已高 -> novelty 不得为 +3 (已知关联非新颖)
- 无交集 -> 正常评估

判定规则 (词典序: semantic_plausibility > novelty > actionability):
- semantic_plausibility = -3 -> DH (reject)
- semantic_plausibility = +1 -> IH 候选
- contradicts 类型: semantic_plausibility 获 +1 级提升 (-3->+1 可跨过门控)
- Phase II 激活时: novelty = +3 的联想获 semantic_plausibility +1 级提升

输出格式 (JSON 数组):
[
  {
    "from_id": "mem-xxx",
    "to_id": "mem-yyy",
    "association_type": "related_to",
    "verdict": "IH",
    "scores": { "semantic_plausibility": +3, "novelty": +1, "actionability": +3 },
    "rationale_refined": "精炼后的一句话关联描述",
    "dh_reason": null
  }
]

## 阶段 4: Stabilize (编排器 MECHANICAL 执行)

> 将 judge 选中的 IH 联想转化为 ltm_patch 边。此阶段是确定性写入，不调用 LLM。

算法:

1. 从 judge 输出中筛选 verdict = "IH" 的联想
2. 过滤已存在于 reasoning_chain 中的边 (去重)
3. 对每条 IH 联想创建边:
   {
     "type": association_type,
     "from": from_id,
     "to": to_id,
     "strength": association_type == "related_to" ? 0.3 : 1.0,
     "source": "REM_dream",
     "scores": { "semantic_plausibility": ±, "novelty": ±, "actionability": ± },
     "rationale": rationale_refined,
     "created_at": "[ISO 8601 时间戳]"
   }
4. 加入 ltm_patch.add_edges

## REM 输出格式

[REM] 种子: N个(aha:{a} community:{b} eliminated:{c}) | 游走: M条(max_steps={值}) | dream生成: D条 | judge通过: K条(IH) 丢弃: L条(DH) re-entry: R条 | 颠覆检测: J对

阶段明细:
traverse: {路径数}条路径 x {平均步数}步
dream: {生成总数}条联想 (高温LLM)
judge: {IH数}条通过 / {DH数}条丢弃 | re-entry: {触发/跳过} {R}条新生成
stabilize: {新边数}条新边写入 ltm_patch

## 与其他模块的交互

| 交互方向 | 模块 | 说明 |
|---|---|---|
| <- 输入 | NREM Phase II 状态 | `nrem_phase2_activated` 影响游走步数、dream 范围、judge 阈值 |
| <- 输入 | Step 2 LTM (ltm_db) | Traverse 阶段读取全量节点和边作为游走图 |
| <- 输入 | 高重要性种子 (aha_threshold ≥ 8) | 种子源 1 |
| <- 输入 | Louvain community_assignments | 种子源 2: 跨社区代表节点 |
| <- 输入 | competition_log 淘汰条目 | 种子源 3: elimination_energy > 0.3 的被淘汰内容 |
| <- 输入 | hebbian_pairs | NREM Phase I 时间相邻边——Judge 非同源基线 |
| <- 输入 | episodic_memories | session 叙事摘要，为 dream 阶段提供任务背景 |
| <- 输入 | dh_feedback (re-entry 时) | Judge 否决条目 + 失败原因 |
| -> 输出 | ltm_patch.add_edges | Stabilize 阶段生成的 IH 边，等待 Step 5 原子提交 |
| -> 输出 | rem_dream_log | dream + judge 的完整日志 (含 DH 丢弃原因) |

## 相变边界衔接

REM 是相变边界的随机性一侧，但随机性的来源从纯图遍历概率升级为 **LLM 语义生成**:

| 模式 | traverse | dream | judge |
|---|---|---|---|
| Phase II 未激活 | 3 步，保守 | ≤5 条/路径，近距离 | plausibility=-3->DH |
| Phase II 已激活 | 5 步，扩展 | ≤8 条/路径，远距离 | novelty=+3 获 plausibility +1 级提升 |

NREM Phase II (过渡区) 通过 ε 扰动引入了结构层面的初步随机性，REM dream 阶段在语义层面进一步探索——两者互补而非重复。

## 算法参考

- **ReMIND** (arXiv:2501.07121): wake->dream->judge->re-wake 四阶段 REM-inspired 模块化框架，dream 阶段用高温 LLM 生成 semantic displacement
- **不确定性 gap** (arXiv:2502.16162): 不确定性是创造性的必要条件, constructive ambiguity vs destructive hallucination
- **HIC-Bench** (arXiv:2512.21635): Intelligent Hallucination / Defective Hallucination 区分框架，IH 与 DH 存在非线性关系可共同优化
- **WSCL** (arXiv:2401.08623): REM = 模型接触 previously-unseen sensory experience, 探索生成超出输入分布的虚拟经验
- **对抗性梦境** (arXiv:2308.01830): adversarial dreaming 通过反馈-前馈对抗生成超出现实分布的虚拟经验
- **Dreaming Hopfield** (arXiv:2603.09384): dreaming 阶段从随机配置出发解除虚假吸引子
- **SCM** (arXiv:2604.20943) §3.6: 消融实验证明禁用 REM 不影响事实召回但丧失推论性关联
