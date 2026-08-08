from __future__ import annotations

from typing import Any


def build_support_catalog(workspace: Any) -> list[dict[str, Any]]:
    """Create stable pointers. This function labels structure; it judges no semantics."""
    catalog: list[dict[str, Any]] = []

    def add(prefix: str, items: list[dict[str, Any]], text_key: str, source: str) -> None:
        for index, item in enumerate(items):
            text = str(item.get(text_key, "")).strip()
            if text:
                catalog.append({
                    "ref": f"{prefix}:{index}", "source": source, "text": text,
                    "critical": source == "challenge" and item.get("severity") == "high",
                })

    add("candidate", workspace.read("think.candidates") or [], "title", "candidate")
    add("challenge", workspace.read("think.challenges") or [], "attack", "challenge")
    add("evidence", workspace.read("evidence.selected", []), "finding", "evidence")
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

    omissions = []
    for omission in raw.get("omission_candidates", []):
        ref = omission.get("ref", "")
        if ref in known and ref not in referenced:
            item = {"ref": ref, "reason": omission.get("reason", "")}
            omissions.append(item)
            unverified.append({
                "tick": tick, "type": "grounding_omission", "target": ref,
                "attack": f"Test the omitted material before accepting the answer: {item['reason']}",
            })
    return {
        "assertions": assertions, "omissions": omissions,
        "unverified": unverified, "all_verified": not unverified,
    }
