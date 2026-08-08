from __future__ import annotations

from copy import deepcopy
from typing import Any


def apply_skip_update(previous: dict[str, Any], tick: int) -> dict[str, Any]:
    """Advance the boundary without mutating cognitive content."""
    state = deepcopy(previous)
    state["tick"] = tick
    return state


def heartbeat_active(competition_log: list[dict[str, Any]]) -> bool:
    recent = competition_log[-3:]
    return len(recent) == 3 and all(item.get("collision_pair") is None for item in recent)


HEARTBEAT_INSTRUCTION = (
    "[heartbeat] Three consecutive active ticks had no internal collision. Produce one severity=high "
    "provocation against the most questionable selected item; attack an implicit premise or boundary."
)
