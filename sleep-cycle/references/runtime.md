# Runtime contract

## Input

Read pending `sleep_outbox` rows from the simulate-brain SQLite database. Version 1 contains session/tick, STM, story, optional grounded LTM candidate, competition history, collision debris, activation history, and grounding audit.

Skip rows without an LTM candidate for graph construction, but consume them on a successful commit so the queue advances.

## NREM

1. Normalize and deterministically deduplicate candidate summaries.
2. Create stable node IDs from summary hashes or reinforce the closest lexical match.
3. Scale all edge strengths by `0.8`.
4. Add `related_to` reinforcement between distinct adjacent accepted memories from the same session.
5. When normalized importance spans at least two discrete levels, add a separate Phase II transition increment to those temporal pairs; this flag also widens REM traversal.
6. Cap strengths at `0.4` and remove edges below `0.02`.
7. Atomically upsert graph changes and mark the exact input rows consumed.

NREM must not generate semantic associations.

Before NREM weighting, deduplicate per-session activation history and estimate cross-tick conditional agent activation. For each same-session temporal memory edge, match its two tick vectors to concrete source/target Agent pairs and apply only the strongest corresponding CTE, capped at a `0.1` boost. Persist both the CD graph and applied edge corrections in the patch. Treat this as a selection-topology signal, never as proof of semantic causality.

## REM

1. Select high-importance and community-representative seeds, then perform reproducible weighted walks with transition probability proportional to edge strength. NREM Phase II raises the maximum walk length from three to six.
2. Prioritize elimination replay, non-adjacent endpoints from one path, and remote endpoints across paths. Every probe carries its traversed node IDs.
3. Expose the bounded probes as one host-neutral Dreamer job in a fresh context. Hypotheses cannot add or alter endpoint IDs and must label associations `related_to` or `contradicts`.
4. Run Judge in another fresh context with hypotheses plus endpoint catalog, but no Dreamer transcript or episodic context. Judge scores semantic plausibility, novelty, and actionability independently.
5. Rejected hypotheses with a concrete `dh_reason` may trigger one replacement Dream call and one final Judge call; no second re-entry is possible. The normal path uses two calls and the re-entry path uses four.
6. Stabilize accepted associations as `REM_dream` (`0.08`), `collision_dream` (`0.10`), or capped strong `contradicts` (`0.40`) edges.
7. Commit accepted dream edges in the same transaction as NREM and outbox consumption. Any schema, endpoint, or budget failure leaves the entire batch pending.

## Community and fragmentation

Run deterministic weighted modularity optimization on the projected post-NREM/REM graph. Persist compact integer community assignments on nodes and append a fragmentation report per committed cycle.

- `insufficient_data`: fewer than four nodes.
- `integrated`: no material modular split.
- `fragmented`: at least two communities with modularity `>=0.2`.
- `severely_fragmented`: no edges among at least four nodes, or at least three balanced communities with modularity `>=0.35`.

simulate-brain reads only the latest report. Severe fragmentation forces divergent mode and injects one volatile highest-importance node from another community as a `diversity_probe`; it does not persist a fabricated edge.

## Forgetting

Increment `stale_cycles` on every committed maintenance cycle and reset it when a node is reinforced. Under integrated memory, remove a node only when all conditions hold: stale for at least three cycles, importance below `0.35`, repetition at most one, access count zero, and strongest projected edge below `0.05`. Fragmentation score `0.3–0.6` tightens these deletion gates to `4/0.28/0.04`; severe fragmentation uses `5/0.20/0.02`. Persist the selected policy and the final post-REM isolated-node list in the patch. Remove incident edges and occurrence metadata in the same transaction. Reinforced, accessed, strongly connected, and fragmentation-protected memories survive.

## Stores

- `constellation_nodes` / `constellation_edges`: shared graph read by simulate-brain.
- `constellation_node_meta`: sleep-cycle provenance, repetition, and access metadata.
- `constellation_occurrences`: every session/tick occurrence of a deduplicated node, preserving per-session Hebbian order.
- `sleep_runs`: auditable consolidation summaries.
- `sleep_outbox`: input queue; only its status fields are mutated by sleep-cycle.
