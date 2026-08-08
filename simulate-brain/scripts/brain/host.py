from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from agent_host import HostProtocol, ReplayProvider, drive_run

from .adaptive import AdaptiveEngine
from .providers import GenerationResult
from .store import BrainStore


OWNER = "simulate-brain"


def start_host_run(
    store: BrainStore, query: str, session_id: str, max_model_calls: int = 28,
    memory_seed_ids: list[str] | None = None,
) -> dict[str, Any]:
    protocol = HostProtocol(store.path)
    run_id = protocol.create(OWNER, {
        "query": query, "session_id": session_id, "max_model_calls": max_model_calls,
        "memory_seed_ids": memory_seed_ids,
    }, "brain-host")
    return resume_host_run(store, run_id)


def resume_host_run(store: BrainStore, run_id: str) -> dict[str, Any]:
    def execute(request: dict[str, Any], provider: ReplayProvider) -> dict[str, Any]:
        return AdaptiveEngine(provider, store=store).run(
            request["query"], request["session_id"],
            memory_seed_ids=request.get("memory_seed_ids"),
            max_model_calls=int(request["max_model_calls"]),
        ).to_dict()
    return drive_run(HostProtocol(store.path), OWNER, run_id, execute, GenerationResult)


def submit_host_result(
    store: BrainStore, run_id: str, job_id: str, response: dict[str, Any],
) -> dict[str, Any]:
    HostProtocol(store.path).submit(run_id, job_id, response)
    return resume_host_run(store, run_id)
