from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Any, Iterable


CAUSAL_EDGE_TYPES = {
    "collision", "lateral", "reentry", "grounding_feedback", "mode_regulation",
    "heartbeat",
}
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


class CognitiveEffectLog:
    def __init__(self) -> None:
        self.edges: list[CognitiveEdge] = []

    def add(self, edge: CognitiveEdge) -> None:
        if edge.edge_type not in CAUSAL_EDGE_TYPES:
            raise ValueError(f"unknown cognitive edge type: {edge.edge_type}")
        self.edges.append(edge)

    def export(self) -> list[dict[str, Any]]:
        return [asdict(edge) for edge in self.edges]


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


def collision_material(topological_items: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Select bounded constellation viewpoints that require an explicit cognitive response."""
    items = list(topological_items)
    contradictions = [item for item in items if item.get("edge_type") == "contradicts"][:1]
    resurrections = [item for item in items if item.get("edge_type") == "collision_dream"][:1]
    return {
        "contradictions": [{**item, "ref": f"memory:{item.get('memory_id', '')}"} for item in contradictions],
        "resurrections": [{**item, "ref": f"memory:{item.get('memory_id', '')}"} for item in resurrections],
    }


def validate_topological_participation(
    topological_items: Iterable[dict[str, Any]],
    material: dict[str, list[dict[str, Any]]],
    candidates: list[dict[str, Any]],
    challenges: list[dict[str, Any]],
    rejections: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validate references and mandatory responses without making semantic judgments."""
    allowed = {
        f"memory:{item.get('memory_id', '')}"
        for item in topological_items if item.get("memory_id")
    }
    for item in [*candidates, *challenges]:
        refs = list(dict.fromkeys(str(ref) for ref in item.get("topology_refs", []) if ref))
        unknown = set(refs) - allowed
        if unknown:
            raise ValueError(f"unknown topology refs: {sorted(unknown)}")
        item["topology_refs"] = refs

    used_by_candidates = {
        ref for item in candidates for ref in item.get("topology_refs", [])
    }
    rejected = {str(item.get("ref", "")) for item in rejections}
    required_resurrections = {str(item.get("ref", "")) for item in material.get("resurrections", [])}
    missing_resurrections = required_resurrections - used_by_candidates - rejected
    if missing_resurrections:
        raise ValueError(
            f"collision_dream requires candidate adoption or explicit rejection: {sorted(missing_resurrections)}"
        )

    required_contradictions = {str(item.get("ref", "")) for item in material.get("contradictions", [])}
    answered_contradictions = {
        ref for item in challenges if item.get("severity") == "high"
        for ref in item.get("topology_refs", [])
    }
    missing_contradictions = required_contradictions - answered_contradictions
    if missing_contradictions:
        raise ValueError(
            f"contradicts material requires a high-severity challenge: {sorted(missing_contradictions)}"
        )
    return candidates, challenges


def _lexical_units(text: str) -> set[str]:
    normalized = text.casefold()
    words = set(re.findall(r"[a-z0-9_]+", normalized))
    cjk = "".join(re.findall(r"[\u3400-\u9fff]", normalized))
    grams = {cjk[index:index + 2] for index in range(max(0, len(cjk) - 1))}
    if len(cjk) == 1:
        grams.add(cjk)
    return words | grams
