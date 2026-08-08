"""
Scoring Module: 确定性评分计算 (三类边界中的「纯 script」层)

离散等级路由：所有 LLM 评分输入为 v ∈ {-3, +1, +3}.
主维度决定分桶，次维度仅作 tiebreaker (epsilon 权重 0.001)
无可调权重参数—消除 AI 微调把手.

调用方式 (JSON stdin -> JSON stdout):
  echo '{"action":"select_top_k","scores":[...]}' | python3 scoring.py
"""

import json
import math
import sys

CAUSAL_TRIGGER_PATTERNS = [
    "collider_detection_natural_nodes",
    "confounding",
    "causal_intervention",
    "deconfounding_required",
]

def select_top_k(data):
    items = data["scores"]
    c_max = data.get("c_max", 4)
    mode = data.get("entropy_mode", "divergent")

    if mode == "convergent":
        c_max = min(c_max, 3)

    tier_3 = [x for x in items if x.get("primary", x.get("score", 0)) == 3]
    tier_1 = [x for x in items if x.get("primary", x.get("score", 0)) == 1]
    tier_neg = [x for x in items if x.get("primary", x.get("score", 0)) == -3]

    tier_3.sort(key=lambda x: -x.get("secondary", 0))

    if len(tier_3) <= c_max:
        selected = tier_3
        peripheral = tier_1
    else:
        selected = tier_3[:c_max]
        peripheral = tier_3[c_max:] + tier_1

    discarded = tier_neg

    return {
        "selected": selected,
        "peripheral": peripheral,
        "discarded": discarded,
        "k": len(selected),
    }

def drift_trigger(data):
    coherence = data.get("focus_coherence", 1)
    drift = data.get("focus_drift", -3)

    if coherence == -3 and drift == 3:
        return {"verdict": "ask-to-clarify", "drift_signal": "intent_ambiguous"}
    elif coherence == -3 and drift <= 1:
        return {"verdict": "brief-back", "drift_signal": "intent_ambiguous"}
    else:
        return {"verdict": "auto-converge", "drift_signal": None}

def ltm_score(data):
    focus_rel = data.get("focus_relevance", -3)
    topic_rel = data.get("topic_relevance", -3)
    delta_days = data.get("delta_days", 0)
    time_decay = math.exp(-0.01 * delta_days)
    score = focus_rel + 0.001 * topic_rel + 0.000001 * time_decay
    return {"score": round(score, 6)}

def ltm_select(data):
    scores = data["scores"]
    c_min = data.get("c_min", 3)
    spotlight_count = data.get("spotlight_count", 4)

    eligible = [s for s in scores if s["score"] > -3]
    ranked = sorted(eligible, key=lambda x: -x["score"])
    max_inject = max(1, spotlight_count // 2)
    k = min(c_min, len(ranked))
    k = min(k, max_inject)
    return {"selected": ranked[:k], "k": k}

def salience_score(data):
    er = data.get("evidence_relevance", -3)
    cs = data.get("contradiction_score", -3)
    score = er + 0.001 * cs
    return {"score": round(score, 4)}

def replay_priority(data):
    gvu = data.get("gvu_score", 0.0)
    return {"priority": round(min(1.0, gvu), 4)}

def collision_tension(data):
    pairs = data.get("pairs", [])
    best_tension = 0
    best_pair = None
    for pair in pairs:
        sim = pair.get("sim", -3)
        conflict = 1 if pair.get("conclusion_conflict", False) else 0
        tension = sim * conflict
        if tension > best_tension:
            best_tension = tension
            best_pair = {
                "winner": pair.get("a", ""),
                "challenger": pair.get("b", ""),
                "tension_score": tension,
            }
    return {"best_pair": best_pair}

def reentry_trigger(data):
    sigma_sq = data.get("sigma_sq", 0.0)
    has_neg3 = data.get("has_negative_3", False)
    vg_collapse = data.get("vg_collapse", False)
    template_concentration = data.get("template_concentration", False)

    if sigma_sq > 2.5:
        return {"triggered": True, "trigger_type": "sigma_high"}
    if has_neg3:
        return {"triggered": True, "trigger_type": "generator_rejected"}
    if vg_collapse:
        return {"triggered": True, "trigger_type": "vg_collapse"}
    if template_concentration:
        return {"triggered": True, "trigger_type": "template_concentration"}
    return {"triggered": False, "trigger_type": None}

def dcm_trigger(data):
    mode = data.get("current_mode", "divergent")
    has_conflation = data.get("has_type_magnitude_conflation", False)
    if mode == "convergent" and has_conflation:
        return {"triggered": True}
    return {"triggered": False}

def peripheral_ref_count(data):
    anchors = data.get("peripheral_anchors", [])
    text = data.get("critic_output_text", "")
    count = sum(1 for a in anchors if a[:20] in text)
    return {"peripheral_ref_count": count}

def collision_debris_extract(data):
    collision_log = data.get("collision_log", {})
    critic_scores = data.get("critic_scores", [])
    w_t_item = data.get("w_t_item", "")
    tick = data.get("tick", 0)
    max_items = data.get("max_items", 7)

    debris = []

    for item in collision_log.get("all_spawns", []):
        text = item.get("text", "")
        if text and text != w_t_item:
            debris.append({
                "text": text[:100],
                "type": "orphan_spawn",
                "triggered_by": (item.get("triggered_by", "") or "")[:50],
                "tick": tick,
                "priority": 0,
            })

    for item in collision_log.get("concessions", []):
        withdrawn = item.get("withdrawn_candidate") or item.get("withdrawn", None)
        if withdrawn:
            debris.append({
                "text": withdrawn[:100],
                "type": "concession",
                "defeated_by": (item.get("target_attack", "") or "")[:50],
                "tick": tick,
                "priority": 1,
            })

    for item in critic_scores:
        v_i = item.get("v_i", 0)
        item_text = item.get("item", "")
        if v_i == 1 and item_text != w_t_item:
            debris.append({
                "text": item_text[:100],
                "type": "high_score_loser",
                "v_i": v_i,
                "tick": tick,
                "priority": 2,
            })

    debris.sort(key=lambda x: (x["priority"], -x.get("v_i", 0)))
    result = debris[:max_items]
    for item in result:
        del item["priority"]
    
    return {"debris": result, "count": len(result)}

def grounding_rate(data):
    assertions = data.get("assertions", [])
    omissions = data.get("omissions", [])
    if not assertions and not omissions:
        return {"grounding_rate": 1.0, "ungrounded_count": 0, "omission_count": 0, "total": 0}
    total = len(assertions) + len(omissions)
    grounded = sum(1 for a in assertions if a.get("status") == "grounded")
    mixed = sum(1 for a in assertions if a.get("status") == "mixed")
    ungrounded = len(assertions) - grounded - mixed
    omission_count = len(omissions)
    rate = (grounded + 0.5 * mixed) / total
    return {
        "grounding_rate": round(rate, 3),
        "ungrounded_count": ungrounded,
        "omission_count": omission_count,
        "total": total,
    }

def mode_from_collision(data):
    raw_count = data.get("productive_collision", 0)
    fsm_state = data.get("collision_fsm_state", "cold")
    if fsm_state == "cold":
        return {"mode_signal": None, "reason": "fsm_cold"}
    if raw_count > 0:
        return {"mode_signal": "divergent", "reason": "productive_collision>0"}
    return {"mode_signal": "convergent", "reason": "productive_collision==0"}

def causal_trigger_check(data):
    patterns = data.get("detected_patterns", [])
    triggered = [
        p for p in patterns
        if p.get("pattern", "") in CAUSAL_TRIGGER_PATTERNS
    ]
    return {"triggered": len(triggered) > 0, "matched": triggered}

ACTIONS = {
    "select_top_k": select_top_k,
    "drift_trigger": drift_trigger,
    "ltm_score": ltm_score,
    "ltm_select": ltm_select,
    "salience_score": salience_score,
    "replay_priority": replay_priority,
    "collision_tension": collision_tension,
    "reentry_trigger": reentry_trigger,
    "dcm_trigger": dcm_trigger,
    "peripheral_ref_count": peripheral_ref_count,
    "causal_trigger_check": causal_trigger_check,
    "mode_from_collision": mode_from_collision,
    "grounding_rate": grounding_rate,
    "collision_debris_extract": collision_debris_extract,
}

def main():
    data = json.load(sys.stdin)
    action = data.get("action")
    handler = ACTIONS.get(action)
    if handler is None:
        json.dump({"error": f"unknown action: {action}"}, sys.stdout, ensure_ascii=False)
    else:
        json.dump(handler(data), sys.stdout, ensure_ascii=False)

if __name__ == "__main__":
    main()
