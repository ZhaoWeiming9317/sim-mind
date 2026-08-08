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
- `adaptive-isolated`: typed Workspace, Registry-projected role calls, collision, causal topology, arbitration, and constellation retrieval; target architecture under implementation.

The adaptive hard limit defaults to 24 model calls. Skip uses one isolated Gate call. A normal active RESPONSE uses 21, including Grounder, Memory Encoder, and the Reporter (the last voice before the answer leaves the system); DMN and the single bounded Critic re-entry consume only their conditional allowance.

Every adaptive role executes in a fresh stateless model call. The orchestrator cannot analyze content and agents cannot read undeclared Workspace paths. After a RESPONSE, Grounder decomposes the answer and selects support pointers; deterministic code only checks pointer existence and omission relationships. Failed checks become next-tick Challenger input.

Retriever and Pattern Detector use the same dynamic envelope: a Level 1 `{relevance, headline}` signal plus a nullable content response. `relevance=-3` requires `response=null`; `relevance=3` requires non-empty content. Deterministic validation rejects inconsistent envelopes. Selected-out roles stay absent from the activation vector and cannot trigger downstream chains unless a bounded top-down reactivation produces a new valid response.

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

The runtime never writes the prototype databases. The cognitive causal topology, memory constellation topology, and observability events are separate data classes/stores and must not be conflated.

`constellation_nodes` and `constellation_edges` persist the controlled-serendipity graph. The active runtime is read-only over these tables. The explicit `constellation import` command is the offline/admin write boundary and validates inspiration edge types, strengths, and endpoints before committing.

`adaptive_story` stores self-contained episodic entries. `sleep_outbox` is the versioned, transactional bridge to offline consolidation. Each RESPONSE commits adaptive session state, story, and one `schema_version=1` outbox item in the same SQLite transaction. Memory Encoder owns semantic reuse judgment; deterministic code owns source-pointer validation and envelope construction. Skip and THINK_MORE never enqueue an item.

The adaptive runtime reads the latest sleep-cycle fragmentation report. `severely_fragmented` forces divergent mode and permits one volatile cross-community `diversity_probe`. This probe is a Workspace retrieval cue only; it never becomes a constellation edge unless a later REM Dream/Judge cycle independently validates and persists an association.

## Model contract

The default host-neutral protocol persists a run and exposes exactly one pending model job at a time. Each job contains `system`, allowlisted `payload`, and required JSON `schema`. Execute it in a fresh AI context and submit the JSON result; deterministic replay resumes from the beginning, consumes completed jobs in sequence, and stops at the next pending job. This preserves cognitive isolation without importing a vendor SDK. The main orchestrator may dispatch and submit but must not semantically answer a role's job.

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
