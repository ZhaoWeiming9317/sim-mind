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

Use `--session <id>` to limit one session, `--limit <n>` to bound work, and `--dry-run` to inspect the full patch without committing or consuming inputs. REM uses the OpenAI provider by default only when probes exist; use `--provider fake` for deterministic local tests. Override `--db` only when the simulate-brain database is elsewhere.

Inspect the graph and queue with:

```bash
python3 scripts/sleep_cycle.py inspect
```

## Preserve boundaries

- Let simulate-brain own STM, story encoding, grounding, and LTM candidate judgment.
- Let sleep-cycle own constellation writes, consolidation, dream edges, community analysis, and forgetting.
- Keep NREM deterministic. Introduce novelty only in the isolated REM Dream/Judge stages.
- Let Python select bounded remote/cross-community/elimination probes; let Dreamer hypothesize and a fresh Judge accept only `+3` associations.
- Recompute weighted communities after NREM/REM. Publish severe fragmentation for simulate-brain and keep diversity probes volatile rather than inventing persistent edges.
- Forget only nodes that are low-importance, single-occurrence, inaccessible, weakly connected, and stale for at least three committed cycles.
- Commit graph mutations and outbox consumption in one transaction.
- Never import from or edit `../sleep-cycle-proto` or `../simulate-brain-proto`.

Read [references/runtime.md](references/runtime.md) before changing storage, patch, or phase boundaries.
