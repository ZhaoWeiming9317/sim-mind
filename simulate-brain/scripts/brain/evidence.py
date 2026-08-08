from __future__ import annotations

from typing import Any


def gate_evidence(raw: list[dict[str, Any]], limit: int = 4) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Capacity boundary only; semantic evidence scoring will be a separate isolated contract."""
    selected = [dict(item) for item in raw[:limit]]
    peripheral = [{"headline": str(item.get("title", ""))[:20], "level": 1} for item in raw[limit:]]
    return selected, peripheral
