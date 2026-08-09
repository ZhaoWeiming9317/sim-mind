from __future__ import annotations

from typing import Any


def format_report(
    winner: dict[str, Any], audit: dict[str, Any] | None,
    evidence: list[dict[str, Any]], challenges: list[dict[str, Any]],
    collision_log: dict[str, Any] | None = None,
    convergent_streak_warning: bool = False, drift_brief: str = "",
) -> str:
    """Join role-owned artifacts without another semantic model pass."""
    if not winner.get("summary"):
        return ""
    lines: list[str] = []
    if drift_brief.strip():
        lines.extend(["## 意图对齐", "", drift_brief.strip(), ""])
    title = str(winner.get("title", "")).strip()
    if title:
        lines.append(f"# {title}")
        lines.append("")
    lines.append(str(winner["summary"]))
    basis = str(winner.get("basis", "")).strip()
    if basis:
        lines.extend(["", "## 裁决依据", "", basis])
    collision = collision_log or {}
    collision_notes = [
        str(item.get("specific_correction", "")).strip()
        for item in collision.get("concessions", []) if item.get("specific_correction")
    ] + [
        str(item.get("rebuttal", "")).strip()
        for item in collision.get("rebuttals", []) if item.get("rebuttal")
    ] + [
        str(item.get("text", "")).strip()
        for item in collision.get("all_spawns", []) if item.get("text")
    ]
    if collision_notes:
        lines.extend(["", "## 碰撞修正"])
        lines.extend(f"- {item}" for item in collision_notes)
    caveats = [
        f"[{item.get('severity', '')}] {item.get('attack', '')}".strip()
        for item in challenges if item.get("severity") == "high" and item.get("attack")
    ][:3]
    if caveats:
        lines.append("")
        lines.append("## 限制与未决")
        for caveat in caveats:
            lines.append(f"- {caveat}")
    evidence_notes = [
        f"{item.get('source', '')}: {item.get('finding', '')}".strip(": ")
        for item in evidence if item.get("source") or item.get("finding")
    ][:3]
    if evidence_notes:
        lines.append("")
        lines.append("## 证据与来源")
        for note in evidence_notes:
            lines.append(f"- {note}")
    verified = [
        assertion for assertion in (audit or {}).get("assertions", [])
        if assertion.get("status") == "verified" and assertion.get("text")
    ]
    if verified:
        lines.append("")
        lines.append("## 已核实的支撑断言")
        for assertion in verified:
            refs = ", ".join(str(ref) for ref in assertion.get("support_refs", []))
            suffix = f" (refs: {refs})" if refs else ""
            lines.append(f"- {assertion.get('text', '')}{suffix}")
    probe = (audit or {}).get("probe")
    if (audit or {}).get("probe_triggered") and probe:
        lines.extend(["", "## 接地验证", "", f"⚠️ {probe.get('message', '')}"])
        for target in probe.get("targets", []):
            lines.append(f"- {target}")
    if convergent_streak_warning:
        lines.extend([
            "", "## 共盲风险", "",
            "系统已连续至少 5 个 tick 收敛；无碰撞不能区分真同意与共享盲区，建议引入外部反例。",
        ])
    lines.append("")
    return "\n".join(lines)
