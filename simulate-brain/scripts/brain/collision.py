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


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def _topology_refs(item: dict[str, Any] | None) -> list[str]:
    return [str(ref) for ref in (item or {}).get("topology_refs", []) if str(ref).startswith("memory:")]


def merge_collision(
    candidates: list[dict[str, Any]],
    challenges: list[dict[str, Any]],
    generator_pass: dict[str, Any],
    challenger_pass: dict[str, Any],
    collision_anchors: list[dict[str, Any]] | None = None,
) -> CollisionResult:
    concessions = deepcopy(generator_pass.get("concessions", []))
    generator_spawns = deepcopy(generator_pass.get("spawns", []))
    challenger_spawns = deepcopy(challenger_pass.get("spawns", []))
    supplemental = deepcopy(challenger_pass.get("supplemental_attacks", []))
    candidates_by_title = {str(item.get("title", "")): item for item in candidates}
    challenges_by_attack = {str(item.get("attack", "")): item for item in challenges}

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

    topological_effects: list[dict[str, Any]] = []
    for spawn in generator_spawns:
        attack = challenges_by_attack.get(str(spawn.get("triggered_by", "")))
        candidate = candidates_by_title.get(str((attack or {}).get("target", "")))
        refs = _unique([
            *[str(ref) for ref in spawn.get("parent_refs", [])],
            str((attack or {}).get("target", "")),
            *_topology_refs(attack), *_topology_refs(candidate),
        ])
        memory_refs = [ref for ref in refs if ref.startswith("memory:")]
        effective.append({
            "title": spawn["text"], "summary": spawn["text"], "dimension": "emergent",
            "provenance": ["collision_spawn", spawn["triggered_by"]],
            "topology_refs": memory_refs,
            "provenance_path": refs,
        })
        if memory_refs:
            topological_effects.append({
                "effect": "spawn", "item": spawn["text"], "memory_refs": memory_refs,
                "provenance_path": refs,
            })

    strengthened = deepcopy(challenges)
    strengthened.extend({
        "headline": item["text"], "target": item["target_candidate"],
        "severity": item["severity"], "attack": item["text"], "provenance": ["collision_supplement"],
    } for item in supplemental)
    for spawn in challenger_spawns:
        candidate = candidates_by_title.get(str(spawn.get("triggered_by", "")))
        refs = _unique([
            *[str(ref) for ref in spawn.get("parent_refs", [])],
            str(spawn.get("triggered_by", "")), *_topology_refs(candidate),
        ])
        memory_refs = [ref for ref in refs if ref.startswith("memory:")]
        strengthened.append({
            "headline": spawn["text"], "target": spawn["triggered_by"], "severity": "high",
            "attack": spawn["text"], "provenance": ["collision_spawn"],
            "topology_refs": memory_refs, "provenance_path": refs,
        })
        if memory_refs:
            topological_effects.append({
                "effect": "attack_spawn", "item": spawn["text"], "memory_refs": memory_refs,
                "provenance_path": refs,
            })

    all_spawns = generator_spawns + challenger_spawns
    rebuttals = deepcopy(generator_pass.get("rebuttals", []))
    for effect_name, responses in (("concession", concessions), ("rebuttal", rebuttals)):
        for response in responses:
            attack = challenges_by_attack.get(str(response.get("target_attack", "")))
            memory_refs = _topology_refs(attack)
            if memory_refs:
                topological_effects.append({
                    "effect": effect_name,
                    "item": response.get("target_attack", ""),
                    "memory_refs": memory_refs,
                })
    structural_collisions = []
    for anchor in collision_anchors or []:
        tag = f"collision_anchor:{anchor.get('anchor_id', '')}"
        lane_challenges = [
            item for item in challenges if tag in item.get("provenance", [])
        ]
        lane_candidates = [
            item for item in candidates if tag in item.get("provenance", [])
        ]
        attacks = {str(item.get("attack", "")) for item in lane_challenges}
        concessions_for_lane = [
            item for item in concessions if str(item.get("target_attack", "")) in attacks
        ]
        rebuttals_for_lane = [
            item for item in rebuttals if str(item.get("target_attack", "")) in attacks
        ]
        spawns_for_lane = [
            item for item in generator_spawns if str(item.get("triggered_by", "")) in attacks
        ]
        if lane_challenges and (concessions_for_lane or rebuttals_for_lane or spawns_for_lane):
            structural_collisions.append({
                "anchor_id": anchor.get("anchor_id", ""),
                "source": anchor.get("source", ""),
                "candidate_count": len(lane_candidates),
                "challenge_count": len(lane_challenges),
                "responses": {
                    "concessions": len(concessions_for_lane),
                    "rebuttals": len(rebuttals_for_lane),
                    "spawns": len(spawns_for_lane),
                },
                "refs": list(anchor.get("refs", [])),
            })
    intensity = len(concessions) + len(rebuttals) + len(supplemental) + len(all_spawns)
    productive = productive_concessions + len(all_spawns)
    log = {
        "concessions": concessions, "rebuttals": rebuttals,
        "supplemental_attacks": supplemental, "all_spawns": all_spawns,
        "coverage_map": deepcopy(challenger_pass.get("coverage_map", [])),
        "concession_verifications": verifications,
        "topological_effects": topological_effects,
        "structural_collisions": structural_collisions,
    }
    return CollisionResult(effective, strengthened, log, intensity, productive)
