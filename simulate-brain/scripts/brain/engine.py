from __future__ import annotations

import uuid
from time import perf_counter
from typing import Any

from .models import Route, RunRecord, RunStatus
from .providers import ModelProvider
from .routing import route_query
from .store import BrainStore


DRAFT_SYSTEM = """You are the primary reasoning agent. Answer the user task accurately and directly.
For deliberate tasks, consider alternatives and the strongest counterargument internally before answering.
Use supplied evidence only when relevant and label uncertainty. Return exactly one JSON object with:
answer (string), summary (string <= 240 chars), claims (array of strings), uncertainties (array of strings)."""

REVIEW_SYSTEM = """You are a strict final-answer reviewer. Check correctness, unsupported claims,
instruction compliance, and whether the answer actually solves the task. Repair the answer when needed.
Return exactly one JSON object with: accepted (boolean), issues (array of strings),
final_answer (string), summary (string <= 240 chars)."""


def _require_object(value: dict[str, Any], required: tuple[str, ...], stage: str) -> dict[str, Any]:
    missing = [key for key in required if key not in value]
    if missing:
        raise ValueError(f"{stage} output missing fields: {', '.join(missing)}")
    return value


class BrainEngine:
    def __init__(self, provider: ModelProvider, store: BrainStore) -> None:
        self.provider = provider
        self.store = store

    def run(
        self,
        query: str,
        session_id: str = "default",
        review_mode: str = "auto",
        max_model_calls: int = 2,
    ) -> RunRecord:
        if max_model_calls < 1 or max_model_calls > 2:
            raise ValueError("max_model_calls must be 1 or 2")
        started = perf_counter()
        record = RunRecord(
            run_id=f"run_{uuid.uuid4().hex[:16]}",
            session_id=session_id,
            query=query,
            provider=type(self.provider).__name__,
        )
        self.store.create_run(record)
        try:
            record.status = RunStatus.RUNNING
            decision = route_query(query, review_mode)
            record.route = decision.route
            record.reasons = decision.reasons
            self.store.save_run(record)
            self.store.add_event(record.run_id, "routed", {
                "route": decision.route.value, "reasons": decision.reasons, "review": decision.review,
            })

            if decision.route == Route.RETRIEVE:
                record.evidence = self.store.recent_memories(session_id)
                self.store.add_event(record.run_id, "retrieved", {"count": len(record.evidence)})

            payload = {
                "kind": "draft",
                "query": query,
                "route": decision.route.value,
                "evidence": record.evidence,
                "instructions": "Be concise for direct tasks; analyze alternatives for deliberate tasks.",
            }
            draft_result = self.provider.generate(DRAFT_SYSTEM, payload)
            record.draft = _require_object(
                draft_result.data,
                ("answer", "summary", "claims", "uncertainties"),
                "draft",
            )
            record.model_calls += 1
            self._add_usage(record, draft_result.usage)
            self.store.add_event(record.run_id, "drafted", {"model_calls": record.model_calls})

            if decision.review and max_model_calls >= 2:
                review_result = self.provider.generate(REVIEW_SYSTEM, {
                    "kind": "review", "query": query, "draft": record.draft,
                    "evidence": record.evidence,
                })
                record.review = _require_object(
                    review_result.data,
                    ("accepted", "issues", "final_answer", "summary"),
                    "review",
                )
                record.model_calls += 1
                self._add_usage(record, review_result.usage)
                record.final = str(record.review["final_answer"])
                summary = str(record.review["summary"])
                self.store.add_event(record.run_id, "reviewed", {
                    "accepted": bool(record.review["accepted"]),
                    "issue_count": len(record.review["issues"]),
                    "model_calls": record.model_calls,
                })
            else:
                if decision.review:
                    record.reasons.append("review_skipped_budget")
                    self.store.add_event(record.run_id, "review_skipped", {"max_model_calls": max_model_calls})
                record.final = str(record.draft["answer"])
                summary = str(record.draft["summary"])

            record.status = RunStatus.COMPLETED
            self.store.add_memory(record, summary[:240])
            self.store.add_event(record.run_id, "completed", {"model_calls": record.model_calls})
        except Exception as exc:
            record.status = RunStatus.FAILED
            record.error = f"{type(exc).__name__}: {exc}"
            self.store.add_event(record.run_id, "failed", {"error": record.error})
        finally:
            record.duration_ms = round((perf_counter() - started) * 1000)
            self.store.save_run(record)
        return record

    @staticmethod
    def _add_usage(record: RunRecord, usage: dict[str, int]) -> None:
        for key in ("input_tokens", "output_tokens", "total_tokens"):
            record.usage[key] += int(usage.get(key, 0))
