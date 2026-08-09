from __future__ import annotations

from typing import Any


class DynamicSelectionError(ValueError):
    pass


def validate_self_selection(
    signal: dict[str, Any], response: Any, capability_name: str,
) -> bool:
    """Validate signal/response coherence without judging response semantics."""
    relevance = signal.get("relevance")
    if relevance == -3 and response is not None:
        raise DynamicSelectionError(
            f"{capability_name} selected out but returned a response"
        )
    if relevance == 3 and (response is None or response == [] or response == {}):
        raise DynamicSelectionError(
            f"{capability_name} selected in but returned no content"
        )
    if relevance not in {-3, 3}:
        raise DynamicSelectionError(
            f"{capability_name} relevance must be -3 or 3"
        )
    return relevance == 3


def validate_intent_drift(value: dict[str, Any]) -> str:
    coherence, drift = value.get("focus_coherence"), value.get("focus_drift")
    expected = (
        "ask-to-clarify" if coherence == -3 and drift == 3
        else "brief-back" if coherence == -3
        else "auto-converge"
    )
    if value.get("verdict") != expected:
        raise DynamicSelectionError(
            f"intent drift verdict must be {expected} for coherence={coherence}, drift={drift}"
        )
    signal = value.get("signal")
    if (expected in {"ask-to-clarify", "brief-back"}) != (signal == "intent_ambiguous"):
        raise DynamicSelectionError("intent_ambiguous signal must match incoherent focus")
    return expected
