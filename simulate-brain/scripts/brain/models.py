from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Route(str, Enum):
    DIRECT = "direct"
    DELIBERATE = "deliberate"
    RETRIEVE = "retrieve"


class RunStatus(str, Enum):
    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class RouteDecision:
    route: Route
    reasons: list[str]
    review: bool


@dataclass
class RunRecord:
    run_id: str
    session_id: str
    query: str
    status: RunStatus = RunStatus.CREATED
    route: Route | None = None
    reasons: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    draft: dict[str, Any] | None = None
    review: dict[str, Any] | None = None
    final: str | None = None
    error: str | None = None
    model_calls: int = 0
    provider: str | None = None
    duration_ms: int | None = None
    usage: dict[str, int] = field(default_factory=lambda: {
        "input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
    })

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["status"] = self.status.value
        value["route"] = self.route.value if self.route else None
        return value
