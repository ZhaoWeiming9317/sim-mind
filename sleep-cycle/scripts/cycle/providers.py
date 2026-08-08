from __future__ import annotations

import json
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


class OpenAIProvider:
    def __init__(self, model: str = "gpt-5-mini") -> None:
        self.model = model
        self.client = None

    def generate(
        self, system: str, payload: dict[str, Any], schema: dict[str, Any],
    ) -> GenerationResult:
        if self.client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise RuntimeError("install requirements.txt to use the OpenAI REM provider") from exc
            self.client = OpenAI()
        response = self.client.responses.create(
            model=self.model, instructions=system,
            input=json.dumps(payload, ensure_ascii=False),
            text={"format": {
                "type": "json_schema", "name": payload["kind"], "strict": True, "schema": schema,
            }},
        )
        data = json.loads(response.output_text)
        usage = response.usage
        return GenerationResult(data, {
            "input_tokens": int(getattr(usage, "input_tokens", 0) or 0),
            "output_tokens": int(getattr(usage, "output_tokens", 0) or 0),
            "total_tokens": int(getattr(usage, "total_tokens", 0) or 0),
        })
