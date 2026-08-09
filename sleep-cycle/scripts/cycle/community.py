from __future__ import annotations

from collections import defaultdict
import math
from typing import Any

from .models import NremPatch


def project_graph(
    existing_nodes: list[dict[str, Any]], existing_edges: list[dict[str, Any]], patch: NremPatch,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    removed = set(patch.remove_nodes)
    nodes = {item["node_id"]: dict(item) for item in existing_nodes if item["node_id"] not in removed}
    for item in patch.nodes:
        if item.node_id not in removed:
            nodes[item.node_id] = {
                "node_id": item.node_id, "summary": item.summary,
                "community": None, "importance": item.importance,
            }
    edge_map: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in existing_edges:
        if item["source"] in removed or item["target"] in removed:
            continue
        strength = min(0.4, float(item["strength"]) * patch.scaled_factor)
        if strength >= patch.prune_below:
            edge_map[(item["source"], item["target"], item["edge_type"])] = {
                **item, "strength": strength,
            }
    for item in patch.edges:
        if item.source in removed or item.target in removed:
            continue
        key = (item.source, item.target, item.edge_type)
        prior = edge_map.get(key, {
            "source": item.source, "target": item.target, "edge_type": item.edge_type,
            "strength": 0.0, "rationale": item.rationale,
        })
        prior["strength"] = min(0.4, float(prior["strength"]) + item.delta)
        prior["rationale"] = item.rationale
        edge_map[key] = prior
    return list(nodes.values()), list(edge_map.values())


def detect_communities(
    nodes: list[dict[str, Any]], edges: list[dict[str, Any]], resolution: float = 1.0,
) -> dict[str, Any]:
    node_ids = sorted(item["node_id"] for item in nodes)
    if not node_ids:
        return _report({}, 0.0, 0, 0)
    adjacency: dict[str, dict[str, float]] = {node_id: {} for node_id in node_ids}
    for edge in edges:
        left, right = edge["source"], edge["target"]
        if left == right or left not in adjacency or right not in adjacency:
            continue
        weight = max(0.0, float(edge["strength"]))
        adjacency[left][right] = adjacency[left].get(right, 0.0) + weight
        adjacency[right][left] = adjacency[right].get(left, 0.0) + weight
    degree = {node: sum(neighbors.values()) for node, neighbors in adjacency.items()}
    m2 = sum(degree.values())
    community = {node: index for index, node in enumerate(node_ids)}
    totals = {community[node]: degree[node] for node in node_ids}

    if m2 > 0:
        for _ in range(20):
            moved = False
            for node in node_ids:
                current = community[node]
                k_i = degree[node]
                neighbor_weights: dict[int, float] = defaultdict(float)
                for neighbor, weight in adjacency[node].items():
                    neighbor_weights[community[neighbor]] += weight
                totals[current] -= k_i
                best = current
                best_gain = 0.0
                for candidate in sorted(neighbor_weights):
                    gain = neighbor_weights[candidate] - resolution * k_i * totals.get(candidate, 0.0) / m2
                    if gain > best_gain + 1e-12:
                        best, best_gain = candidate, gain
                community[node] = best
                totals[best] = totals.get(best, 0.0) + k_i
                if best != current:
                    moved = True
            if not moved:
                break

    groups: dict[int, list[str]] = defaultdict(list)
    for node, label in community.items():
        groups[label].append(node)
    ordered = sorted(groups.values(), key=lambda members: min(members))
    assignments = {node: index for index, members in enumerate(ordered) for node in sorted(members)}
    modularity = _modularity(assignments, adjacency, degree, m2)
    cross_edges = sum(
        1 for edge in edges
        if edge["source"] in assignments and edge["target"] in assignments
        and assignments[edge["source"]] != assignments[edge["target"]]
    )
    return _report(assignments, modularity, len(edges), cross_edges)


def _modularity(
    assignments: dict[str, int], adjacency: dict[str, dict[str, float]],
    degree: dict[str, float], m2: float,
) -> float:
    if m2 <= 0:
        return 0.0
    internal: dict[int, float] = defaultdict(float)
    totals: dict[int, float] = defaultdict(float)
    for node, label in assignments.items():
        totals[label] += degree[node]
        internal[label] += sum(
            weight for neighbor, weight in adjacency[node].items()
            if assignments.get(neighbor) == label
        ) / 2
    m = m2 / 2
    return round(sum(
        internal[label] / m - (totals[label] / m2) ** 2 for label in totals
    ), 6)


def _report(
    assignments: dict[str, int], modularity: float, edge_count: int, cross_edges: int,
) -> dict[str, Any]:
    counts: dict[int, int] = defaultdict(int)
    for label in assignments.values():
        counts[label] += 1
    communities = len(counts)
    nodes = len(assignments)
    largest_share = max(counts.values(), default=0) / nodes if nodes else 0.0
    sizes = sorted(counts.values(), reverse=True)
    if communities <= 1:
        fragmentation_score = 0.0
    else:
        average = sum(sizes) / communities
        variance = sum((size - average) ** 2 for size in sizes) / communities
        imbalance = min(math.sqrt(variance) / average if average else 0.0, 2.0) / 2.0
        range_score = 1 - sizes[-1] / sizes[0] if sizes and sizes[0] else 0.0
        fragmentation_score = min(1.0, 0.5 * communities / max(nodes, 1) + 0.3 * imbalance + 0.2 * range_score)
    if nodes >= 4 and edge_count == 0:
        status = "severely_fragmented"
    elif nodes < 4:
        status = "insufficient_data"
    elif communities >= 3 and modularity >= 0.35 and largest_share < 0.8:
        status = "severely_fragmented"
    elif communities >= 2 and modularity >= 0.2:
        status = "fragmented"
    else:
        status = "integrated"
    return {
        "status": status, "num_nodes": nodes, "num_edges": edge_count,
        "num_communities": communities, "modularity": modularity,
        "largest_community_share": round(largest_share, 6),
        "community_sizes": sizes, "fragmentation_score": round(fragmentation_score, 6),
        "cross_community_edges": cross_edges,
        "community_assignments": assignments,
    }
