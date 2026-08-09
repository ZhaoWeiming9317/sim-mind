from __future__ import annotations

from typing import Any


def compute_dimension_coverage(
    dimension_map: dict[str, Any], candidates: list[dict[str, Any]],
    challenges: list[dict[str, Any]],
) -> dict[str, Any]:
    """Map exact declared dimension names and challenge targets without semantic guessing."""
    dimensions = [str(item.get("name", "")) for item in dimension_map.get("dimensions", [])]
    agents: dict[str, set[str]] = {name: set() for name in dimensions if name}
    candidate_dimensions: dict[str, str] = {}
    unresolved = []
    for item in candidates:
        dimension = str(item.get("dimension", ""))
        title = str(item.get("title", ""))
        if dimension not in agents:
            unresolved.append({"source": "Generator", "item": title, "reason": "unknown_dimension"})
            continue
        agents[dimension].add("Generator")
        candidate_dimensions[title] = dimension
    for item in challenges:
        target = str(item.get("target", ""))
        dimension = candidate_dimensions.get(target)
        if dimension:
            agents[dimension].add("Challenger")
        else:
            unresolved.append({"source": "Challenger", "item": target, "reason": "unknown_target"})
    covered = [
        {"dimension": name, "agents": sorted(values)}
        for name, values in agents.items() if values
    ]
    uncovered = [name for name, values in agents.items() if not values]
    return {
        "covered": covered, "uncovered": uncovered,
        "coverage_ratio": f"{len(covered)}/{len(agents)}",
        "unresolved": unresolved,
    }
