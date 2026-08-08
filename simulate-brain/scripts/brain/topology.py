from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Any, Iterable


CAUSAL_EDGE_TYPES = {
    "collision", "lateral", "reentry", "reactivation", "carry_forward",
    "grounding_feedback", "mode_regulation", "belief_revision",
    "heartbeat",
}
INFORMATION_EDGE_TYPES = {"feedforward", "skip", "structural_bypass", "retrieval_cue"}
INSPIRATION_EDGE_TYPES = {
    "related_to", "REM_dream", "collision_dream", "contradicts", "diversity_probe",
}


@dataclass(frozen=True)
class CognitiveEdge:
    source: str
    target: str
    edge_type: str
    tick: int
    payload: dict[str, Any] = field(default_factory=dict)

    @property
    def causal(self) -> bool:
        return self.edge_type in CAUSAL_EDGE_TYPES


class CognitiveTopology:
    def __init__(self) -> None:
        self.edges: list[CognitiveEdge] = []

    def add(self, edge: CognitiveEdge) -> None:
        if edge.edge_type not in CAUSAL_EDGE_TYPES | INFORMATION_EDGE_TYPES:
            raise ValueError(f"unknown cognitive edge type: {edge.edge_type}")
        self.edges.append(edge)

    def causal_edges(self) -> list[CognitiveEdge]:
        return [edge for edge in self.edges if edge.causal]

    def export(self) -> list[dict[str, Any]]:
        return [{**asdict(edge), "causal": edge.causal} for edge in self.edges]


@dataclass(frozen=True)
class MemoryNode:
    node_id: str
    summary: str
    community: int | None = None
    importance: float = 0.5


@dataclass(frozen=True)
class MemoryEdge:
    source: str
    target: str
    edge_type: str
    strength: float
    rationale: str = ""


@dataclass(frozen=True)
class ConstellationProbe:
    node: MemoryNode
    via: MemoryEdge
    seed_id: str
    cross_community: bool


class MemoryConstellation:
    """Concept graph for controlled serendipity; unrelated to run-event tracing."""

    def __init__(self, nodes: Iterable[MemoryNode] = (), edges: Iterable[MemoryEdge] = ()) -> None:
        self.nodes = {node.node_id: node for node in nodes}
        self.edges = list(edges)

    def __bool__(self) -> bool:
        return bool(self.nodes)

    def select_seed_ids(self, query: str, limit: int = 3) -> list[str]:
        """Mechanical lexical seeding; semantic expansion remains encoded in graph edges."""
        query_units = _lexical_units(query)
        if not query_units:
            return []
        scored = []
        for node in self.nodes.values():
            units = _lexical_units(node.summary)
            overlap = len(query_units & units)
            if overlap:
                scored.append((overlap / max(1, len(query_units)), node.importance, node.node_id))
        scored.sort(reverse=True)
        return [node_id for _, _, node_id in scored[:limit]]

    def expand(self, seed_ids: Iterable[str], divergent: bool, limit: int = 5) -> list[ConstellationProbe]:
        seeds = [seed for seed in seed_ids if seed in self.nodes]
        probes: list[ConstellationProbe] = []
        seen = set(seeds)
        for edge in sorted(self.edges, key=lambda item: item.strength, reverse=True):
            if edge.edge_type not in INSPIRATION_EDGE_TYPES:
                continue
            if edge.source in seeds:
                seed_id, target_id = edge.source, edge.target
            elif edge.target in seeds:
                seed_id, target_id = edge.target, edge.source
            else:
                continue
            if target_id in seen or target_id not in self.nodes:
                continue
            seed = self.nodes[seed_id]
            target = self.nodes[target_id]
            cross = seed.community is not None and target.community is not None and seed.community != target.community
            if not divergent and edge.edge_type in {"REM_dream", "collision_dream", "diversity_probe"}:
                continue
            probes.append(ConstellationProbe(target, edge, seed_id, cross))
            seen.add(target_id)
        probes.sort(key=lambda probe: (probe.cross_community, probe.via.strength), reverse=True)
        return probes[:limit]

    def seed_items(self, seed_ids: Iterable[str]) -> list[dict[str, Any]]:
        return [{
            "memory_id": self.nodes[node_id].node_id,
            "summary": self.nodes[node_id].summary,
            "importance": self.nodes[node_id].importance,
            "community": self.nodes[node_id].community,
        } for node_id in seed_ids if node_id in self.nodes]

    def diversity_probes(
        self, seed_ids: Iterable[str], excluded_ids: Iterable[str] = (), limit: int = 1,
    ) -> list[dict[str, Any]]:
        seeds = [self.nodes[node_id] for node_id in seed_ids if node_id in self.nodes]
        seed_communities = {node.community for node in seeds if node.community is not None}
        if not seeds or not seed_communities:
            return []
        excluded = set(excluded_ids) | {node.node_id for node in seeds}
        candidates = [
            node for node in self.nodes.values()
            if node.node_id not in excluded and node.community is not None
            and node.community not in seed_communities
        ]
        candidates.sort(key=lambda node: (node.importance, node.node_id), reverse=True)
        return [{
            "memory_id": node.node_id, "summary": node.summary,
            "edge_type": "diversity_probe", "strength": node.importance,
            "rationale": "severe fragmentation cross-community self-repair",
            "seed_id": seeds[0].node_id, "cross_community": True,
        } for node in candidates[:limit]]

    @staticmethod
    def as_workspace_items(probes: Iterable[ConstellationProbe]) -> list[dict[str, Any]]:
        return [{
            "memory_id": probe.node.node_id,
            "summary": probe.node.summary,
            "edge_type": probe.via.edge_type,
            "strength": probe.via.strength,
            "rationale": probe.via.rationale,
            "seed_id": probe.seed_id,
            "cross_community": probe.cross_community,
        } for probe in probes]


def _lexical_units(text: str) -> set[str]:
    normalized = text.casefold()
    words = set(re.findall(r"[a-z0-9_]+", normalized))
    cjk = "".join(re.findall(r"[\u3400-\u9fff]", normalized))
    grams = {cjk[index:index + 2] for index in range(max(0, len(cjk) - 1))}
    if len(cjk) == 1:
        grams.add(cjk)
    return words | grams
