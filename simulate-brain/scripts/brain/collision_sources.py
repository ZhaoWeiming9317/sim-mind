from __future__ import annotations

from typing import Any, Iterable


def anchor_tag(anchor_id: str) -> str:
    return f"collision_anchor:{anchor_id}"


def build_collision_anchors(
    frame: dict[str, Any], spotlight_pair: dict[str, Any] | None,
    evidence_pair: dict[str, Any] | None, topology_material: dict[str, list[dict[str, Any]]],
    competition_log: list[dict[str, Any]], grounding_unverified: list[dict[str, Any]],
    reentrant_coalitions: list[dict[str, Any]], heartbeat: bool = False,
) -> list[dict[str, Any]]:
    """Project independent tension sources into explicit, auditable collision lanes."""
    anchors: list[dict[str, Any]] = []

    def add(
        anchor_id: str, source: str, left: str, right: str, required_role: str,
        refs: Iterable[str] = (),
    ) -> None:
        if not left and not right:
            return
        anchors.append({
            "anchor_id": anchor_id, "source": source, "left": str(left), "right": str(right),
            "required_role": required_role,
            "refs": list(dict.fromkeys(str(ref) for ref in refs if ref)),
        })

    if frame.get("proxy_risk") in {"medium", "high"} and frame.get("proxy_metric"):
        add(
            "frame:objective-vs-proxy", "frame_conflict",
            frame.get("decision_objective", ""), frame.get("proxy_metric", ""), "challenger",
        )
    if spotlight_pair:
        add(
            "spotlight:internal", "spotlight_internal", spotlight_pair.get("winner", ""),
            spotlight_pair.get("challenger", ""), "challenger",
        )
    if evidence_pair:
        winner = evidence_pair.get("winner", {})
        add(
            f"evidence:belief:{evidence_pair.get('contradicted_tick', 'unknown')}",
            "evidence_vs_belief", winner.get("finding", winner.get("title", "")),
            evidence_pair.get("challenger", ""), "challenger",
            [winner.get("source", "")],
        )
    for item in topology_material.get("contradictions", []):
        add(
            f"topology:contradicts:{item.get('memory_id', '')}", "topology_contradiction",
            item.get("summary", ""), item.get("rationale", ""), "challenger", [item.get("ref", "")],
        )
    for item in topology_material.get("resurrections", []):
        add(
            f"topology:resurrection:{item.get('memory_id', '')}", "collision_dream",
            item.get("summary", ""), item.get("rationale", ""), "generator", [item.get("ref", "")],
        )
    if competition_log:
        tension = competition_log[-1].get("unresolved_tension")
        if tension:
            add(
                f"cross_tick:unresolved:{tension.get('source_tick', 'previous')}",
                "unresolved_tension", tension.get("attack_target", ""),
                tension.get("reason", tension.get("attack_headline", "")), "challenger",
            )
    for index, item in enumerate(grounding_unverified):
        add(
            f"grounding:{item.get('source_tick', 'previous')}:{index}",
            "grounding_failure", item.get("text", item.get("assertion", "")),
            item.get("reason", item.get("type", "unverified")), "challenger",
            item.get("support_refs", []),
        )
    for index, item in enumerate(reentrant_coalitions):
        add(
            f"reentry:{item.get('tick', 'previous')}:{item.get('type', index)}", "reentrant",
            item.get("text", ""), "current dominant frame", "challenger",
        )
    if heartbeat:
        add(
            "heartbeat:stagnation", "heartbeat", "three collisionless spotlight ticks",
            "hidden premise or boundary condition", "challenger",
        )
    return anchors


def build_post_broadcast_anchors(
    dimension_coverage: dict[str, Any] | None, patterns: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    anchors: list[dict[str, Any]] = []
    for dimension in (dimension_coverage or {}).get("uncovered", []):
        anchors.append({
            "anchor_id": f"dimension:uncovered:{dimension}", "source": "uncovered_dimension",
            "left": str(dimension), "right": "current candidate set omits this dimension",
            "required_role": "challenger", "refs": [],
        })
    for index, item in enumerate((patterns or {}).get("signals", [])):
        if item.get("confidence") != "high":
            continue
        anchors.append({
            "anchor_id": f"pattern:high:{index}", "source": "pattern_conflict",
            "left": str(item.get("pattern", "")),
            "right": str(item.get("affected_component", "")),
            "required_role": "challenger", "refs": [],
        })
    return anchors


def validate_anchor_participation(
    anchors: list[dict[str, Any]], candidates: list[dict[str, Any]],
    challenges: list[dict[str, Any]], topology_rejections: list[dict[str, Any]],
) -> None:
    candidate_tags = {
        value for item in candidates for value in item.get("provenance", [])
        if str(value).startswith("collision_anchor:")
    }
    challenge_tag_counts: dict[str, int] = {}
    for item in challenges:
        for value in item.get("provenance", []):
            if str(value).startswith("collision_anchor:"):
                challenge_tag_counts[str(value)] = challenge_tag_counts.get(str(value), 0) + 1
    challenge_tags = set(challenge_tag_counts)
    rejected_refs = {str(item.get("ref", "")) for item in topology_rejections}
    missing: list[str] = []
    for anchor in anchors:
        tag = anchor_tag(anchor["anchor_id"])
        if anchor["required_role"] == "challenger" and tag not in challenge_tags:
            missing.append(f"challenger:{anchor['anchor_id']}")
        if anchor["required_role"] == "generator" and tag not in candidate_tags:
            if not set(anchor.get("refs", [])) & rejected_refs:
                missing.append(f"generator:{anchor['anchor_id']}")
        if anchor["source"] == "collision_dream" and tag in candidate_tags and tag not in challenge_tags:
            missing.append(f"challenger:{anchor['anchor_id']}:adopted")
    if missing:
        raise ValueError(f"unconsumed collision anchors: {sorted(missing)}")
    duplicated = sorted(tag for tag, count in challenge_tag_counts.items() if count != 1)
    if duplicated:
        raise ValueError(f"collision anchors must have exactly one challenge lane: {duplicated}")


def validate_anchor_responses(
    anchors: list[dict[str, Any]], challenges: list[dict[str, Any]],
    generator_pass: dict[str, Any],
) -> None:
    responses = {
        str(item.get("target_attack", ""))
        for key in ("concessions", "rebuttals") for item in generator_pass.get(key, [])
    }
    responses.update(str(item.get("triggered_by", "")) for item in generator_pass.get("spawns", []))
    anchored_attacks = {
        str(item.get("attack", ""))
        for item in challenges
        if any(str(value).startswith("collision_anchor:") for value in item.get("provenance", []))
    }
    missing = anchored_attacks - responses
    if missing:
        raise ValueError(f"collision anchors received no Generator response: {sorted(missing)}")


def validate_collision_closure(
    supplemental_attacks: list[dict[str, Any]], generator_closure: dict[str, Any],
    generator_spawns: list[dict[str, Any]], challenger_closure: dict[str, Any],
) -> None:
    expected_attacks = {str(item.get("text", "")) for item in supplemental_attacks}
    answered_attacks = {
        str(item.get("target_attack", ""))
        for key in ("concessions", "rebuttals") for item in generator_closure.get(key, [])
    }
    if expected_attacks != answered_attacks:
        raise ValueError(
            f"Generator closure mismatch; missing={sorted(expected_attacks - answered_attacks)}, "
            f"unknown={sorted(answered_attacks - expected_attacks)}"
        )
    expected_spawns = {str(item.get("text", "")) for item in generator_spawns}
    attacked_spawns = {
        str(item.get("target_candidate", "")) for item in challenger_closure.get("attacks", [])
    }
    if expected_spawns != attacked_spawns:
        raise ValueError(
            f"Challenger closure mismatch; missing={sorted(expected_spawns - attacked_spawns)}, "
            f"unknown={sorted(attacked_spawns - expected_spawns)}"
        )
