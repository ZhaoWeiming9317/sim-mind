# Runtime contract

## Input

Read pending `sleep_outbox` rows from the simulate-brain SQLite database. Version 1 contains session/tick, STM, story, optional grounded LTM candidate, competition history, collision debris, activation history, and grounding audit.

Skip rows without an LTM candidate for graph construction, but consume them on a successful commit so the queue advances.

## NREM

1. Normalize and deterministically deduplicate candidate summaries.
2. Create stable node IDs from summary hashes or reinforce the closest lexical match.
3. Scale all edge strengths by `0.8`.
4. Add `related_to` reinforcement between distinct adjacent accepted memories from the same session.
5. Cap strengths at `0.4` and remove edges below `0.02`.
6. Atomically upsert graph changes and mark the exact input rows consumed.

NREM must not generate semantic associations.

Before NREM weighting, deduplicate per-session activation history and estimate cross-tick conditional agent activation. Persist the auditable CD edge list in the patch and cap its global Hebbian weight correction at `0.1`. Treat it as a selection-topology signal, never as proof of semantic causality.

## REM

1. Mechanically prioritize elimination-replay pairs, cross-community pairs, and topologically unconnected remote endpoints.
2. Expose a bounded probe set as one host-neutral Dreamer job; run it in a fresh AI context. Hypotheses cannot add or alter endpoint IDs.
3. Submit its JSON and expose a Judge job; run that in another fresh context with hypotheses plus an endpoint catalog, but no Dreamer transcript or episodic context.
4. Accept only score `+3`; stabilize accepted associations as `REM_dream` (`0.08`) or `collision_dream` (`0.10`) edges.
5. Commit accepted dream edges in the same transaction as NREM and outbox consumption. Any schema, endpoint, or budget failure leaves the entire batch pending.

## Community and fragmentation

Run deterministic weighted modularity optimization on the projected post-NREM/REM graph. Persist compact integer community assignments on nodes and append a fragmentation report per committed cycle.

- `insufficient_data`: fewer than four nodes.
- `integrated`: no material modular split.
- `fragmented`: at least two communities with modularity `>=0.2`.
- `severely_fragmented`: no edges among at least four nodes, or at least three balanced communities with modularity `>=0.35`.

simulate-brain reads only the latest report. Severe fragmentation forces divergent mode and injects one volatile highest-importance node from another community as a `diversity_probe`; it does not persist a fabricated edge.

## Forgetting

Increment `stale_cycles` on every committed maintenance cycle and reset it when a node is reinforced. Remove a node only when all conditions hold: stale for at least three cycles, importance below `0.35`, repetition at most one, access count zero, and strongest projected edge below `0.05`. Remove incident edges and occurrence metadata in the same transaction. Reinforced and strongly connected memories are protected.

## Stores

- `constellation_nodes` / `constellation_edges`: shared graph read by simulate-brain.
- `constellation_node_meta`: sleep-cycle provenance, repetition, and access metadata.
- `constellation_occurrences`: every session/tick occurrence of a deduplicated node, preserving per-session Hebbian order.
- `sleep_runs`: auditable consolidation summaries.
- `sleep_outbox`: input queue; only its status fields are mutated by sleep-cycle.
