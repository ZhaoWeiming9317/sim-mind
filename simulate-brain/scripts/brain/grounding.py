from __future__ import annotations

from typing import Any


def build_support_catalog(workspace: Any) -> list[dict[str, Any]]:
    """Create stable pointers. This function labels structure; it judges no semantics."""
    catalog: list[dict[str, Any]] = []

    query = str(workspace.read("input.user_query", "")).strip()
    if query:
        catalog.append({
            "ref": "input:0", "source": "input", "text": query, "critical": False,
        })

    def add(prefix: str, items: list[dict[str, Any]], text_key: str, source: str) -> None:
        for index, item in enumerate(items):
            text = str(item.get(text_key, "")).strip()
            if text:
                catalog.append({
                    "ref": f"{prefix}:{index}", "source": source, "text": text,
                    "critical": (
                        source == "challenge" and item.get("severity") == "high"
                    ) or (
                        source == "evidence" and item.get("contradiction_score") == 3
                    ),
                })

    add("candidate", workspace.read("think.candidates") or [], "title", "candidate")
    add("challenge", workspace.read("think.challenges") or [], "attack", "challenge")
    add("evidence", workspace.read("evidence.selected", []), "finding", "evidence")
    add("ltm", workspace.read("ltm.memories", []), "summary", "ltm")
    add("collision", workspace.read("think.collision_log.all_spawns", []), "text", "collision")
    patterns = workspace.read("think.patterns.signals", [])
    add("pattern", patterns, "evidence", "pattern")
    validation = workspace.read("causal.validation")
    if validation:
        catalog.append({
            "ref": "causal:0", "source": "causal_validation",
            "text": "mechanically validated causal graph", "critical": False,
        })
    return catalog


def audit_grounding(
    raw: dict[str, Any], catalog: list[dict[str, Any]], tick: int,
) -> dict[str, Any]:
    """Mechanically validate pointer existence and declared omission relationships."""
    known = {item["ref"] for item in catalog}
    assertions = []
    unverified = []
    referenced: set[str] = set()
    for claim in raw.get("assertions", []):
        refs = list(dict.fromkeys(claim.get("support_refs", [])))
        valid = [ref for ref in refs if ref in known]
        unknown = [ref for ref in refs if ref not in known]
        status = "verified" if valid and not unknown else "unverified"
        item = {
            "assertion_id": claim.get("assertion_id", ""), "text": claim.get("text", ""),
            "support_refs": valid, "unknown_refs": unknown, "status": status,
        }
        assertions.append(item)
        referenced.update(valid)
        if status == "unverified":
            unverified.append({
                "tick": tick, "type": "unsupported_assertion", "target": item["text"],
                "attack": "Demand support for the assertion; no valid grounding pointer was supplied.",
                "unknown_refs": unknown,
            })

    omission_candidates = list(raw.get("omission_candidates", []))
    nominated_refs = {item.get("ref", "") for item in omission_candidates}
    omission_candidates.extend({
        "ref": item["ref"],
        "reason": "critical support was not explicitly addressed by the accepted response",
    } for item in catalog if item.get("critical") and item["ref"] not in nominated_refs)

    omissions = []
    seen_omissions: set[str] = set()
    for omission in omission_candidates:
        ref = omission.get("ref", "")
        if ref in known and ref not in referenced and ref not in seen_omissions:
            item = {"ref": ref, "reason": omission.get("reason", "")}
            omissions.append(item)
            seen_omissions.add(ref)
            unverified.append({
                "tick": tick, "type": "grounding_omission", "target": ref,
                "attack": f"Test the omitted material before accepting the answer: {item['reason']}",
            })
    verified_count = sum(1 for item in assertions if item["status"] == "verified")
    ungrounded_count = len(assertions) - verified_count
    omission_count = len(omissions)
    total = len(assertions) + len(omissions)
    grounding_rate = verified_count / total if total else 0.0
    probe_triggered = total > 0 and grounding_rate < 0.6
    probe_targets = [
        item.get("target", "") for item in unverified if item.get("target")
    ]
    return {
        "assertions": assertions, "omissions": omissions,
        "unverified": unverified, "all_verified": not unverified,
        "grounding_rate": round(grounding_rate, 4),
        "ungrounded_count": ungrounded_count, "omission_count": omission_count, "total": total,
        "probe_triggered": probe_triggered,
        "probe": ({
            "message": (
                f"本轮结论中 {len(unverified)}/{total} 项未通过机械接地验证；"
                "它们会在下一轮交给 Challenger 对抗检查。你也可以直接提供相关证据或反例。"
            ),
            "targets": probe_targets,
        } if probe_triggered else None),
    }
