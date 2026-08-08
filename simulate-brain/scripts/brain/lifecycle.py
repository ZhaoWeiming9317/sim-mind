from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LifecycleState:
    mode: str = "divergent"
    fsm: str = "cold"
    convergent_streak: int = 0


def advance_lifecycle(
    previous: LifecycleState,
    collision_occurred: bool,
    productive_collision: int,
    fragmentation_override: bool = False,
) -> LifecycleState:
    if not collision_occurred:
        mode = previous.mode
        fsm = previous.fsm
    else:
        fsm = "active"
        mode = "divergent" if productive_collision > 0 else "convergent"
    if fragmentation_override and mode == "convergent":
        mode = "divergent"
    streak = previous.convergent_streak + 1 if mode == "convergent" else 0
    return LifecycleState(mode, fsm, streak)
