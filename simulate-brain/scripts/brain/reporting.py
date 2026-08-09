from __future__ import annotations

from typing import Any


def format_report(
    raw: dict[str, Any] | None, audit: dict[str, Any] | None, verdict: str | None,
    convergent_streak_warning: bool = False, drift_brief: str = "",
) -> str:
    """Assemble the Reporter's structured output into a human-readable markdown report.

    Deterministic assembly only: it joins role-owned content and mechanical audit
    status; it never invents, rephrases, or judges any claim.
    """
    if not raw or not raw.get("summary"):
        return ""
    lines: list[str] = []
    if drift_brief.strip():
        lines.extend(["## 意图对齐", "", drift_brief.strip(), ""])
    title = str(raw.get("title", "")).strip()
    if title:
        lines.append(f"# {title}")
        lines.append("")
    lines.append(str(raw["summary"]))
    for section in raw.get("sections", []):
        heading = str(section.get("heading", "")).strip()
        content = str(section.get("content", "")).strip()
        if heading and content:
            lines.append("")
            lines.append(f"## {heading}")
            lines.append("")
            lines.append(content)
    caveats = [str(item).strip() for item in raw.get("caveats", []) if str(item).strip()]
    if caveats:
        lines.append("")
        lines.append("## 限制与未决")
        for caveat in caveats:
            lines.append(f"- {caveat}")
    evidence_notes = [
        str(item).strip() for item in raw.get("evidence_notes", []) if str(item).strip()
    ]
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
