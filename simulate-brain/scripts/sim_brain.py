#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from brain import AdaptiveEngine, BrainEngine, BrainStore, FakeProvider
from brain.host import resume_host_run, start_host_run, submit_host_result


DEFAULT_DB = Path(__file__).resolve().parents[1] / ".sim_mem" / "brain.db"


def _print(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Adaptive simulate-brain runtime")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="SQLite state path")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="route and execute one task")
    run.add_argument("--input", help="user task; use '-' to read stdin")
    run.add_argument("--input-file", help="read the user task from a UTF-8 file")
    run.add_argument("--session", default="default")
    run.add_argument("--review", choices=["auto", "always", "never"], default="auto")
    run.add_argument("--provider", choices=["host", "fake"], default="host")
    run.add_argument("--mode", choices=["minimal", "adaptive-isolated"], default="adaptive-isolated")
    run.add_argument("--max-model-calls", type=int, default=None)
    run.add_argument("--memory-seed-id", action="append", help="explicit constellation seed; repeatable")
    run.add_argument("--json", action="store_true", help="print the full record")

    inspect = sub.add_parser("inspect", help="show one run and its events")
    inspect.add_argument("--run-id", required=True)

    listing = sub.add_parser("list", help="list recent runs")
    listing.add_argument("--session")
    listing.add_argument("--limit", type=int, default=20)
    session = sub.add_parser("session", help="inspect adaptive cross-tick state")
    session.add_argument("--session", required=True)
    constellation = sub.add_parser("constellation", help="inspect or explicitly import the memory constellation")
    constellation.add_argument("action", choices=["inspect", "import"])
    constellation.add_argument("--input-file", help="JSON document with nodes and edges")
    constellation.add_argument("--replace", action="store_true")
    sleep_inputs = sub.add_parser("sleep-inputs", help="inspect versioned pending sleep-cycle inputs")
    sleep_inputs.add_argument("--session")
    sleep_inputs.add_argument("--status", choices=["pending", "consumed"], default="pending")
    sleep_inputs.add_argument("--limit", type=int, default=100)
    resume = sub.add_parser("resume", help="resume a host-driven run")
    resume.add_argument("--run-id", required=True)
    submit = sub.add_parser("submit", help="submit one isolated host job result and continue")
    submit.add_argument("--run-id", required=True)
    submit.add_argument("--job-id", required=True)
    submit.add_argument("--result", help="JSON object returned by the isolated host agent")
    submit.add_argument("--result-file", help="UTF-8 JSON result file")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = BrainStore(args.db)
    if args.command == "inspect":
        value = store.inspect(args.run_id)
        if value is None:
            print(f"run not found: {args.run_id}", file=sys.stderr)
            return 2
        _print(value)
        return 0
    if args.command == "list":
        _print(store.list_runs(args.session, args.limit))
        return 0
    if args.command == "session":
        value = store.load_adaptive_session(args.session)
        if value is None:
            print(f"adaptive session not found: {args.session}", file=sys.stderr)
            return 2
        _print(value)
        return 0
    if args.command == "constellation":
        if args.action == "inspect":
            graph = store.load_constellation()
            _print({
                "nodes": [vars(node) for node in graph.nodes.values()],
                "edges": [vars(edge) for edge in graph.edges],
            })
            return 0
        if not args.input_file:
            print("constellation import requires --input-file", file=sys.stderr)
            return 2
        document = json.loads(Path(args.input_file).read_text(encoding="utf-8"))
        _print(store.import_constellation(document, replace=args.replace))
        return 0
    if args.command == "sleep-inputs":
        _print(store.list_sleep_inputs(args.session, args.status, args.limit))
        return 0
    if args.command == "resume":
        _print(resume_host_run(store, args.run_id))
        return 0
    if args.command == "submit":
        if bool(args.result) == bool(args.result_file):
            print("provide exactly one of --result or --result-file", file=sys.stderr)
            return 2
        raw = Path(args.result_file).read_text(encoding="utf-8") if args.result_file else args.result
        response = json.loads(raw)
        _print(submit_host_result(store, args.run_id, args.job_id, response))
        return 0

    if bool(args.input) == bool(args.input_file):
        print("provide exactly one of --input or --input-file", file=sys.stderr)
        return 2
    if args.input_file:
        query = Path(args.input_file).read_text(encoding="utf-8")
    elif args.input == "-":
        query = sys.stdin.read()
    else:
        query = args.input

    if args.provider == "host":
        if args.mode != "adaptive-isolated":
            print("host provider currently requires --mode adaptive-isolated", file=sys.stderr)
            return 2
        budget = args.max_model_calls if args.max_model_calls is not None else 28
        _print(start_host_run(store, query, args.session, budget, args.memory_seed_id))
        return 0
    provider = FakeProvider()
    if args.mode == "adaptive-isolated":
        budget = args.max_model_calls if args.max_model_calls is not None else 28
        result = AdaptiveEngine(provider, store=store).run(
            query, args.session, memory_seed_ids=args.memory_seed_id, max_model_calls=budget,
        )
        if args.json:
            _print(result.to_dict())
        elif result.final:
            print(result.final)
            if result.report:
                print(f"\n--- 人类可读报告 ---\n\n{result.report}", end="")
            print(f"\n[adaptive-isolated] verdict={result.verdict} calls={result.model_calls}", file=sys.stderr)
        else:
            print(result.error or f"tick ended with {result.verdict}", file=sys.stderr)
        return 0 if result.status == "completed" else 1

    budget = args.max_model_calls if args.max_model_calls is not None else 2
    record = BrainEngine(provider, store).run(query, args.session, args.review, max_model_calls=budget)
    if args.json:
        _print(record.to_dict())
    elif record.final:
        print(record.final)
        print(f"\n[{record.run_id}] route={record.route.value} calls={record.model_calls}", file=sys.stderr)
    else:
        print(record.error or "run failed", file=sys.stderr)
    return 0 if record.status.value == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
