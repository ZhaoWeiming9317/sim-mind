from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class GenerationResult:
    data: dict[str, Any]
    usage: dict[str, int] = field(default_factory=dict)


class ModelProvider(Protocol):
    def generate(
        self, system: str, payload: dict[str, Any], schema: dict[str, Any],
    ) -> GenerationResult: ...


class FakeProvider:
    def __init__(self) -> None:
        self.calls = 0

    def generate(
        self, system: str, payload: dict[str, Any], schema: dict[str, Any],
    ) -> GenerationResult:
        self.calls += 1
        if payload["kind"] == "rem_dream":
            hypotheses = [{
                "hypothesis_id": f"hyp-{index}", "probe_id": probe["probe_id"],
                "from_id": probe["from_id"], "to_id": probe["to_id"],
                "association_type": "shared hidden constraint",
                "rationale": f"Both memories reorganize around {probe['trigger']}.",
            } for index, probe in enumerate(payload["probes"])]
            data = {"hypotheses": hypotheses}
        elif payload["kind"] == "rem_judge":
            data = {"assessments": [{
                "hypothesis_id": item["hypothesis_id"], "score": 3,
                "reason": "specific endpoint relation with a testable shared constraint",
            } for item in payload["hypotheses"]]}
        else:
            raise ValueError(f"unknown fake REM phase: {payload['kind']}")
        return GenerationResult(data, {"input_tokens": 10, "output_tokens": 10, "total_tokens": 20})
