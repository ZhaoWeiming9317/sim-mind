# Runtime reference

## Contents

- Architecture
- Routing
- State and storage
- Model contract
- Extension rules

## Architecture

The runtime has two deliberately separate modes:

- `minimal`: bounded `route -> draft -> review(optional) -> persist`; experimental control only.
- `adaptive-isolated`: typed Workspace, Registry-projected role calls, collision, cognitive effect logging, arbitration, and constellation retrieval; target architecture under implementation.

The adaptive hard limit defaults to 26 model calls. Skip uses one isolated Gate call. Active call counts vary because Core and Dynamic roles may select out, while Intent Drift, DMN, Collision, active-role lateral passes, Causal Validator, and one Critic re-entry are conditional.

Every adaptive role executes in a fresh stateless model call. The orchestrator cannot analyze content and agents cannot read undeclared Workspace paths. After a RESPONSE, Grounder decomposes the answer and selects support pointers; deterministic code only checks pointer existence and omission relationships. Failed checks become next-tick Challenger input.

Generator, Challenger, Retriever, and Pattern Detector use a Level 1 `{relevance, headline}` signal plus nullable content. `relevance=-3` requires `response=null`; `relevance=3` requires non-empty content. Registry order drives the broadcast set. Selected-out roles skip dependent Collision/lateral work and stay absent from the activation vector unless bounded top-down reactivation succeeds. Dynamic roles receive activation history and may lower their threshold after three silent ticks.

Intent Drift may terminate a cross-tick ambiguity as `CLARIFY`. PD Phase 0 also audits whether Spotlight substituted a measurable proxy for the user's actual decision objective; Generator, Challenger, Critic, and Arbitrator consume that assessment. High-confidence PD signals enter Arbitrator's Workspace directly; a separate `causal_kind` enum triggers Causal Validator without constraining free-text pattern labels. Critic's bounded `productive_collision` count drives the next divergent/convergent mode. Belief revisions and unresolved winner attacks re-enter the next tick; five convergent ticks emit a common-blindness warning.

## Routing

The deterministic router returns:

- `direct`: concise requests without complexity or evidence signals.
- `deliberate`: design, analysis, debugging, comparison, or long requests.
- `retrieve`: requests that explicitly need current, cited, historical, or session evidence.

In minimal mode, `review_mode` modifies review behavior:

- `auto`: review deliberate/retrieval tasks when risk or complexity warrants it.
- `always`: always run the reviewer.
- `never`: never run the reviewer.

## State and storage

Run states are `created`, `running`, `completed`, and `failed`. SQLite contains:

- `runs`: immutable input plus current output/status, provider, latency, model-call count, and token usage.
- `events`: ordered state-transition and model-call trace.
- `memories`: compact completed-run summaries scoped by session.

The runtime never writes the prototype databases. The Cognitive Effect Log, Memory Constellation, and ordinary execution trace are separate representations and must not be conflated.

`constellation_nodes` and `constellation_edges` persist the controlled-serendipity graph. The active runtime is read-only over graph content; it only increments `constellation_node_meta.access_count` for nodes actually injected as seeds or topology probes. The explicit `constellation import` command is the offline/admin graph-write boundary and validates inspiration edge types, strengths, and endpoints before committing.

`adaptive_story` stores self-contained episodic entries. `sleep_outbox` is the versioned, transactional bridge to offline consolidation. Each RESPONSE commits adaptive session state, story, and one `schema_version=1` outbox item in the same SQLite transaction. Memory Encoder owns semantic reuse judgment; deterministic code owns source-pointer validation and envelope construction. Skip and THINK_MORE never enqueue an item.

The adaptive runtime reads the latest sleep-cycle fragmentation report. `severely_fragmented` forces divergent mode and permits one volatile cross-community `diversity_probe`. This probe is a Workspace retrieval cue only; it never becomes a constellation edge unless a later REM Dream/Judge cycle independently validates and persists an association.

## Model contract

The default host-neutral protocol persists a versioned run and exposes exactly one pending model job at a time. Each job contains `dispatch.protocol_version`, required capabilities, `system`, allowlisted `payload`, and required JSON `schema`. `submit` validates the full supported schema before completing a Job; an invalid response remains pending for correction. The main agent must obey `dispatch`, pass its `required_capabilities` to a fresh isolated subagent, and submit only its result. Retriever declares `native_external_retrieval`; a host that cannot supply it must not invent evidence. Deterministic replay consumes completed jobs in sequence and stops at the next pending job. A pending run created under an older protocol fails explicitly and must be restarted instead of replaying changed contracts. A host without the declared capabilities must report full mode unsupported rather than perform the role in the main context.

In-process adapters used by tests implement `generate(system, payload, schema) -> GenerationResult`. Results contain structured data and optional normalized token usage.

Draft output:

```json
{"answer":"...", "summary":"...", "claims":["..."], "uncertainties":["..."]}
```

Review output:

```json
{"accepted":true, "issues":[], "final_answer":"...", "summary":"..."}
```

The runtime validates required fields and fails the run instead of silently inventing missing output.

## Extension rules

- Add capabilities as typed tools or provider adapters, not new personas by default.
- Add a second agent only when an evaluation demonstrates measurable improvement.
- Keep side effects behind explicit CLI commands and preserve `--db` isolation for comparisons.
- Keep model-call and review budgets visible in every run record.
