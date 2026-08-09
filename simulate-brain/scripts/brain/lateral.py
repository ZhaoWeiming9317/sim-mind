from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LateralBudget:
    signal_limit: int
    reactivation_limit: int


def budget_for_mode(mode: str) -> LateralBudget:
    return LateralBudget(5, 3) if mode == "divergent" else LateralBudget(2, 1)


def lateral_trigger_reasons(
    collision_intensity: int, evidence_collision: dict[str, Any] | None,
    patterns: dict[str, Any] | None, drift_signal: str | None,
) -> list[str]:
    """Return observable structural events that justify lateral work."""
    reasons = []
    if collision_intensity > 0:
        reasons.append("collision_activity")
    if evidence_collision:
        reasons.append("evidence_vs_belief")
    if any(item.get("confidence") == "high" for item in (patterns or {}).get("signals", [])):
        reasons.append("high_confidence_pattern")
    if drift_signal == "intent_ambiguous":
        reasons.append("intent_ambiguity")
    return reasons


def select_signals(outputs: list[tuple[str, dict[str, Any]]], mode: str) -> list[dict[str, Any]]:
    signals = []
    for source, output in outputs:
        signal = output.get("lateral_signal")
        if not signal or signal.get("target") == source:
            continue
        signals.append({"source": source, **signal})
    signals.sort(key=lambda item: 0 if item.get("urgency") == "high" else 1)
    return signals[:budget_for_mode(mode).signal_limit]


def reactivation_targets(
    signals: list[dict[str, Any]], activation: dict[str, bool], mode: str
) -> list[dict[str, Any]]:
    selected = []
    seen = set()
    for signal in signals:
        target = signal.get("target")
        if signal.get("urgency") != "high" or activation.get(target, False) or target in seen:
            continue
        selected.append(signal)
        seen.add(target)
    return selected[:budget_for_mode(mode).reactivation_limit]
