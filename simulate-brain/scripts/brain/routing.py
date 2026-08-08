from __future__ import annotations

import re

from .models import Route, RouteDecision


COMPLEXITY_TERMS = {
    "分析", "架构", "设计", "方案", "策略", "重构", "实现", "调试", "错误",
    "异常", "失败", "bug", "原因", "对比", "比较", "权衡", "为什么", "是否可以",
    "analyze", "architecture", "design", "implement", "debug", "compare", "tradeoff", "why",
}
EVIDENCE_TERMS = {
    "搜索", "检索", "查找", "引用", "来源", "最新", "当前", "历史记录", "记忆",
    "search", "retrieve", "citation", "source", "latest", "current", "history", "memory",
}
RISK_TERMS = {
    "安全", "生产", "删除", "迁移", "法律", "医疗", "财务", "权限", "发布",
    "security", "production", "delete", "migration", "legal", "medical", "financial", "deploy",
}


def _hits(text: str, terms: set[str]) -> list[str]:
    lowered = text.casefold()
    return sorted(term for term in terms if term.casefold() in lowered)


def route_query(query: str, review_mode: str = "auto") -> RouteDecision:
    text = query.strip()
    if not text:
        raise ValueError("query must not be empty")

    evidence_hits = _hits(text, EVIDENCE_TERMS)
    complexity_hits = _hits(text, COMPLEXITY_TERMS)
    risk_hits = _hits(text, RISK_TERMS)
    technical_tokens = len(re.findall(r"\b(?:API|SQL|JSON|Python|agent|skill|MCP|LLM)\b", text, re.I))

    reasons: list[str] = []
    if evidence_hits:
        route = Route.RETRIEVE
        reasons.append("evidence:" + ",".join(evidence_hits[:3]))
    elif complexity_hits or len(text) > 120 or technical_tokens >= 3:
        route = Route.DELIBERATE
        if complexity_hits:
            reasons.append("complexity:" + ",".join(complexity_hits[:3]))
        if len(text) > 120:
            reasons.append("long_input")
        if technical_tokens >= 3:
            reasons.append("technical_density")
    else:
        route = Route.DIRECT
        reasons.append("simple_input")

    if review_mode not in {"auto", "always", "never"}:
        raise ValueError("review_mode must be auto, always, or never")
    review = review_mode == "always" or (
        review_mode == "auto" and (bool(risk_hits) or route == Route.RETRIEVE or len(complexity_hits) >= 2)
    )
    if review:
        reasons.append("review_required")
    return RouteDecision(route=route, reasons=reasons, review=review)
