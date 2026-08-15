---
name: simulate-brain
description: Run an adaptive, auditable reasoning workflow that routes simple tasks directly and uses optional evidence retrieval and review for complex tasks. Use when a task benefits from deliberate analysis, adversarial checking, persistent session memory, or comparison with the simulate-brain prototype.
---

# Simulate Brain

Use the deterministic runner instead of manually role-playing agents in one shared context. `adaptive-isolated` is the new architecture; `minimal` remains only a comparison control.

## Run a task

1. Execute:

   ```bash
   python3 scripts/sim_brain.py run --session <session> --input '<task>'
   ```

2. The default mode is `adaptive-isolated`; use `--mode minimal` only as the single-agent comparison control.
3. The default `host` provider has no model SDK or API-key dependency. When the command returns `status=waiting`, obey `job.dispatch`: the main agent must pass `job.system`, `job.payload`, `job.schema`, and `job.dispatch.required_capabilities` to a fresh isolated subagent, confirm that the subagent has those capabilities, then submit only that subagent's JSON with `submit --run-id <run> --job-id <job> --result-file <json>`. Submit fully validates the schema and leaves invalid Jobs pending for correction. Retriever jobs require native external retrieval; never substitute model memory or an invented citation. Repeat with the returned job until completion. If a required capability or isolated subagent is unavailable, report that full mode is unsupported; never let the main agent synthesize or merge a role response. Use `--provider fake` only for smoke tests.
4. In `minimal` mode, add `--review always` for high-stakes checking or `--review never` when latency matters more than critique. Pass `--max-model-calls 1` to enforce its single-call budget.
   The adaptive default hard limit is 26 calls; selected-out roles and their dependent collision, lateral, causal, drift, and re-entry branches consume no further calls. Override it explicitly for experiments.
5. Use `--input -` for stdin or `--input-file <path>` to avoid shell quoting problems.
6. Read the final answer from `output.final`; deterministic formatting assembles `output.report` from Arbitrator, Grounder, Evidence, Collision, and Challenger artifacts without another model call. Use `--json` for the complete run record.

## Inspect state

Run `inspect --run-id <id>` for one minimal trace, `list --session <session>` for recent minimal runs, or `session --session <session>` for adaptive cross-tick state. Runtime state lives in `.sim_mem/brain.db` unless `--db` overrides it.

Inspect the persistent memory graph with `constellation inspect`. Import an offline-produced graph with `constellation import --input-file <graph.json>`; add `--replace` only for an intentional full replacement. Adaptive ticks read this graph but never write it. Use repeatable `--memory-seed-id <id>` to reproduce a specific topological probe; otherwise lexical seeding is automatic.

Inspect pending offline consolidation inputs with `sleep-inputs [--session <session>]`. A RESPONSE atomically publishes a versioned bundle containing STM, self-contained story, optional grounded LTM candidate, competition history, collision debris, activation history, and grounding audit. THINK_MORE and skip publish nothing. Treat this outbox as the new sleep-cycle input authority.

## Preserve execution boundaries

- Let Python own routing, state transitions, pointer checks, budgets, storage, and retries; it must not make semantic judgments.
- Let isolated role calls own semantic work through allowlisted Workspace projections.
- Treat Intent Drift `ask-to-clarify` as an early exit, but let `brief-back` continue the tick and surface its alignment note in the final report while Critic receives the ambiguity signal.
- Preserve Generator, Challenger, Pattern Detector, Critic, Arbitrator, Retriever, DMN, Causal Validator, and Grounder boundaries. Pattern Detector Phase 0 must audit the Spotlight frame itself: distinguish the user's decision objective from a convenient proxy, surface missing perspectives, and propose alternative frames before candidate generation.
- Treat Retriever and Pattern Detector output as Level 1 signal plus `response|null`; selected-out roles must not leak placeholder content into downstream phases. Route retrieved evidence through the isolated Evidence Scorer before deterministic capacity gating; direct evidence-vs-STM contradiction becomes a Generator collision anchor.
- Let Generator and Challenger also return `response|null`; skip Collision and role-specific lateral work when either is absent. Let the Registry drive the broadcast set.
- Keep collision, event-triggered lateral passes, bounded re-entry, Memory Constellation, Cognitive Effect Log, and next-tick grounding feedback observable. The Effect Log records only demonstrated changes, never feed-forward writes or conditional calls. Run lateral work only after collision activity, evidence-vs-belief conflict, a high-confidence pattern, or intent ambiguity; persist the trigger reasons. When mechanical grounding falls below 0.6, append a non-blocking evidence probe to the response and preserve its unsupported/omitted targets for the next Challenger tick.
- Treat `think.collision_anchors` as separate structural lanes. Frame/proxy conflict, Spotlight conflict, evidence-vs-belief, topology contradiction, adopted collision dreams, unresolved tension, grounding failure, re-entry, heartbeat, uncovered dimensions, and high-confidence PD patterns must not be collapsed into one generic attack. An anchored challenge is effective only after an exact Generator concession, rebuttal, or spawn; silence is a failed run, not zero-intensity agreement.
- Close Collision Round exactly once: Generator must answer newly introduced supplemental attacks and Challenger must attack newly generated collision spawns. Closure outputs cannot spawn again, so this restores reciprocity without an unbounded loop.
- Let Memory Encoder create story and optional LTM candidates; let Python validate grounding refs and publish the sleep outbox, never LTM graph mutations.
- Never edit or import from `../simulate-brain-proto`; it is the comparison baseline.

For schemas, state transitions, and extension points, read [references/runtime.md](references/runtime.md).
Before changing orchestration or agent boundaries, read [references/capability-map.md](references/capability-map.md). Its cognitive-isolation and topology invariants are mandatory.
