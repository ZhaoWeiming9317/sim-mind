---
name: sleep-cycle
description: Consolidate accepted simulate-brain outputs into the persistent memory constellation through an offline, atomic NREM/REM pipeline. Use after one or more adaptive sessions have pending sleep_outbox items, when inspecting memory consolidation, or when running controlled memory maintenance and forgetting.
---

# Sleep Cycle

Consume versioned `simulate-brain` sleep inputs; never read hidden role transcripts or modify online session cognition.

## Run consolidation

Execute:

```bash
python3 scripts/sleep_cycle.py run --json
```

Use `plan --session <id> --limit <n>` for a deterministic preview that creates no model jobs or batch claim. Use `run --dry-run` when REM judgments should execute without graph writes or outbox consumption. Formal runs atomically claim their input batch with a recoverable lease. The default host protocol needs no model SDK or API key. If REM returns `status=waiting`, obey `job.dispatch`: the main agent must delegate the job to a fresh isolated subagent and submit only its schema-valid JSON with `submit --run-id <run> --job-id <job> --result-file <json>`. Repeat with a different fresh context for Judge. A rejected association with diagnostic feedback may produce exactly one additional fresh Dream/Judge pair; the default budget is four calls. If isolated subagents are unavailable, report that full mode is unsupported; the main agent must not perform or merge Dreamer/Judge work. Use `--provider fake` only for deterministic smoke tests.

Any AI command that accepts one Job as JSON on stdin and returns only the schema response as JSON on stdout can drive the loop without an SDK:

```bash
python3 scripts/sleep_cycle.py drain --executor-command '<ai-json-executor>'
```

Inspect the graph and queue with:

```bash
python3 scripts/sleep_cycle.py inspect
```

## Preserve boundaries

- Let simulate-brain own STM, story encoding, grounding, and LTM candidate judgment.
- Let sleep-cycle own constellation writes, consolidation, dream edges, community analysis, and forgetting.
- Keep NREM deterministic. Introduce novelty only in the isolated REM Dream/Judge stages.
- Activate NREM Phase II only when accepted-memory importance spans at least two discrete levels; reinforce the same-session temporal pairs with its separate transition increment rather than using the flag only to widen REM.
- Apply causal-density correction locally: match each adjacent memory pair's source/target tick activation vectors to a concrete Agent→Agent CTE. Never spread a global mean boost across unrelated edges.
- Let Python perform reproducible strength-weighted graph walks and select bounded path/cross-path/elimination probes. Dreamer may label a fixed endpoint pair `related_to` or `contradicts`; a fresh Judge scores plausibility, novelty, and actionability. Permit at most one diagnostic Judge→Dream re-entry.
- Recompute weighted communities after NREM/REM. Publish severe fragmentation for simulate-brain and keep diversity probes volatile rather than inventing persistent edges.
- Forget only nodes that are low-importance, single-occurrence, inaccessible, weakly connected, and stale. Raise the stale requirement and lower deletion thresholds as fragmentation increases so disconnected memories survive long enough for later REM integration.
- Commit graph mutations and outbox consumption in one transaction.
- Never import from or edit `../sleep-cycle-proto` or `../simulate-brain-proto`.

Read [references/runtime.md](references/runtime.md) before changing storage, patch, or phase boundaries.
