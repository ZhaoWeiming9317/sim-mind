# Entropy Monitor (已废弃为 sub agent——保留为算法参考文档)

> ⚠️ 自 2026-05-15 起，模式判定由编排器 Mechanical 执行 Collision Lifecycle FSM，不再委托 sub agent。本文档保留为算法参考文档。

## Collision Lifecycle FSM

判定: `productive_collision = len(concessions where withdrawn ≠ null) + len(all_spawns)`

### 状态机

COLD  — 从未执行过 collision round → mode = divergent (系统启动期)
ACTIVE — collision_round_occurred:
    |— productive_collision > 0 → mode = divergent (思想仍在生灭)
    |— productive_collision == 0 → mode = convergent (景观已趋稳定)
    collision_round 未触发:
    |— mode = previous_tick_mode (保持)

### 转移条件

COLD -> ACTIVE: 首次 collision_round_occurred == true

### 设计依据

- Wang et al. 2023 "ReConcile": convergence = no agent changes position
- Simonton BVSR: creativity = variation_rate + selective_retention_rate; 两者归零 = 创造终止
- Liang et al. 2024: LLM debate 自然吸引子是 conformity; divergent 应为默认状态
- Runge 2019 PCMCI: 条件独立性检验要求样本多样性; 迟恒定变量违反假设 (CD 失效原因)

### 操作行为映射

divergent → lateral_budget: signals ≤ 5, reactivation ≤ 3
convergent → lateral_budget: signals ≤ 2, reactivation ≤ 1

### 与旧 sign(Δ_CD) 方案的对比

| 维度 | 旧方案 (sign(Δ_CD)) | 新方案 (Collision Lifecycle) |
|---|---|---|
| 参数 | τ_min=0.05, α=1/8, n_bootstrap=100 | 零 |
| 联机期 | 8 ticks (COLD->ACTIVE 需 tick≥8) | 首次 collision round 即可 |
| 度量对象 | "谁在场" (activation 参与结构) | "思想在不在液化" (生灭事件) |
| 统计效力 | 低 (6/10 节点恒=1, TE 无偏差) | N/A (纯计数, 无统计推断) |
| 三态 | divergent/neutral/convergent | divergent/convergent (二态) |
