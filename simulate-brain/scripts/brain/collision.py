from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CollisionResult:
    candidates: list[dict[str, Any]]
    challenges: list[dict[str, Any]]
    log: dict[str, Any]
    intensity: int
    productive_collision: int


def _terms(text: str) -> list[str]:
    return [token.casefold() for token in re.findall(r"[\w\u4e00-\u9fff]{2,}", text)[:3]]


def merge_collision(
    candidates: list[dict[str, Any]],
    challenges: list[dict[str, Any]],
    generator_pass: dict[str, Any],
    challenger_pass: dict[str, Any],
) -> CollisionResult:
    concessions = deepcopy(generator_pass.get("concessions", []))
    generator_spawns = deepcopy(generator_pass.get("spawns", []))
    challenger_spawns = deepcopy(challenger_pass.get("spawns", []))
    supplemental = deepcopy(challenger_pass.get("supplemental_attacks", []))

    withdrawn: set[str] = set()
    for concession in concessions:
        candidate = concession.get("withdrawn_candidate")
        if candidate:
            withdrawn.add(str(candidate))

    effective = [
        item for item in deepcopy(candidates)
        if str(item.get("title", "")) not in withdrawn and str(item.get("summary", "")) not in withdrawn
    ]
    surviving_text = " ".join(
        [str(item.get("title", "")) + " " + str(item.get("summary", "")) for item in effective]
        + [str(item.get("text", "")) for item in generator_spawns]
    ).casefold()
    verifications = []
    productive_concessions = 0
    for index, concession in enumerate(concessions):
        candidate = concession.get("withdrawn_candidate")
        correction = str(concession.get("specific_correction") or "").strip()
        if not candidate:
            verification = "not_withdrawn"
        elif not correction:
            verification = "empty_concession"
        else:
            productive_concessions += 1
            verification = "grounded" if any(term in surviving_text for term in _terms(correction)) else "ungrounded_concession"
        concession["verification"] = verification
        verifications.append({"concession_index": index, "verification": verification})

    effective.extend({
        "title": spawn["text"], "summary": spawn["text"], "dimension": "emergent",
        "provenance": ["collision_spawn", spawn["triggered_by"]],
    } for spawn in generator_spawns)

    strengthened = deepcopy(challenges)
    strengthened.extend({
        "headline": item["text"], "target": item["target_candidate"],
        "severity": item["severity"], "attack": item["text"], "provenance": ["collision_supplement"],
    } for item in supplemental)
    strengthened.extend({
        "headline": spawn["text"], "target": spawn["triggered_by"], "severity": "high",
        "attack": spawn["text"], "provenance": ["collision_spawn"],
    } for spawn in challenger_spawns)

    all_spawns = generator_spawns + challenger_spawns
    rebuttals = deepcopy(generator_pass.get("rebuttals", []))
    intensity = len(concessions) + len(rebuttals) + len(supplemental) + len(all_spawns)
    productive = productive_concessions + len(all_spawns)
    log = {
        "concessions": concessions, "rebuttals": rebuttals,
        "supplemental_attacks": supplemental, "all_spawns": all_spawns,
        "coverage_map": deepcopy(challenger_pass.get("coverage_map", [])),
        "concession_verifications": verifications,
    }
    return CollisionResult(effective, strengthened, log, intensity, productive)
