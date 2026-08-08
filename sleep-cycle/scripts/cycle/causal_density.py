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
    mean_cte = sum(item["cte"] for item in edges) / len(edges) if edges else 0.0
    return {
        "transition_count": transition_count, "edges": edges,
        "nrem_weight_boost": round(min(0.1, mean_cte * 0.1), 6),
    }
