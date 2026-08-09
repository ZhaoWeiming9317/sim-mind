from __future__ import annotations

from typing import Any

from .community import project_graph
from .models import NremPatch


def plan_forgetting(
    existing_nodes: list[dict[str, Any]], existing_edges: list[dict[str, Any]],
    metadata: dict[str, dict[str, Any]], patch: NremPatch,
    fragmentation_report: dict[str, Any] | None = None,
) -> list[str]:
    projected_nodes, projected_edges = project_graph(existing_nodes, existing_edges, patch)
    reinforced = {item.node_id for item in patch.nodes}
    max_edge: dict[str, float] = {item["node_id"]: 0.0 for item in projected_nodes}
    for edge in projected_edges:
        strength = float(edge["strength"])
        max_edge[edge["source"]] = max(max_edge.get(edge["source"], 0.0), strength)
        max_edge[edge["target"]] = max(max_edge.get(edge["target"], 0.0), strength)
    remove = []
    report = fragmentation_report or {}
    fragmentation = float(report.get("fragmentation_score", 0.0))
    if report.get("status") == "severely_fragmented":
        fragmentation = max(fragmentation, 0.6)
    if fragmentation >= 0.6:
        stale_min, importance_max, edge_max = 5, 0.2, 0.02
    elif fragmentation >= 0.3:
        stale_min, importance_max, edge_max = 4, 0.28, 0.04
    else:
        stale_min, importance_max, edge_max = 3, 0.35, 0.05
    patch.forgetting_policy = {
        "fragmentation_status": report.get("status", "unknown"),
        "fragmentation_score": round(fragmentation, 6),
        "stale_min": stale_min, "importance_max": importance_max, "edge_max": edge_max,
    }
    for node in projected_nodes:
        node_id = node["node_id"]
        if node_id in reinforced:
            continue
        meta = metadata.get(node_id, {})
        stale = int(meta.get("stale_cycles", 0)) + 1
        if (
            stale >= stale_min and float(node.get("importance", 0.5)) < importance_max
            and int(meta.get("repetition", 1)) <= 1
            and int(meta.get("access_count", 0)) == 0
            and max_edge.get(node_id, 0.0) < edge_max
        ):
            remove.append(node_id)
    return sorted(remove)
