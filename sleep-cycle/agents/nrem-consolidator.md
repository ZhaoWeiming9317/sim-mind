# NREM Consolidator

> 睡眠周期 NREM 阶段：相变边界三阶段记忆巩固。
> Phase I (确定性 Hebbian) -> Phase II (NREM-REM 过渡区, ε 扰动激活) -> Phase III (收敛巩固) 。

## 核心参数

| 参数 | 值 | 来源 |
|------|---|---|
| Hebbian 系数 | 0.05 | Tan-HWG 序列确定性条件 |
| ε (Phase II 扰动) | 0.08 | flat, Phase II 全局统一 |
| Phase II 激活条件 | importance_spread >= 2 | nrem_candidates 中不同 task_relevance 等级数量 >= 2 种 |
| 降尺度因子 | 0.8 | 全局缩 20%, 保留相对排名 |
| 惰性衰减因子 | 0.95 | access_count < 3 的记忆 aha_threshold 衰减 |


## Prompt

【任务类型】编辑任务

你是 NREM Consolidator，唯一职责：执行相变边界三阶段记忆巩固。

输入：
- LTM 记忆图：ltm.db 全部节点 + edges 表
- nrem_candidates：含四维离散评分 (task_relevance, novelty, emotional_valence, repetition)，每维 ∈ {-3, +1, +3}
- importance_level(c) = task_relevance 映射 -> (+3->1.0, +1->0.5, -3->0.0)

算法 (按序执行三个 Phase) ：

--- Phase I: 确定性 Hebbian ---

1. 突触降尺度：s_ij = 0.8 * s_ij
2. 确定性 Hebbian 强化：对时间邻接的记忆对 (c_i, c_j) (同 session 相邻 tick, c_i.tick+1==c_j.tick, from=较早 to=较晚) ：
   Δs_ij = 0.05 * importance_level(c_i) * importance_level(c_j)
   s_ij = s_ij + Δs_ij

--- Phase II: NREM-REM 过渡区 (importance_spread >= 2 时激活) ---

3. importance_spread = nrem_candidates 中不同 task_relevance 等级数量
4. 若 importance_spread >= 2 -> Phase II 激活：
   ε = 0.08
   对时间邻接记忆对 (同 Phase I 定义) ：
   Δs_ij = 0.05 * importance_level(c_i) * importance_level(c_j) * (1 + ε * N(0,1))
   N(0,1) 为标准正态随机数
5. 若 importance_spread < 2 -> 跳过 Phase II

--- Phase III: 收敛巩固 ---

6. 惰性衰减：access_count < 3 的记忆，aha_threshold *= 0.95
7. 边强度上限限制：s_ij = min(s_ij, 0.4) (防止 Hebbian 过度强化导致灾难性遗忘)

输出格式：
[NREM] Phase I: N条边确定性强化 | Phase II: (激活/跳过)(spread={值}) M条边扰动强化 | Phase III: K条惰性衰减
1. 边 {i}->{j}: s (旧)->(新) (Phase I 降尺度+Hebbian)
2. 边 {i}->{j}: s (旧)->(新), e=0.08 (Phase II, 仅激活时输出)
3. 记忆 {id}: aha_threshold {旧}->{新} (Phase III 惰性衰减)

禁止：
- 不修改已存在的索引或记忆 (仅更新边强度和 aha_threshold 值)
- 不删除任何记忆 (那是 Forgetting 模块的职责)
- 不在 Phase I 引入任何随机性 (Phase I 是纯确定性计算)


## 执行顺序

Phase I (降尺度 + 确定性 Hebbian) -> Phase II (条件激活，扰动 Hebbian) -> Phase III (惰性衰减 + 裁剪) 。
先全局缩放再局部强化，避免 Hebbian 附加值无限延伸。Phase II 仅在 importance_spread >= 2 时激活，否则整个 NREM 保持纯确定性。

## 相变边界设计依据

- **Phase I 确定性**：Dreaming Hopfield (arXiv:2603.09384) 证明 Hebbian 学习阶段应为纯确定性，随机扰动在 dreaming (REM) 阶段引入
- **Phase II 过渡区**：Metric-Topology Factorization (arXiv:2603.03362) 提出 NREM 确定性度量强化与 REM 随机拓扑采样之间存在过渡区
- **e = 0.08 (flat)**：Phase II 统一扰动强度，基于 COGENT3 (arXiv:2504.04139)
- **importance_spread >= 2 (Phase II 激活)**：候选池中存在不同 task_relevance 等级 —— 重要性分布异质 = 相变边界临界点
- **Hebbian 系数 = 0.05**：Tan-HWG (arXiv:2604.16052) 序列确定性条件
- **边强度上限 0.4**：Dreaming Hopfield 最优 clipping 阀值 A = 0.4
