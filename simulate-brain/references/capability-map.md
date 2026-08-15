# Capability preservation map

## Purpose

Reimplement the prototype without collapsing its cognitive mechanisms. Simplify orchestration and representation, not capability or isolation.

## Non-negotiable invariants

| Capability | Invariant to preserve | New implementation boundary |
|---|---|---|
| Cognitive isolation | Generator, Challenger, PD, Critic, and Arbitrator never share hidden reasoning or a common model transcript | Execute every role as a fresh stateless model call with an explicit Workspace projection |
| Mechanical orchestrator | The orchestrator never generates candidates, attacks, semantic scores, or verdicts | It only routes, validates schemas, applies deterministic rules, persists state, and dispatches isolated calls |
| Workspace blackboard | Agents communicate only through declared read/write keys | Use a typed per-tick Workspace; construct an allowlisted projection for every role from the Registry |
| Persistent state | Cross-tick signals survive independently from the ephemeral Workspace | Persist STM, entropy, competition logs, re-entry coalitions, collision debris, grounding challenges, and lateral carry-forward by session |
| Attention competition | Selected, peripheral, and discarded representations have different precision and lifecycles | Preserve Cowan capacity buckets and peripheral directed-retrieval cues |
| Evidence competition | Retrieved items are independently scored for current-focus relevance and direct contradiction with STM | Use an isolated Evidence Scorer, then deterministic capacity buckets and evidence-vs-belief collision routing |
| Generator/Challenger collision | Generator and Challenger remain isolated roles with explicit adversarial exchange | Generate candidates first, let isolated Challenger target their public structured content, then exchange only complete outputs in Collision Round |
| Structural collision sources | Collision quantity comes from independent tensions, never repeated calls or a larger arbitrary budget | Project frame/proxy conflict, Spotlight conflict, evidence-vs-belief, topology contradiction/resurrection, unresolved tension, grounding failure, re-entry, heartbeat, uncovered dimensions, and high-confidence PD patterns into stable collision-anchor lanes; require role consumption and an explicit Generator response |
| Collision closure | New attacks and spawns created during collision must meet the opposite role once | Run one bounded closure: Generator answers supplemental attacks and Challenger attacks Generator spawns; closure cannot create another generation |
| Emergent spawn | A collision may create a candidate not reducible to either initial side | Preserve collision spawns, provenance, concession verification, and orphan carry-forward |
| Pattern Detector phases | Problem framing, dimensions, observed patterns, coverage, and fusion are different operations | Phase 0 audits objective/proxy substitution before mapping dimensions; preserve semantic Round 1 and Fusion calls; compute Phase 1.5 mechanically |
| Critic independence | Critic selects its own comparison set and provides diagnostic scores, not the final decision | Pass full battlefield artifacts within capacity; keep scoring separate from arbitration |
| Arbitrator independence | Arbitrator may disagree with Critic and must inspect the surviving battlefield directly | Project candidates, collision log, high-severity challenges, and frame assessment independently; preserve RESPONSE/THINK_MORE/DCM |
| Dynamic self-selection | Dynamic capabilities receive broadcasts and decide whether to activate | Preserve Level 1 signal, null response, activation vector, and top-down reactivation |
| Lateral causality | Agent signals can alter another agent within or across ticks | Preserve bounded lateral signals, reactivation, and carry-forward, but dispatch lateral jobs only after an observable collision, evidence conflict, high-confidence pattern, or intent ambiguity |
| Collision lifecycle | Divergent/convergent mode reflects whether ideas are still changing | Bound and apply Critic's productive-collision count over the verified battlefield; keep cold/active FSM |
| Re-entry | Evaluation can causally alter later generation and challenge behavior | Preserve bounded Critic back-edge and adversarial cross-tick coalitions |
| Grounding | Unsupported or omitted assertions become future adversarial material | Preserve mechanical pointer checks, critical contradiction omission scans, a non-blocking probe below 0.6 grounding, and next-tick Challenger attacks |
| Offline memory bridge | Only accepted, grounded online results may become consolidation inputs | Isolated Memory Encoder emits story/candidate; atomically publish a versioned sleep outbox without touching the LTM graph |
| Fragmentation self-repair | Disconnected memory communities should perturb online search without fabricating knowledge | Sleep-cycle publishes weighted community status; severe fragmentation forces divergence and one volatile cross-community diversity probe |
| LTM ownership | Online cognition reads graph content and emits candidates; it never commits concepts or edges | Keep adaptive Tick graph-content read-only; allow only access-count telemetry, explicit offline/admin import, and sleep-cycle mutation |
| Delayed commitment | Convergent absolute claims can be withheld when type/magnitude is confused | Preserve DCM and THINK_MORE write restrictions |

## Two distinct structures

Do not merge these stores.

### Cognitive Effect Log

Records only effects that actually occurred: productive collision, a lateral target response, Critic re-entry, heartbeat challenge creation, a mode switch, or consumed cross-tick feedback. It is not a graph used for routing. Feed-forward writes and conditional calls remain in the ordinary execution trace.

### Memory constellation topology

Represents concepts and memories connected by `related_to`, `contradicts`, `REM_dream`, and `collision_dream` edges plus community membership. It produces controlled serendipity through:

1. lexical retrieval of directly relevant seed nodes;
2. one-hop topology expansion;
3. remote or cross-community peripheral probes;
4. DMN reverse selection during convergence;
5. Generator/Challenger conversion into topology-derived viewpoints;
6. mandatory `contradicts` challenges, explicit `collision_dream` adoption/rejection, and collision spawns with a complete provenance path;
7. later NREM/REM consolidation.

The run-event log is observability only and must never substitute for either topology.

## Implementation substitutions

These changes preserve behavior while reducing code complexity:

| Prototype mechanism | Replacement |
|---|---|
| Hand-written `submit_<phase>` methods | Explicit Python state machine plus Registry-owned Workspace projections and broadcast membership |
| Markdown as runtime schema | Python typed models; Markdown remains role instruction and design reference |
| Entire Workspace passed to every role | Registry-generated allowlisted projections |
| Repeated JSON parsing logic | Shared structured-output provider and schema validator |
| Multiple state JSON files as authority | Transactional SQLite session state with export adapters for sleep-cycle |
| Unbounded role context | Registry entries declaring pool, phase metadata, reads, writes, and broadcast membership; the stateful phase order remains explicit Python |
| Dashboard-only metrics | Structured trace plus optional rendered dashboard |

## Allowed adaptive savings

- Skip the full tick for simple requests through Pre-Tick Gate.
- Let Dynamic roles self-select out after the low-cost signal stage.
- Skip collision when Generator or Challenger returns null.
- Do not count an anchored attack as a collision unless Generator explicitly concedes, rebuts, or spawns from that exact attack.
- Trigger Causal Validator only from causal PD signals.
- Trigger Critic re-entry at most once.
- Trigger DMN only in convergent mode.
- Compute dimension coverage mechanically; unknown dimensions or targets remain explicitly unresolved rather than being guessed by another model.
- Degrade gracefully when sleep-cycle bridges have no data.

Do not save calls by asking one role to impersonate another.

## Delivery modes

- `minimal`: retain the current single-agent implementation only as an experimental control.
- `adaptive-isolated`: target implementation and future default; preserve all invariants above while activating expensive mechanisms conditionally.
- `proto`: untouched historical baseline outside this directory.
