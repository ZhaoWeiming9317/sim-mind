from __future__ import annotations

from collections import defaultdict
from typing import Any


AGENTS = ("attention_gate", "dmn", "retriever", "generator", "challenger",
          "pattern_detector", "critic", "causal_validator", "arbitrator")


def analyze_activation_history(inputs: list[dict[str, Any]]) -> dict[str, Any]:
    """Estimate bounded cross-tick conditional activation; never infer semantic causality."""
    histories: dict[str, dict[int, list[int]]] = defaultdict(dict)
    for row in inputs:
        payload = row.get("payload", {})
        session = str(payload.get("session_id", ""))
        for item in payload.get("activation_history", []):
            vector = item.get("vector")
            if isinstance(vector, list) and len(vector) == len(AGENTS):
                histories[session][int(item.get("tick", 0))] = [1 if value else 0 for value in vector]

    source_counts = [0] * len(AGENTS)
    transitions: dict[tuple[int, int], int] = defaultdict(int)
    transition_count = 0
    for history in histories.values():
        ordered = sorted(history.items())
        for (_, left), (_, right) in zip(ordered, ordered[1:]):
            transition_count += 1
            for source, active in enumerate(left):
                if not active:
                    continue
                source_counts[source] += 1
                for target, next_active in enumerate(right):
                    if source != target and next_active:
                        transitions[source, target] += 1

    edges = [
        {"from": AGENTS[source], "to": AGENTS[target], "cte": round(count / source_counts[source], 6)}
        for (source, target), count in transitions.items() if source_counts[source]
    ]
    edges.sort(key=lambda item: (-item["cte"], item["from"], item["to"]))
    return {
        "transition_count": transition_count, "edges": edges,
        "activation_by_session": {
            session: {str(tick): vector for tick, vector in sorted(history.items())}
            for session, history in histories.items()
        },
        "strategy": "local_endpoint_activation",
        "applied_edges": [],
    }


def local_edge_boost(
    report: dict[str, Any], session_id: str, left_tick: int, right_tick: int,
) -> tuple[float, dict[str, Any] | None]:
    history = report.get("activation_by_session", {}).get(session_id, {})
    left = history.get(str(left_tick))
    right = history.get(str(right_tick))
    if not left or not right:
        return 0.0, None
    lookup = {(item["from"], item["to"]): float(item["cte"]) for item in report.get("edges", [])}
    matches = [
        (lookup.get((AGENTS[source], AGENTS[target]), 0.0), AGENTS[source], AGENTS[target])
        for source, source_active in enumerate(left) if source_active
        for target, target_active in enumerate(right) if target_active and source != target
    ]
    cte, source_agent, target_agent = max(matches, default=(0.0, "", ""))
    if cte <= 0:
        return 0.0, None
    boost = round(min(0.1, cte * 0.1), 6)
    return boost, {
        "session_id": session_id, "from_tick": left_tick, "to_tick": right_tick,
        "from_agent": source_agent, "to_agent": target_agent,
        "cte": round(cte, 6), "boost": boost,
    }
