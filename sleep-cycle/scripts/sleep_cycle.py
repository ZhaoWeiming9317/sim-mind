#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

from cycle import FakeProvider, SleepCycleEngine, SleepStore
from cycle.host import resume_host_run, start_host_run, submit_host_result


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
    run.add_argument("--provider", choices=["host", "fake"], default="host")
    run.add_argument("--max-model-calls", type=int, default=4)
    plan = sub.add_parser("plan", help="preview deterministic NREM patch and REM probes without model jobs")
    plan.add_argument("--session")
    plan.add_argument("--limit", type=int, default=100)
    drain = sub.add_parser("drain", help="drive host jobs through any JSON stdin/stdout executor command")
    drain.add_argument("--session")
    drain.add_argument("--limit", type=int, default=100)
    drain.add_argument("--dry-run", action="store_true")
    drain.add_argument("--max-model-calls", type=int, default=4)
    drain.add_argument("--executor-command", required=True)
    sub.add_parser("inspect")
    resume = sub.add_parser("resume", help="resume a host-driven sleep run")
    resume.add_argument("--run-id", required=True)
    submit = sub.add_parser("submit", help="submit one isolated host job result and continue")
    submit.add_argument("--run-id", required=True)
    submit.add_argument("--job-id", required=True)
    submit.add_argument("--result", help="JSON object returned by the isolated host agent")
    submit.add_argument("--result-file", help="UTF-8 JSON result file")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = SleepStore(args.db)
    if args.command == "inspect":
        print(json.dumps(store.inspect(), ensure_ascii=False, indent=2))
        return 0
    if args.command == "plan":
        print(json.dumps(
            SleepCycleEngine(store).plan(args.session, args.limit), ensure_ascii=False, indent=2,
        ))
        return 0
    if args.command == "drain":
        state = start_host_run(
            store, args.session, args.limit, args.dry_run, args.max_model_calls,
        )
        command = shlex.split(args.executor_command)
        if not command:
            print("executor command must not be empty", file=sys.stderr)
            return 2
        while state["status"] == "waiting":
            job = state["job"]
            completed = subprocess.run(
                command, input=json.dumps(job, ensure_ascii=False), text=True,
                capture_output=True, check=False,
            )
            if completed.returncode != 0:
                print(completed.stderr or "executor command failed", file=sys.stderr)
                return completed.returncode or 1
            try:
                response = json.loads(completed.stdout)
            except json.JSONDecodeError as exc:
                print(f"executor returned invalid JSON: {exc}", file=sys.stderr)
                return 2
            state = submit_host_result(store, state["run_id"], job["job_id"], response)
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return 0 if state["status"] == "completed" else 1
    if args.command == "resume":
        print(json.dumps(resume_host_run(store, args.run_id), ensure_ascii=False, indent=2))
        return 0
    if args.command == "submit":
        if bool(args.result) == bool(args.result_file):
            print("provide exactly one of --result or --result-file", file=sys.stderr)
            return 2
        raw = Path(args.result_file).read_text(encoding="utf-8") if args.result_file else args.result
        response = json.loads(raw)
        value = submit_host_result(store, args.run_id, args.job_id, response)
        print(json.dumps(value, ensure_ascii=False, indent=2))
        return 0
    if args.provider == "host":
        value = start_host_run(store, args.session, args.limit, args.dry_run, args.max_model_calls)
        print(json.dumps(value, ensure_ascii=False, indent=2))
        return 0
    result = SleepCycleEngine(store, FakeProvider()).run(
        args.session, args.limit, args.dry_run, args.max_model_calls,
    )
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"[NREM] inputs={result.input_count} candidates={result.candidate_count} "
            f"nodes={result.nodes_added_or_reinforced} edges={result.edges_reinforced} "
            f"REM={result.rem_edges}/{result.rem_hypotheses} calls={result.model_calls} "
            f"reentry={result.rem_reentry_rounds} "
            f"pruned={result.edges_pruned} dry_run={result.dry_run}"
        )
    return 0 if result.status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
