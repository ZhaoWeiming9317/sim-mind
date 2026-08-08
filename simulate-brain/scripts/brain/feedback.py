from __future__ import annotations

from copy import deepcopy
from typing import Any


def default_session_state() -> dict[str, Any]:
    return {
        "tick": 0,
        "core_self": {"focus": "", "constraints": []},
        "entropy": {"current_mode": "divergent", "collision_fsm_state": "cold", "convergent_streak": 0},
        "working_memory": {
            "stm": [], "competition_log": [], "reentrant_coalitions": [],
            "collision_debris": [], "prev_lateral_edges": [], "grounding_unverified": [],
            "activation_history": [],
            "ltm_candidates": [],
        },
    }


def collision_debris(
    collision_log: dict[str, Any], critic_scores: list[dict[str, Any]], winner_title: str
) -> list[dict[str, Any]]:
    debris: list[dict[str, Any]] = []
    for spawn in collision_log.get("all_spawns", []):
        if spawn.get("text") != winner_title:
            debris.append({
                "type": "orphan_spawn", "text": spawn.get("text", ""),
                "triggered_by": spawn.get("triggered_by", ""), "v_i": _score(spawn.get("text", ""), critic_scores),
            })
    for concession in collision_log.get("concessions", []):
        if concession.get("withdrawn_candidate"):
            debris.append({
                "type": "concession", "text": concession["withdrawn_candidate"],
                "specific_correction": concession.get("specific_correction"),
                "v_i": _score(concession["withdrawn_candidate"], critic_scores),
            })
    for score in critic_scores:
        if score.get("v_i") == 1 and score.get("item") != winner_title:
            debris.append({"type": "high_score_loser", "text": score.get("item", ""), "v_i": 1})
    priority = {"orphan_spawn": 0, "concession": 1, "high_score_loser": 2}
    debris.sort(key=lambda item: (priority[item["type"]], -int(item.get("v_i", -3))))
    return debris[:7]


def reentrant_coalitions(
    tick: int,
    critic_scores: list[dict[str, Any]],
    challenges: list[dict[str, Any]],
    collision_log: dict[str, Any],
    winner_title: str,
    belief_revision: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    coalitions: list[dict[str, Any]] = []
    if belief_revision:
        coalitions.append({
            "tick": tick, "type": "belief_revision", "source": "STM_Contradiction",
            "text": (
                f"[再入] [信念修正] 当前结论与 tick {belief_revision.get('conflicting_tick')} 冲突："
                f"{belief_revision.get('old_summary', '')} | {belief_revision.get('reason', '')}"
            ),
        })
    rejected = [item for item in critic_scores if int(item.get("v_i", 0)) < 0]
    if rejected:
        loser = min(rejected, key=lambda item: int(item.get("v_i", 0)))
        coalitions.append({
            "tick": tick, "type": "loser_perspective", "source": "Critic",
            "text": f"[再入] [败者视角] {loser.get('item', '')}: {loser.get('reason', '')}",
        })
    tied = [item for item in critic_scores if item.get("v_i") == 3 and item.get("item") != winner_title]
    if tied:
        coalitions.append({
            "tick": tick, "type": "verdict_collision", "source": "Arbitrator",
            "text": f"[再入] [裁决碰撞] 等分未选路径: {tied[0].get('item', '')}",
        })
    orphan = next((
        spawn for spawn in collision_log.get("all_spawns", []) if spawn.get("text") != winner_title
    ), None)
    if orphan:
        coalitions.append({
            "tick": tick, "type": "emergent_orphan", "source": "Collision",
            "text": f"[再入] [涌现孤儿] {orphan.get('text', '')}，触发自: {orphan.get('triggered_by', '')}",
        })
    if not coalitions and challenges:
        strongest = sorted(
            challenges, key=lambda item: {"high": 0, "medium": 1, "low": 2}.get(item.get("severity"), 3)
        )[0]
        coalitions.append({
            "tick": tick, "type": "challenger_echo", "source": "Challenger",
            "text": f"[再入] [挑战回声] {strongest.get('attack', strongest.get('headline', ''))}",
        })
    return coalitions[:3]


def apply_response_update(
    previous: dict[str, Any], tick: int, entropy: dict[str, Any], winner: dict[str, Any],
    competition_log: dict[str, Any], critic_scores: list[dict[str, Any]],
    challenges: list[dict[str, Any]], collision_log: dict[str, Any],
    lateral_signals: list[dict[str, Any]] | None = None,
    activation_vector: list[int] | None = None,
    grounding_unverified: list[dict[str, Any]] | None = None,
    ltm_candidate: dict[str, Any] | None = None,
    belief_revision: dict[str, Any] | None = None,
    unresolved_tension: dict[str, Any] | None = None,
) -> dict[str, Any]:
    state = deepcopy(previous)
    memory = state["working_memory"]
    winner_title = str(winner.get("title", ""))
    memory["stm"] = (memory.get("stm", []) + [{
        "tick": tick, "W_t_summary": winner.get("summary", ""),
        "source": winner.get("source", ""), "evidence_summary": "",
    }])[-20:]
    log_entry = deepcopy(competition_log)
    log_entry["tick"] = tick
    log_entry["unresolved_tension"] = deepcopy(unresolved_tension)
    memory["competition_log"] = (memory.get("competition_log", []) + [log_entry])[-7:]
    memory["collision_debris"] = collision_debris(collision_log, critic_scores, winner_title)
    memory["reentrant_coalitions"] = reentrant_coalitions(
        tick, critic_scores, challenges, collision_log, winner_title, belief_revision
    )
    memory["prev_lateral_edges"] = deepcopy(lateral_signals or [])
    history = memory.setdefault("activation_history", [])
    if activation_vector is not None:
        history.append({"tick": tick, "vector": list(activation_vector)})
        memory["activation_history"] = history[-20:]
    memory["grounding_unverified"] = deepcopy(grounding_unverified or [])[:10]
    if ltm_candidate is not None:
        candidate = deepcopy(ltm_candidate)
        candidate["tick"] = tick
        memory["ltm_candidates"] = (memory.get("ltm_candidates", []) + [candidate])[-20:]
    state["tick"] = tick
    state["entropy"] = deepcopy(entropy)
    state["core_self"]["focus"] = winner.get("summary", state["core_self"].get("focus", ""))
    return state


def apply_think_more_update(
    previous: dict[str, Any], tick: int, entropy: dict[str, Any], dcm: dict[str, Any], winner: dict[str, Any]
) -> dict[str, Any]:
    """Control-write only: preserve all cognitive content fields exactly."""
    state = deepcopy(previous)
    state["tick"] = tick
    state["entropy"] = deepcopy(entropy)
    if dcm.get("status") == "triggered":
        state["working_memory"]["reentrant_coalitions"] = [{
            "tick": tick, "type": "dcm_challenge", "source": "DCM",
            "text": f"[再入] [DCM] 验证类型/量级边界: {winner.get('title', '')}",
        }]
    return state


def _score(text: str, scores: list[dict[str, Any]]) -> int:
    for item in scores:
        if item.get("item") == text:
            return int(item.get("v_i", -3))
    return -3
