from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ReentryDecision:
    triggered: bool
    trigger_type: str | None


def critic_reentry_decision(
    stats: dict[str, Any], scores: list[dict[str, Any]], patterns: dict[str, Any]
) -> ReentryDecision:
    if float(stats.get("variance", 0)) >= 4.0:
        return ReentryDecision(True, "sigma_high")
    if stats.get("generator_collapse") is True:
        return ReentryDecision(True, "vg_collapse")
    generator_scores = [item for item in scores if str(item.get("source", "")).casefold() == "generator"]
    if generator_scores and all(int(item.get("v_i", 0)) == -3 for item in generator_scores):
        return ReentryDecision(True, "generator_rejected")
    if any(item.get("pattern") == "template_concentration" for item in patterns.get("signals", [])):
        return ReentryDecision(True, "template_concentration")
    return ReentryDecision(False, None)


def reentry_inputs(scores: list[dict[str, Any]], challenges: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    rejected = [item for item in scores if int(item.get("v_i", 0)) < 0]
    attacked = {item.get("target") for item in challenges if item.get("severity") == "high"}
    survivors = [
        item for item in scores
        if int(item.get("v_i", 0)) == 3 and item.get("item") not in attacked
    ]
    return (
        {"conflict_items": rejected, "critic_guidance": scores[:1]},
        {"unchallenged_survivors": survivors, "attack_instruction": "find deeper boundary failures"},
    )
