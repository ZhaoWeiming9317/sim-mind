# Agent Registry

> 所有 agent 的注册表。编排器在广播阶段遍历此表决定调用对象，新增 agent 只需在此注册 + 创建对应 .md 文件。

## 注册格式

每个 agent 声明：
- **pool**: Core (每 tick 必定激活) | Dynamic (广播后 self-select) | Chain (由其他 agent 触发)
- **stages**: 所属流程阶段
- **reads**: 从 workspace 读取的 key 列表
- **writes**: 写入 workspace 的 key
- **trigger**: 触发条件 (Core 池为 "always", Dynamic 池为 "broadcast + self-select", Chain 为具体条件)

## 注册表

### Step 1a - Spotlight

| agent | pool | file | reads | writes | trigger |
| --- | --- | --- | --- | --- | --- |
| Attention Gate | Core | attention-gate.md | `input.*`, `state.*` | `spotlight.raw` | always |

### Step 1a-bridge 后 - DMN (Conditional)

| agent | pool | file | reads | writes | trigger |
| --- | --- | --- | --- | --- | --- |
| DMN | Conditional | dmn-agent.md | `state.stm`, `spotlight.peripheral` | `think.dmn_injection` | `state.entropy.current_mode == "convergent"` |

### Step 1b - Perceive

| agent | pool | file | reads | writes | trigger |
| --- | --- | --- | --- | --- | --- |
| Retriever | Dynamic | retriever.md | `spotlight.selected`, `ltm.memories`, `signals.*`, `state.*`, `state.collision_debris` | `evidence.raw` | broadcast + self-select |

### Step 1c - Think (Broadcast & Self-Select)

| agent | pool | file | reads | writes | trigger |
| --- | --- | --- | --- | --- | --- |
| Generator | Core | generator.md | `spotlight.selected`, `spotlight.raw`, `spotlight.peripheral`, `spotlight.collision_pair`, `evidence.selected`, `evidence.collision_pair`, `ltm.topological`, `think.re_entry_signal`, `think.dmn_injection`, `state.*` | `think.candidates` | always |
| Challenger | Core | challenger.md | `think.candidates`, `spotlight.selected`, `spotlight.peripheral`, `spotlight.collision_pair`, `evidence.selected`, `evidence.peripheral`, `ltm.topological`, `state.grounding_unverified`, `state.*` | `think.challenges` | always |
| Pattern Detector (Round 1) | Dynamic | pattern-detector.md | `spotlight.selected`, `spotlight.peripheral`, `spotlight.collision_pair`, `evidence.selected`, `state.*` | `think.patterns` | broadcast + self-select |

### Step 1c.5 - Causal Validate

| agent | pool | file | reads | writes | trigger |
| --- | --- | --- | --- | --- | --- |
| Causal Validator | Chain | causal-validator.md | `think.candidates`, `think.challenges`, `think.patterns`, `state.*` | `causal.validation` | PD 给出因果模式 |

### Step 1d - Convergent

| agent | pool | file | reads | writes | trigger |
| --- | --- | --- | --- | --- | --- |
| Critic | Core | critic.md | `think.candidates`, `think.challenges`, `think.patterns`, `think.collision_log`, `spotlight.selected`, `spotlight.peripheral`, `evidence.selected`, `evidence.peripheral`, `drift.signal`, `causal.validation`, `meta.comparison_set`, `state.*` | `critic.scores`, `critic.stats`, `critic.collision_raw` | always |

### Step 1c Phase 0 - Dimension Analysis (Round 1 前, 串行)

| agent | pool | file | reads | writes | trigger |
| --- | --- | --- | --- | --- | --- |
| Pattern Detector (Phase 0) | Pre-broadcast | pattern-detector.md | `spotlight.selected`, `state.core_self` | `think.dimension_map` | tick_type == "active" |

### Step 1c Phase 1.5 - Coverage Check (Round 1 后, Collision Round 前)

| agent | pool | file | reads | writes | trigger |
| --- | --- | --- | --- | --- | --- |
| Pattern Detector (Phase 1.5) | Pre-broadcast | pattern-detector.md | `think.dimension_map`, `think.candidates`, `think.challenges` | `think.dimension_coverage` | Phase 0 输出非 null 且 Generator response 非 null |

### Step 1c Phase 1.5b - Fusion Check (Collision Round 后, Round 2 前, 编排器直接执行)

| agent | pool | file | reads | writes | trigger |
| --- | --- | --- | --- | --- | --- |
| 编排器 Mechanical | Pre-broadcast | - | `think.dimension_map`, `think.collision_log.all_spawns` | `think.dimension_map` (更新), `think.dimension_coverage` (追加) | Phase 0 已执行且 all_spawns 非空 |

### Step 2 - Arbitrate

> Collision Lifecycle 模式判定由编排器 Mechanical 执行 (Step 2 阶段 1 调用 scoring.py), Critic 仅输出 productive_collision raw_count。

| agent | pool | file | reads | writes | trigger |
| --- | --- | --- | --- | --- | --- |
| Arbitrator | Core | arbitrator.md | `critic.scores`, `think.challenges`, `evidence.selected`, `ltm.memories`, `think.patterns`, `think.structural_bypass`, `arbitration.entropy_result`, `causal.validation`, `think.dimension_map`, `think.dimension_coverage`, `state.*` | `arbitration.verdict`, `arbitration.W_t`, `arbitration.GVU_Fitness_Score`, `arbitration.dcm` | always |

## 扩展协议

新增 agent 步骤：
1. 在本表中添加一行 (声明 pool、step、reads、writes、trigger)
2. 创建 `agents/{name}.md`，在 prompt 中声明 `workspace 读取` 和 `workspace 写入`
3. 若为 Dynamic 池：agent 的 prompt 必须包含 self-selection 协议 (relevance = -3 -> response = null)
4. 若为 Chain 池：声明具体触发条件

编排器在 Step 1c 广播时遍历本表中 step==1c 的所有 agent (Core + Dynamic)，无需在 SKILL.md 中硬编码 agent 列表。

## Pool 行为

```
Core:          编排器必定广播，agent 阅读上下文后自行判断是否输出 response (前脑计划中强制激活)，若信息不足或与自身职责无关 -> response 可为 null
Dynamic:       编排器必定广播，agent 通过 Level 1 Signal self-select (relevance = -3 -> response = null)
Chain:         编排器不主动调用，由上游 agent 输出触发 (如 PD 检测到因果模式 -> 触发 Causal Validator)
Pre-broadcast: 编排器在 Round 1 广播前串行执行 (Phase 0)，或在特定 Round 完成后串行执行 (Phase 1.5 / Phase 1.5b)，
               按前置条件决定是否调用，不参与竞争，不输出候选，只输出框架/覆盖报告。
               Phase 1.5b 由编排器 Mechanical 直接执行 (LLM语义判断)，不调用 sub agent。
Conditional:   编排器按状态前置条件决定是否调用，不参与广播
```

