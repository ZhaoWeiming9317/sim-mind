# Workspace Schema

> tick 内共享工作区。每个 tick 从空 workspace 开始，各 Step 按序写入，agent 按需读取。

workspace 是 tick 内的临时共享数据结构 (非持久化)。与 state.json (跨 tick 持久状态) 互补：
- **workspace**: tick 内中间产物，tick 结束后丢弃
- **state.json**: 跨 tick 持久状态，Step 3 写入

## 生命周期

Step 0 -> 初始化 workspace (从 state.json 装载持久状态引用)
Step 1a -> 写入 spotlight.*
Step 1a-bridge -> 写入 competition.*
Step 1a-bridge.5 -> 写入 think.dmn_injection (conditional: mode==convergent)
Step 1a.75 -> 写入 drift.*
Step 1a.9 -> 写入 ltm.*
Step 1b -> 写入 evidence.*
1b-1c 门控 -> 写入 evidence.selected / evidence.peripheral
Step 1c -> 写入 think.* (各 agent 写各自 key)
Step 1c.3 -> 写入 lateral.*
Step 1c.5 -> 写入 causal.*
Step 1d -> 写入 critic.*
Step 2 -> 写入 entropy.* / arbitration.*
Step 3 -> 从 workspace 提取结果写入 state.json (持久化)
Step 4 -> 从 workspace 读取输出
tick 结束 -> workspace 丢弃

## Key 定义

### `input` - 用户输入 (Step 0 写入)

| key | 类型 | 说明 |
| --- | --- | --- |
| `input.user_query` | string | 用户原始问题 |
| `input.context` | string | 对话上下文 |
| `input.code_context` | string | 相关代码/文件 (如有) |

### `state` - 持久状态引用 (Step 0 写入)

| key | 类型 | 说明 |
| --- | --- | --- |
| `state.session_id` | string | 当前 session_id |
| `state.tick` | number | 当前 tick 序号 |
| `state.core_self` | object | intent / focus / constraints |
| `state.entropy` | object | current_mode / collision_fsm_state / convergent_streak |
| `state.stm` | array | working_memory.stm 最近 N 条 |
| `state.reentrant_coalitions` | array | 上一 tick 生成的再入 coalitions (无 priority, Gate 统一评分) |
| `state.competition_log` | array | 最近 7 条竞争日志 (含 peripheral headlines = Retriever directed cue) |
| `state.prev_lateral_edges` | array/null | 上一 tick lateral edges (跨 tick agent-agent 因果边) |
| `state.collision_debris` | array/null | 上一 tick 碰撞残骸 (≤7 条，Retriever directed retrieval cue) |

### `meta` - 结构化上下文注解 (Step 1a-bridge 写入)

| key | 写入方 | 类型 | 说明 |
| --- | --- | --- | --- |
| `meta.comparison_set` | Step 1a-bridge | array/null | 被对比实体列表 (如 ["意图", "关联", "孤文"])。null = 非对比分析，Generator 据此给出传播声明，Critic 据此审计传播完备性 |

### `signals` - tick 内信号 (输送各管路由各边点写入)

| key | 类型 | 说明 |
| --- | --- | --- |
| `signals.tick_type` | string | "active" \| "skip" |
| `signals.inspiration_mode` | boolean | 灵感检索模式标志 |
| `signals.gate_discard_stats` | object\|null | 门控丢弃统计 {k, input_count, discard_rate, expected_rate, deviation} |
| `signals.collision_intensity` | number | 碰撞强度采样值 (Step 1c.3 写入，0-N, 4+ 为高强度对撞) |
| `signals.fragmentation_override` | string\|null | Bridge 2: "divergent" (严重碎片化时强行覆盖) \| null |
| `signals.convergent_streak_warning` | boolean | Loop 13: convergent_streak >= 5 时为 true, 触发共盲风险警告 |

### `spotlight` - 注意力筛选结果

| key | 写入方 | 类型 | 说明 |
| --- | --- | --- | --- |
| `spotlight.raw` | Step 1a | array | Attention Gate 输出 <=5 条原始条目 |
| `spotlight.speech_act_type` | Step 1a | string | "discuss_about" \| "execute_on" \| "hybrid" (用户传输的行为类型) |
| `spotlight.selected` | Step 1a | array | 竞争独占条目 (Cowan 4±1 门控后) |
| `spotlight.peripheral` | Step 1a-bridge | array | 非选中条目的简略表示 ({headline, level}) (Level 3 Activated Memory, level=primary/secondary) |
| `spotlight.collision_pair` | Step 1a-bridge | object\|null | 碰撞对 (结构化注入) |
| `spotlight.competition_log` | Step 1a-bridge | object | 本轮竞争日志 |

### `drift` - 意图漂移检查

| key | 写入方 | 类型 | 说明 |
| --- | --- | --- | --- |
| `drift.focus_coherence` | Step 1a.75 | number | 意图紧凑度 ∈ {-3, +1, +3} |
| `drift.focus_drift` | Step 1a.75 | number | 焦点漂移度 ∈ {-3, +1, +3} |
| `drift.verdict` | Step 1a.75 | string | auto-converge / brief-back / ask-to-clarify |
| `drift.signal` | Step 1a.75 | string\|null | null 或 "intent_ambiguous" |

### `ltm` - 长期记忆检索

| key | 写入方 | 类型 | 说明 |
| --- | --- | --- | --- |
| `ltm.memories` | Step 1a.9 | array | 语义检索命中的 LTM 记忆碎片 |
| `ltm.topological` | Step 1a.9 | array | 拓扑关联 (Bridge 1: REN_dream/contradicts/collision_dream 边及 1-hop 邻居 + Bridge 2: diversity_probe) |

### `evidence` - 外部证据

| key | 写入方 | 类型 | 说明 |
| --- | --- | --- | --- |
| `evidence.raw` | Step 1b (Retriever) | array | Retriever 原始输出 |
| `evidence.selected` | 1b-1c 门控 | array | 门控后 k 条证据 |
| `evidence.peripheral` | 1b-1c 门控 | array | 非选中证据的详情度表示 ([{headline, level}] (Level 3, level=evidence_relevance评分) |
| `evidence.collision_pair` | 1b-1c 门控 | object\|null | 证据-信念错配对 (contradiction_score>=3 时触发，Loop 7) |

### `think` - 发散思考产物

| key | 写入方 | 类型 | 说明 |
| --- | --- | --- | --- |
| `think.candidates` | Generator | array | 候选方案/解释 |
| `think.challenges` | Challenger | array | 否定性挑战 |
| `think.patterns` | Pattern Detector | object | {headline, structured_signals} |
| `think.structural_bypass` | 编排器(从 PD 提取) | array | 高置信度 PD 信号直连 Arbitrator |
| `think.collision_log` | Step 1c.3 | object | Collision Round 战场记录 {concessions, rebuttals, supplemental_attacks, all_spawns, concession_verifications}，concessions 包含 specific_correction 字段；concession_verifications 含行为质检结果 (grounded/empty_concession/ungrounded_concession) |
| `think.re_entry_signal` | 编排器(条件生成) | object\|null | Re-entrant Critic Loop 信号 |
| `think.dimension_map` | PD Phase 0 / Phase 1.5b | object\|null | 维度地图 {dimensions: [{name, description, gravity: "primary"\|"secondary"\|"hidden"\|"emergent"}], attractor: "引力场强维度"}。Phase 1.5b 在认知融合时追加 gravity="emergent" 的新维度 |
| `think.dimension_coverage` | PD Phase 1.5 / Phase 1.5b | object\|null | 覆盖报告 {covered: [...], uncovered: [...], coverage_ratio: "M/N", fusion_detected: boolean, new_dimensions: [{name, triggered_by_spawn}]} |
| `think.dmn_injection` | DMN (Conditional) | object\|null | 框架偏移注入 {headline, exclusion_reason}。null = DMN 未触发或 peripheral 无可恢复条目 |

### `lateral` - Lateral communication 产物

| key | 写入方 | 类型 | 说明 |
| --- | --- | --- | --- |
| `lateral.revisions` | Step 1c.3 | array | Round 2 修正 |
| `lateral.signals` | Step 1c.3 | array | Lateral 信号 |
| `lateral.reactivations` | Step 1c.3 | array | top-down 激活记录 |

### `causal` - 因果验证

| key | 写入方 | 类型 | 说明 |
|---|---|---|---|
| `causal.validation` | Step 1c.5 | string\|null | 因果验证文本，未触发则 null |

### `critic` - 收敛评分

| key | 写入方 | 类型 | 说明 |
|---|---|---|---|
| `critic.scores` | Critic | array | [{item, v_i, reason}] |
| `critic.stats` | Critic | object | {σ², p_estimate, V_G_Collapse_Check} |
| `critic.mode_signal` | Critic | string\|null | "divergent" \| "convergent" \| null (Collision Lifecycle 模式判定) |

### `arbitration` - 仲裁结果

| key | 写入方 | 类型 | 说明 |
|---|---|---|---|
| `arbitration.entropy_result` | 编排器 Mechanical (Collision Lifecycle FSM) | object | {current_mode} |
| `arbitration.verdict` | Arbitrator | string | "RESPONSE" \| "THINK_MORE" |
| `arbitration.W_t` | Arbitrator | object | 胜出条目 |
| `arbitration.GVU_Fitness_Score` | Arbitrator | number | 适应度评分 |
| `arbitration.dcm` | Arbitrator | object | DCM 触发状态 |

### `grounding` - 接地验证 (Step 3.5 写入)

| key | 写入方 | 类型 | 说明 |
|---|---|---|---|
| `grounding.trace` | Step 3.5 | array | [{assertion, mechanical_status: "grounded_mechanical"\|"unverified", matched_source}] |
| `grounding.omissions` | Step 3.5 | array | [{omitted_evidence, contradiction_score, core_entity}] |
| `grounding.rate` | Step 3.5 | number | 接地率 0.0-1.0 |
| `grounding.probe_triggered` | Step 3.5 | boolean | 是否触发探测问题 |

## Agent 与 workspace 的交互协议

```
...
1. 编排器按 Step 顺序执行，每完成一步将输出写入 workspace 对应 key
2. 调用 agent 时：传入 workspace 整体 (agent 按 REGISTRY.md 声明的 reads 自行取用)
3. agent 返回后：编排器将输出写入 workspace 中 REGISTRY.md 声明的 writes key
4. agent 只读取 workspace，不直接修改——写入由编排器代理
5. workspace 是 tick 内暂态；Step 3 选择性地将结果持久化到 state.json
```
