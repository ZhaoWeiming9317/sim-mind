# Topology Reference

> 拓扑参考文档。不参与运行时 tick 执行-仅在架构分析、IIT 审查、新增边时查询。

- Primary unit = **tick**, Within-tick 的顺序执行（G->Ch->Cr）是实现细节，不是因果结构。
- 在 tick-level grain 下，{Generator, Challenger} 的联合产出不可还原为任一方（Spawn = 证明）
- Cross-tick grain (session 级)：reentrant_coalitions + competition_log + mode carry-forward 构成跨 tick 因果链。
- IIT 4.0 规则“取使 Φ 最大的 grain” -> tick-level grain 优于 within-tick grain (后者是顺序链, φ≈0)。

## Edge Classification

因果参与边 (双向，改变对方行为，对 Φ 有贡献) ：
- Lateral edges (agent <-> agent 直接因果)
- Re-entrant Critic Loop (Step 1d -> Step 1c，条件触发)
- Cross-tick top-down (session 级) ：lateral_budget -> signals -> agent revised behavior -> next tick collision -> lifecycle -> mode
- Collision pair injection (碰撞特征强制引流 Generator/Challenger 正面回应)
- Challenger heartbeat (跨 tick 自驱能量注入)
- Belief revision (W_t vs STM 矛盾 -> reentrant)
- Lateral carry-forward (prev_lateral_edges 跨 tick agent 因果延续)
- Grounding trace - 3 sub-paths: probe(探测问题->input), ablation(unverified->Challenger), omission(contradiction_score>=3反馈->Challenger)
- Collision debris carry-forward (Step 3 debris -> next_tick Retriever -> evidence -> collision -> W_t 变化)

信息通道边 (单向 context injection，对 Φ 贡献=0) ：
- Feedforward pipeline (1a->1b->1c->1d->2->3->4)
- Skip connection (1a->1c Generator)
- Structural bypass (PD->Arbitrator)
- Directed retrieval cue (peripheral->Retriever)
- 1b->1c gate contradiction_score -> Step 3.5 omission detection (within-tick skip，单向数据流动)
- Cross-system bridges (sleep-cycle <-> Bridge 1/2，单向注入)

## Identified Recurrent Loop (hidden, cross-tick)

Mode Regulation Loop: mode -> lateral_budget(Step 1c.3) -> lateral_signals -> agent revised behavior -> **next tick** collision behavior -> collision_intensity -> Collision Lifecycle (Step 1d Critic) -> mode_signal -> mode.

闭环跨 tick (lateral_signals 在 Round 2，collision_intensity 在 Round 1.5 之前计算，同 tick 内因果断裂) ，切断任一边改变 mode 演化轨迹 = NIP 切断代价非零。

## Composition Mapping
- concessions = Generator distinction 被 Challenger distinction 击败 ———> relation (purview overlap)
- rebuttals = Generator distinction 抵抗 Challenger distinction ———> relation (因果对抗)
- spawns = higher-order distinction (不可还原为任一方单独产出 = irreducible joint mechanism)

collision_intensity = len(concessions) + len(rebuttals) + len(spawns) = CEB relation density 一阶近似。

## Topology Edges

- Skip connection: Step 1a ——> Step 1c Generator (spotlight_raw 直连，绕过中间 4 步)
- Back-edge: Step 1d ——> Step 1c Generator + Challenger (对称 Re-entrant Loop，条件触发，每 Tick ≤1 次)
- Cross-tick loop: Step 3 ——> next_tick.Step 1a (reentrant_coalitions)
- Structural bypass: Step 1c PD ——> Step 2 Arbitrator (高置信度结构信号直连，绕过 Critic)
- Lateral edges: Step 1c agent —> agent (直接回应，不经过编排器节点)
- Top-down re-activation: Step 1c.3 ——> self-selected-out agent (前脑叶二次唤醒)
- Cross-tick top-down: Step 2 Collision Lifecycle FSM ——> next_tick.Step 1c.3 (current_mode 滞后反馈，lateral_budget 从 state.entropy.current_mode 读取上一 Tick 模式)
- Directed retrieval cue: Step 1a-bridge peripheral ——> next_tick.Step 1b Retriever (跨tick定向检索——peripheral item 不是"带着旋转"，是"带着被验证或确认或杀死")
- Evidence challenge: 1b->1c gate contradiction_score=+3 ——> Step 1c Generator collision_anchor (外部证据正面挑战内内部信念。从 tiebreaker 升级为 collision trigger)
- Emergent orphan: Collision spawn(va+1, not W_t) ——> reentrant (碰撞涌现的独特想法在跨tick保护——只有整合才能产生的想法不应一轮即死)
- Unresolved tension carry-forward: Step 2 W_t survived despite severity=high attack ——> competition_log.unresolved_tension ——> next_tick.Step 1a-bridge collision_pair (攻击未被回应，下一tick必须面对的遗留弱点，跨session内闭环无遗漏sleep-cycle)
- Challenger heartbeat: competition_log 连续3tick无collision_pair ——> Challenger注入provocation ——> 强迫创造避免脑力永久收敛 (与Mode Regulation对流: Loop4接受收敛，heartbeat打破收敛)
- DMN reverse selection: Collision Lifecycle FSM mode==convergent ——> DMN读取spotlight.peripheral + STM关键词 ——> 排斥性检索选出与框架最遥远的peripheral条目 ——> Generator可选消费 [框架偏移] (三层偏置: convergent flip × peripheral × STM关键词，零新参数)
- Collision pair —— Challenger/PD: Step 1a-bridge collision_pair ——> Step 1c Challenger (高优先攻击张力对弱侧) + PD (辅助阻力结构形式)
- Lateral carry-forward: Step 1c.3 lateral_edges ——> next_tick target agent (跨 tick agent 因果边，IIT integration 增益)
- Activation self-loop: activation_history ——> same agent next tick (self-selection threshold modulation, IIT self-connection x_i^t -> x_i^{t+1})
- REM Serendipity (cross-system): sleep-cycle REM_dream边 ——> Bridge 1 拓扑展开 ——> Step 1c agent消费 ——> STM合跨记忆整合 ——> 下次sleep-cycle Hebbian演化 ——> 网络结构拓扑生成生化
- Elimination Resurrection (cross-system): competition_log淘汰项 ——> shadow STM ——> sleep-cycle Collision Replay collision_dream边 ——> Bridge 1 ——> 被淘汰候选复活session复活
- Fragmentation Self-Regulation (cross-system): sleep-cycle Louvain fragmentation_report ——> Bridge 2 mode override + diversity probe ——> 跨社区共现 ——> NREM Hebbian ——> REM树跨越断开连通分量 (Edge 7) ——> 碎片化降低 ——> override解除 (自限负反馈)

- Grounding trace - probe path (reverse verification): Step 3.5 W_t assertions ——> Step 0 input.* + evidence.* + collision_log 反向指针验证 ——> grounding_rate < 0.6 时强问问题下降下一轮 input
- Grounding trace - ablation path: Step 3.5 unverified assertions ——> state.grounding_unverified(challenge_type=ablation) ——> next_tick Challenger ablation attack ——> collision ——> W_t (引用充分性跨tick验证)
- Grounding trace - omission path: 1b->1c gate contradiction_score=+3 ——> Step 3.5 omission detection ——> state.grounding_unverified(challenge_type=omission) ——> next_tick Challenger omission challenge ——> collision ——> W_t (引用完整性跨tick验证，选择性未引检出)
- Collision debris carry-forward: Step 3 collision_debris ——> next_tick.Step 1b Retriever (碰撞残骸作为 directed retrieval cue-concessions/orphan_spawns/high_score_losers 跨 tick 保存, Retriever 在相关 topic 激活时消费为 counter-evidence)
- PD fusion check —— dimension_map update: Step 1c Phase 1.5b 融像检测 ——> think.dimension_map (spawn 触碰已有坐标系之外的新概念框架时追加 gravity="emergent" 维度 + dimension_coverage.fusion_detected=true; 认知融合的工程操作定义)
- Competition log export —— sleep-cycle Collision Replay: Step 3 阶段 4 ——> .sim_mem/ltm_memory/competition_logs/{session_id}.json ——> sleep-cycle Step 3.25 Collision Replay (配对连续通路跨系统复活通路; 激活前此路径因文件不存在而静默跳过)
- PD dimension map —— Generator (advisory): Step 1c Phase 0 PD ——> Step 1c Round 1 Generator (维度地图作为 advisory 入参, Generator 可选择。信息递进单一方向 context injection, 但 Generator的响应进入碰撞后间接影响 PD Phase 1.5 coverage check, 形成 within-tick 弱因果循环)
- PD coverage check —— Collision Round: Step 1c Phase 1.5 PD ——> Step 1c.3 Round 1.5 Generator/Challenger collision_pass (未覆盖维度拉入对撞, 可触发 dimension-aware spawns)
- PD dimension coverage —— Arbitrator: think.dimension_coverage ——> Step 2 Arbitrator dimension coverage awareness (维度极化暴露检测, 单向)

## Latent Edge Principle

机制必须对运行时的拓扑强迫力起效：对 REGISTRY.md 做一次 writes/reads 不对称纠错——凡是 agent writes 这个 key (或没有一个 agent reads)，就是一条潜在的隐性边 (跨 tick agent-agent reads)。凡是某个 key 只有 writes 没有 reads，说明信息通道缺失——此时编排器必须在 debug_report 里抛出 [隐性边警告]
