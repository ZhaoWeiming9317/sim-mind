from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from agent_host import HostProtocol, ReplayProvider, drive_run

from .engine import SleepCycleEngine
from .providers import GenerationResult
from .store import SleepStore


OWNER = "sleep-cycle"


def start_host_run(
    store: SleepStore, session_id: str | None = None, limit: int = 100,
    dry_run: bool = False, max_model_calls: int = 4,
) -> dict[str, Any]:
    protocol = HostProtocol(store.path)
    run_id = protocol.create(OWNER, {
        "session_id": session_id, "limit": limit, "dry_run": dry_run,
        "max_model_calls": max_model_calls,
    }, "sleep-host")
    return resume_host_run(store, run_id)


def resume_host_run(store: SleepStore, run_id: str) -> dict[str, Any]:
    def execute(request: dict[str, Any], provider: ReplayProvider) -> dict[str, Any]:
        return SleepCycleEngine(store, provider).run(
            request.get("session_id"), int(request["limit"]), bool(request["dry_run"]),
            int(request["max_model_calls"]), claim_id=run_id,
        ).to_dict()
    return drive_run(HostProtocol(store.path), OWNER, run_id, execute, GenerationResult)


def submit_host_result(
    store: SleepStore, run_id: str, job_id: str, response: dict[str, Any],
) -> dict[str, Any]:
    HostProtocol(store.path).submit(run_id, job_id, response)
    return resume_host_run(store, run_id)
