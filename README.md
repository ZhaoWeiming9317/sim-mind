# sim-mind

A brain-inspired simulation framework for auditable multi-agent reasoning, persistent memory graphs, and offline sleep-cycle consolidation.

`sim-mind` separates **deterministic orchestration** (Python state machine, workspace isolation, schema validation, budgets, SQLite storage) from **semantic cognition** (isolated LLM role calls via a model-agnostic JSON job protocol). Every cognitive mechanism is evaluated by its observable **Cognitive Effect**—a demonstrable change in candidates, ranking, or conclusions under controlled comparison.

## Architecture Overview

```mermaid
flowchart LR
    U["User Input"] --> SB["simulate-brain\n(Online Adaptive Reasoning)"]
    MC[("Memory Constellation\n(Read-Only Graph)")] -. "Topological Probes" .-> SB
    SB --> |"Isolated Role Jobs\n(agent_host protocol)"| R["Isolated Roles\nPattern Detector · Retriever\nGenerator · Challenger · Critic\nCausal Validator · Arbitrator · Grounder"]
    R --> SB
    SB --> |"Final Output & Audit Report"| OUT["Auditable Response"]
    SB --> |"Atomic Sleep Outbox"| SC["sleep-cycle\n(Offline Consolidation)"]
    SC --> |"NREM Deterministic Consolidation\n+ REM Dream / Judge"| MC
```

## Core Design Principles

- **Strict Execution Boundaries**: Python owns routing, state transitions, pointer integrity checks, call budgets, storage, and retries; isolated subagents own semantic judgment through allowlisted workspace projections (deep-copied per role so roles cannot leak private reasoning).
- **Model-Agnostic Host Protocol (`agent_host`)**: The default `host` provider requires **zero model SDK or API-key dependencies**. Any LLM runtime or CLI executor (e.g., Grok API, Grok Build, Claude, OpenAI, or custom agents) that accepts a JSON job on stdin and returns schema-valid JSON on stdout can drive the cognitive loop.
- **Auditable Cognitive Effects**: Inspired by neuroscience concepts formalized in [`CONTEXT.md`](./CONTEXT.md), including:
  - **Memory Constellation**: Persistent concept/memory graph supplying non-obvious remote associations into active reasoning.
  - **Topological Collision**: Controlled confrontation between viewpoints derived from distinct memory paths or contradictory evidence.
  - **Offline Sleep Consolidation (`sleep-cycle`)**: Deterministic **NREM** consolidation + isolated **REM Dreamer / Judge** exploration, weighted community detection, and fragmentation-aware forgetting.

## Repository Structure

```text
sim-mind/
├── CONTEXT.md                 # Formal vocabulary for auditable cognitive mechanisms
├── agent_host/                # Model-agnostic JSON Job protocol & schema validator (v3)
│   └── protocol.py
├── simulate-brain/            # Production online reasoning engine (adaptive-isolated & minimal)
│   ├── SKILL.md               # Agent operating contract
│   ├── references/            # Capability map & runtime boundaries
│   └── scripts/
│       ├── sim_brain.py       # CLI runner (run / submit / inspect / session / constellation / sleep-inputs)
│       ├── brain/             # Routing, collision, competition, grounding, contracts, SQLite store
│       └── test_*.py          # 79 unit & architecture isolation tests
├── sleep-cycle/               # Production offline memory consolidation engine (NREM + REM)
│   ├── SKILL.md               # Consolidation operating contract
│   ├── references/            # Storage & phase boundary specification
│   └── scripts/
│       ├── sleep_cycle.py     # CLI runner (drain / submit / inspect)
│       ├── cycle/             # NREM consolidation, REM dream/judge, community & forgetting
│       └── test_sleep_cycle.py# 23 unit tests
├── simulate-brain-proto/      # Early multi-agent prototype (kept for reference/comparison)
└── sleep-cycle-proto/         # Early sleep consolidation prototype
```

## Quick Start

`sim-mind` uses the **Python 3 standard library**—no external dependencies are required to run smoke tests or the test suite.

### 1. Run a Smoke Test (Online Reasoning)

```bash
cd simulate-brain
python3 scripts/sim_brain.py run \
  --session demo \
  --provider fake \
  --input "Evaluate whether to split a monolith before scaling our agent pipeline."
```

Inspect session state or pending offline consolidation bundles:

```bash
python3 scripts/sim_brain.py session --session demo
python3 scripts/sim_brain.py sleep-inputs --session demo
python3 scripts/sim_brain.py constellation inspect
```

### 2. Run Offline Consolidation (`sleep-cycle`)

```bash
cd sleep-cycle
python3 scripts/sleep_cycle.py inspect
```

To drive `sleep-cycle` with any LLM CLI command that accepts one Job JSON on `stdin` and outputs the schema-matching JSON on `stdout`:

```bash
python3 scripts/sleep_cycle.py drain --executor-command '<your-llm-json-executor>'
```

### 3. Host-Driven Execution (Live LLM / Coding Agents)

When run with the default `--provider host`, `sim_brain.py` emits `status=waiting` along with a self-contained `job` (`system`, `payload`, `schema`, and `dispatch.required_capabilities`). Dispatch each job to a fresh isolated agent/LLM call and return its JSON output via:

```bash
python3 scripts/sim_brain.py submit \
  --run-id <run_id> \
  --job-id <job_id> \
  --result-file <result.json>
```

Schema violations and forged pointers are rejected automatically before state advances.

## Running Tests

All 102 unit tests run cleanly with Python's built-in `unittest`:

```bash
# Online reasoning & workspace isolation tests (79 tests)
(cd simulate-brain/scripts && python3 -m unittest discover -s . -p "test_*.py" -v)

# Offline sleep consolidation tests (23 tests)
(cd sleep-cycle/scripts && python3 -m unittest discover -s . -p "test_*.py" -v)
```

## Documentation

- [`CONTEXT.md`](./CONTEXT.md) — Core terminology and definitions of effective cognition
- [`simulate-brain/SKILL.md`](./simulate-brain/SKILL.md) — Online adaptive reasoning workflow & boundaries
- [`sleep-cycle/SKILL.md`](./sleep-cycle/SKILL.md) — Offline NREM/REM consolidation workflow & boundaries

## License

[MIT](./LICENSE)
