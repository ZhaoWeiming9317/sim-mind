#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from cycle import FakeProvider, OpenAIProvider, SleepCycleEngine, SleepStore


DEFAULT_DB = Path(__file__).resolve().parents[2] / "simulate-brain" / ".sim_mem" / "brain.db"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Offline sleep-cycle memory consolidation")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--session")
    run.add_argument("--limit", type=int, default=100)
    run.add_argument("--dry-run", action="store_true")
    run.add_argument("--json", action="store_true")
    run.add_argument("--provider", choices=["openai", "fake"], default="openai")
    run.add_argument("--model", default="gpt-5-mini")
    run.add_argument("--max-model-calls", type=int, default=2)
    sub.add_parser("inspect")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = SleepStore(args.db)
    if args.command == "inspect":
        print(json.dumps(store.inspect(), ensure_ascii=False, indent=2))
        return 0
    provider = FakeProvider() if args.provider == "fake" else OpenAIProvider(args.model)
    result = SleepCycleEngine(store, provider).run(
        args.session, args.limit, args.dry_run, args.max_model_calls,
    )
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"[NREM] inputs={result.input_count} candidates={result.candidate_count} "
            f"nodes={result.nodes_added_or_reinforced} edges={result.edges_reinforced} "
            f"REM={result.rem_edges}/{result.rem_hypotheses} calls={result.model_calls} "
            f"pruned={result.edges_pruned} dry_run={result.dry_run}"
        )
    return 0 if result.status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
