from __future__ import annotations

from typing import Any


def gate_evidence(
    raw: list[dict[str, Any]], assessment: list[dict[str, Any]],
    stm: list[dict[str, Any]], limit: int = 4,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None]:
    """Apply deterministic capacity routing to isolated semantic classifications."""
    by_index = {int(item["evidence_index"]): item for item in assessment}
    if len(assessment) != len(raw) or set(by_index) != set(range(len(raw))):
        raise ValueError("evidence assessment must classify every raw evidence item exactly once")

    scored: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        score = by_index[index]
        enriched = {
            **dict(item),
            "evidence_relevance": int(score["evidence_relevance"]),
            "contradiction_score": int(score["contradiction_score"]),
            "contradicted_stm_index": score.get("contradicted_stm_index"),
        }
        scored.append(enriched)

    core = sorted(
        (item for item in scored if item["evidence_relevance"] == 3),
        key=lambda item: item["contradiction_score"], reverse=True,
    )
    selected = core[:limit]
    peripheral = [{
        "headline": str(item.get("title", ""))[:20],
        "level": item["evidence_relevance"],
    } for item in scored if item not in selected and item["evidence_relevance"] != -3]

    collision = None
    contradictory = next(
        (item for item in selected if item["contradiction_score"] == 3), None,
    )
    if contradictory is not None:
        stm_index = contradictory.get("contradicted_stm_index")
        if not isinstance(stm_index, int) or not 0 <= stm_index < len(stm):
            raise ValueError("directly contradictory evidence must identify a valid STM item")
        collision = {
            "winner": dict(contradictory),
            "challenger": str(stm[stm_index].get("W_t_summary", "")),
            "contradicted_tick": stm[stm_index].get("tick"),
            "tension_score": 3,
            "conflict_type": "evidence_vs_belief",
        }
    return selected, peripheral, collision
