from __future__ import annotations

from collections import defaultdict
from typing import Any


CAUSAL_PATTERNS = {
    "collider_detection_natural_nodes", "confounding", "causal_intervention", "deconfounding_required",
}


def has_causal_signal(patterns: dict[str, Any] | None) -> bool:
    return any(
        item.get("causal_kind") in CAUSAL_PATTERNS or item.get("pattern") in CAUSAL_PATTERNS
        for item in (patterns or {}).get("signals", [])
    )


def validate_graph(graph: dict[str, Any]) -> dict[str, Any]:
    nodes = set(graph.get("nodes", []))
    parents: dict[str, set[str]] = defaultdict(set)
    children: dict[str, set[str]] = defaultdict(set)
    invalid_edges = []
    for edge in graph.get("edges", []):
        source, target = edge.get("source"), edge.get("target")
        if source not in nodes or target not in nodes or source == target:
            invalid_edges.append(edge)
            continue
        parents[target].add(source)
        children[source].add(target)
    colliders = [{"node": node, "parents": sorted(values), "in_degree": len(values)}
                 for node, values in parents.items() if len(values) >= 2]
    treatments = set(graph.get("treatments", []))
    outcomes = set(graph.get("outcomes", []))
    confounders = sorted(
        node for node in nodes
        if any(child in treatments for child in children[node])
        and any(child in outcomes for child in children[node])
    )
    return {
        "valid": not invalid_edges, "invalid_edges": invalid_edges,
        "collider_detection": colliders,
        "backdoor_identification": {"candidate_confounders": confounders},
        "confounder_warnings": [f"control {node}" for node in confounders],
    }


def apply_fusion(dimension_map: dict[str, Any], coverage: dict[str, Any], assessment: dict[str, Any]) -> None:
    new_dimensions = assessment.get("new_dimensions", []) if assessment.get("fusion_detected") else []
    existing = {item.get("name") for item in dimension_map.get("dimensions", [])}
    appended = []
    for item in new_dimensions:
        if item.get("name") in existing:
            continue
        dimension_map.setdefault("dimensions", []).append({
            "name": item.get("name", ""), "description": item.get("description", ""), "gravity": "emergent",
        })
        appended.append(item)
    coverage["fusion_detected"] = bool(appended)
    coverage["new_dimensions"] = appended
