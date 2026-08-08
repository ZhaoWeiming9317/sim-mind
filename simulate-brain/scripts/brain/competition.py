from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CompetitionResult:
    selected: list[dict[str, Any]]
    peripheral: list[dict[str, Any]]
    discarded: list[dict[str, Any]]
    collision_pair: dict[str, Any] | None
    log: dict[str, Any]


def apply_spotlight_competition(assessment: dict[str, Any], mode: str) -> CompetitionResult:
    scores = list(assessment.get("scores", []))[:5]
    relations = list(assessment.get("relations", []))
    c_max = 4 if mode == "divergent" else 3

    primary = [item for item in scores if item.get("primary") == 3]
    primary.sort(key=lambda item: item.get("secondary", -3), reverse=True)
    selected = primary[:c_max]
    selected_text = {item["item"] for item in selected}

    peripheral = []
    discarded = []
    for index, item in enumerate(scores):
        text = str(item.get("item", ""))
        if text in selected_text:
            continue
        if item.get("primary") == -3:
            discarded.append({
                "item": text, "primary": -3, "secondary": item.get("secondary", -3),
                "elimination_energy": abs(int(item.get("secondary", -3))) / 3,
                "input_index": index,
            })
        else:
            peripheral.append({
                "headline": text[:20], "level": item.get("primary", 1),
                "secondary": item.get("secondary", -3), "input_index": index,
            })

    pair = None
    candidates = []
    for relation in relations:
        if (
            relation.get("left") in selected_text
            and relation.get("right") in selected_text
            and int(relation.get("sim", -3)) >= 1
            and relation.get("conclusion_conflict") is True
        ):
            candidates.append(relation)
    if candidates:
        winner = max(candidates, key=lambda item: int(item.get("sim", -3)))
        pair = {
            "winner": winner["left"], "challenger": winner["right"],
            "tension_score": int(winner["sim"]), "conflict_type": "spotlight_internal",
        }

    log = {
        "selected": selected, "peripheral": peripheral, "discarded": discarded,
        "collision_pair": pair, "input_count": len(scores), "capacity": c_max,
    }
    return CompetitionResult(selected, peripheral, discarded, pair, log)
