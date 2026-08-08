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
