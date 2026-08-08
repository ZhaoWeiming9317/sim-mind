from __future__ import annotations

from typing import Any

from .community import project_graph
from .models import NremPatch


def plan_forgetting(
    existing_nodes: list[dict[str, Any]], existing_edges: list[dict[str, Any]],
    metadata: dict[str, dict[str, Any]], patch: NremPatch,
) -> list[str]:
    projected_nodes, projected_edges = project_graph(existing_nodes, existing_edges, patch)
    reinforced = {item.node_id for item in patch.nodes}
    max_edge: dict[str, float] = {item["node_id"]: 0.0 for item in projected_nodes}
    for edge in projected_edges:
        strength = float(edge["strength"])
        max_edge[edge["source"]] = max(max_edge.get(edge["source"], 0.0), strength)
        max_edge[edge["target"]] = max(max_edge.get(edge["target"], 0.0), strength)
    remove = []
    for node in projected_nodes:
        node_id = node["node_id"]
        if node_id in reinforced:
            continue
        meta = metadata.get(node_id, {})
        stale = int(meta.get("stale_cycles", 0)) + 1
        if (
            stale >= 3 and float(node.get("importance", 0.5)) < 0.35
            and int(meta.get("repetition", 1)) <= 1
            and int(meta.get("access_count", 0)) == 0
            and max_edge.get(node_id, 0.0) < 0.05
        ):
            remove.append(node_id)
    return sorted(remove)
