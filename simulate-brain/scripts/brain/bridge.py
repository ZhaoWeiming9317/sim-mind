from __future__ import annotations

from copy import deepcopy
from typing import Any


SLEEP_INPUT_SCHEMA_VERSION = 1


def prepare_ltm_candidate(
    candidate: dict[str, Any] | None, grounding_audit: dict[str, Any],
    session_id: str, tick: int,
) -> dict[str, Any] | None:
    if candidate is None:
        return None
    known_refs = {
        ref for assertion in grounding_audit.get("assertions", [])
        for ref in assertion.get("support_refs", [])
    }
    refs = list(dict.fromkeys(candidate.get("source_refs", [])))
    unknown = [ref for ref in refs if ref not in known_refs]
    if unknown:
        raise ValueError(f"LTM candidate contains unknown grounding refs: {unknown}")
    return {
        "tick": tick, "summary": candidate.get("summary", ""),
        "reason": candidate.get("reason", ""), "source_refs": refs,
        "source_session": session_id,
    }


def story_entry(
    tick: int, mode: str, verdict: str, gvu: float, encoding: dict[str, Any],
) -> dict[str, Any]:
    return {
        "tick": tick,
        "W_t": encoding.get("title", ""),
        "mode": mode,
        "verdict": verdict,
        "narrative": encoding.get("narrative", ""),
        "GVU_Fitness_Score": gvu,
        "episodic_metadata": {
            "replay_priority": gvu,
            "encoding_context": encoding.get("encoding_context", ""),
            "consolidation_target": encoding.get("consolidation_target", "semantic"),
        },
    }


def sleep_input(
    session_id: str, tick: int, state: dict[str, Any], story: dict[str, Any],
    ltm_candidate: dict[str, Any] | None, grounding_audit: dict[str, Any],
) -> dict[str, Any]:
    memory = state["working_memory"]
    current_stm = next(
        (item for item in reversed(memory.get("stm", [])) if item.get("tick") == tick), None
    )
    return {
        "schema_version": SLEEP_INPUT_SCHEMA_VERSION,
        "session_id": session_id,
        "tick": tick,
        "stm_entry": deepcopy(current_stm),
        "story": deepcopy(story),
        "ltm_candidate": deepcopy(ltm_candidate),
        "competition_log": deepcopy(memory.get("competition_log", [])),
        "collision_debris": deepcopy(memory.get("collision_debris", [])),
        "activation_history": deepcopy(memory.get("activation_history", [])),
        "grounding_audit": deepcopy(grounding_audit),
    }
