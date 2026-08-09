from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class NodePatch:
    node_id: str
    summary: str
    importance: float
    source_session: str
    source_tick: int


@dataclass(frozen=True)
class EdgeIncrement:
    source: str
    target: str
    edge_type: str
    delta: float
    rationale: str


@dataclass
class NremPatch:
    input_ids: list[int] = field(default_factory=list)
    nodes: list[NodePatch] = field(default_factory=list)
    edges: list[EdgeIncrement] = field(default_factory=list)
    scaled_factor: float = 0.8
    prune_below: float = 0.02
    phase2_activated: bool = False
    remove_nodes: list[str] = field(default_factory=list)
    community_assignments: dict[str, int] = field(default_factory=dict)
    fragmentation_report: dict[str, Any] = field(default_factory=dict)
    causal_density: dict[str, Any] = field(default_factory=dict)
    forgetting_policy: dict[str, Any] = field(default_factory=dict)
    isolated_nodes_log: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SleepResult:
    status: str
    run_id: str
    input_count: int
    candidate_count: int
    nodes_added_or_reinforced: int
    edges_reinforced: int
    edges_pruned: int
    dry_run: bool
    patch: dict[str, Any]
    model_calls: int = 0
    rem_hypotheses: int = 0
    rem_edges: int = 0
    rem_reentry_rounds: int = 0
    nodes_forgotten: int = 0
    fragmentation_status: str = "insufficient_data"
    community_count: int = 0
    usage: dict[str, int] = field(default_factory=lambda: {
        "input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
    })
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
