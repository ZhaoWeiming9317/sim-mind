from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class GenerationResult:
    data: dict[str, Any]
    usage: dict[str, int] = field(default_factory=dict)


class ModelProvider(Protocol):
    def generate(
        self, system: str, payload: dict[str, Any], schema: dict[str, Any] | None = None
    ) -> GenerationResult: ...


class FakeProvider:
    """Deterministic provider for tests and local workflow inspection."""

    def __init__(self) -> None:
        self.calls = 0

    def generate(
        self, system: str, payload: dict[str, Any], schema: dict[str, Any] | None = None
    ) -> GenerationResult:
        self.calls += 1
        kind = payload.get("kind")
        workspace = payload.get("workspace", {})
        if kind == "pre_tick_gate":
            query = workspace.get("input", {}).get("user_query", "").strip()
            skip = query in {"你好", "收到", "谢谢", "好的"}
            data = {"gate_decision": {
                "tick_type": "skip" if skip else "active",
                "inspiration_mode": any(word in query for word in ("灵感", "猜想", "直觉")),
                "short_answer": "你好，我在。" if skip else "",
                "reason_code": "greeting" if skip else "analysis_needed",
            }}
        elif kind == "attention_gate":
            query = workspace.get("input", {}).get("user_query", "")
            reentry = workspace.get("state", {}).get("reentrant_coalitions", [])
            raw = [query, "retain cognitive isolation", "collapse all roles into one agent"]
            raw.extend(item.get("text", "") for item in reentry[:2] if item.get("text"))
            data = {"raw": raw[:5], "speech_act_type": "discuss_about", "comparison_set": None}
        elif kind == "spotlight_scorer":
            raw = workspace.get("spotlight", {}).get("raw", [])
            data = {"assessment": {
                "scores": [
                    {"item": item, "primary": 3, "secondary": 3 if index else 1}
                    for index, item in enumerate(raw)
                ],
                "relations": [{
                    "left": "retain cognitive isolation", "right": "collapse all roles into one agent",
                    "sim": 3, "conclusion_conflict": True,
                }] if len(raw) >= 3 else [],
            }}
        elif kind == "intent_drift":
            data = {
                "focus_coherence": 3, "focus_drift": 1, "verdict": "auto-converge",
                "signal": None, "brief": "",
            }
        elif kind == "pd_phase0":
            data = {"dimension_map": {"attractor": "structure", "dimensions": [
                {"name": "structure", "description": "component relations", "gravity": "primary"},
                {"name": "boundary", "description": "failure conditions", "gravity": "hidden"},
                {"name": "cost", "description": "resource and call budget", "gravity": "secondary"},
            ]}, "frame_assessment": {
                "dominant_frame": "implementation structure",
                "decision_objective": "preserve effective cognition with less orchestration",
                "proxy_metric": "model call count",
                "proxy_risk": "medium",
                "missing_perspectives": ["downstream agent", "memory consumer"],
                "alternative_frames": [{
                    "name": "causal effect", "question": "which mechanisms demonstrably change the result?",
                }],
            }}
        elif kind == "dmn":
            peripheral = workspace.get("spotlight", {}).get("peripheral", [])
            data = {"dmn_injection": ({
                "headline": peripheral[0]["headline"], "frame_keywords": ["current frame"],
                "exclusion_reason": "furthest suppressed item",
            } if peripheral else None)}
        elif kind == "retriever":
            state = workspace.get("state", {})
            mode = state.get("entropy", {}).get("current_mode", "divergent")
            competition = state.get("competition_log", [])
            peripheral = competition[-1].get("peripheral", []) if competition else []
            debris = state.get("collision_debris", [])
            if mode == "divergent":
                debris = [item for item in debris if item.get("type") in {"orphan_spawn", "concession"}]
            else:
                debris = [item for item in debris if item.get("type") == "high_score_loser"]
            cues = [item.get("headline", "") for item in peripheral] + [item.get("text", "") for item in debris]
            memories = workspace.get("ltm", {}).get("memories", [])
            evidence = [{
                "title": item.get("summary", "memory"),
                "source": f"LTM:{item.get('memory_id', 'unknown')}",
                "finding": item.get("summary", ""), "direction": "neutral",
                "cue": cues[0] if cues else "focus",
            } for item in memories[:5]]
            relevance = 3 if evidence else -3
            data = {
                "signal": {"relevance": relevance, "headline": "directed evidence" if relevance == 3 else "no retrieval target"},
                "evidence": evidence if relevance == 3 else None,
            }
        elif kind == "evidence_scorer":
            raw = workspace.get("evidence", {}).get("raw", [])
            stm = workspace.get("state", {}).get("stm", [])
            data = {"assessment": [{
                "evidence_index": index,
                "evidence_relevance": 3,
                "contradiction_score": -3,
                "contradicted_stm_index": None,
            } for index, _ in enumerate(raw)]}
        elif kind in {"generator", "generator_reentry"}:
            anchors = workspace.get("think", {}).get("collision_anchors", [])
            generator_anchor_tags = [
                f"collision_anchor:{item.get('anchor_id', '')}"
                for item in anchors if item.get("required_role") == "generator"
            ]
            topology_refs = [
                f"memory:{item.get('memory_id', '')}"
                for item in workspace.get("ltm", {}).get("topological", []) if item.get("memory_id")
            ]
            data = {"signal": {
                "relevance": 3, "headline": "constructive paths", "topology_rejections": [],
            }, "candidates": [
                {"title": "typed workspace", "summary": "isolate context by schema", "dimension": "structure", "provenance": ["spotlight"], "topology_refs": []},
                {"title": "dynamic activation", "summary": "activate capability on demand", "dimension": "cost", "provenance": ["dimension_map"], "topology_refs": []},
                {"title": "topology probe", "summary": "inject remote graph neighbor", "dimension": "boundary", "provenance": ["ltm.topological", *generator_anchor_tags], "topology_refs": topology_refs},
            ]}
        elif kind in {"challenger", "challenger_reentry"}:
            candidates = workspace.get("think", {}).get("candidates") or []
            target = candidates[0]["title"] if candidates else "missing candidate"
            heartbeat = payload.get("phase_input", {}).get("heartbeat_instruction")
            grounding_feedback = workspace.get("state", {}).get("grounding_unverified", [])
            anchors = workspace.get("think", {}).get("collision_anchors", [])
            adopted_tags = {
                value for item in candidates for value in item.get("provenance", [])
                if str(value).startswith("collision_anchor:")
            }
            lanes = [
                item for item in anchors
                if item.get("required_role") == "challenger"
                or f"collision_anchor:{item.get('anchor_id', '')}" in adopted_tags
            ]
            challenges = []
            for index, anchor in enumerate(lanes):
                tag = f"collision_anchor:{anchor.get('anchor_id', '')}"
                challenges.append({
                    "headline": f"{anchor.get('source', 'structural')} lane",
                    "target": target, "severity": "high",
                    "attack": f"{anchor.get('source', 'structural')} tension {index} remains unresolved",
                    "provenance": [anchor.get("source", "structural"), tag],
                    "topology_refs": [
                        ref for ref in anchor.get("refs", []) if str(ref).startswith("memory:")
                    ],
                })
            if heartbeat:
                challenges.append({
                    "headline": "heartbeat premise attack", "target": target, "severity": "high",
                    "attack": "[heartbeat] hidden boundary may fail", "provenance": ["heartbeat"],
                    "topology_refs": [],
                })
            if not challenges:
                challenges = [{
                    "headline": "heartbeat premise attack" if heartbeat else "schema may overconstrain",
                    "target": target, "severity": "high",
                    "attack": "[heartbeat] hidden boundary may fail" if heartbeat else "fixed schemas can suppress novelty",
                    "provenance": (
                        ["heartbeat"] if heartbeat else
                        ["grounding_feedback"] if grounding_feedback else ["candidate"]
                    ),
                    "topology_refs": [],
                }]
            data = {"signal": {"relevance": 3, "headline": "material boundary attack"}, "challenges": challenges}
        elif kind == "pattern_detector":
            top_down = payload.get("phase_input", {}).get("top_down_override")
            signals = ([{
                "pattern": "type_magnitude_conflation", "confidence": "medium",
                "causal_kind": None,
                "affected_component": "arbitration", "suggested_action": "delay absolute commitment",
                "evidence": top_down,
            }, {
                "pattern": "collider_detection_natural_nodes", "confidence": "high",
                "causal_kind": "collider_detection_natural_nodes",
                "affected_component": "novelty loss", "suggested_action": "validate converging causes",
                "evidence": top_down,
            }] if top_down else [])
            data = {
                "signal": {"relevance": 3 if signals else -3, "headline": "boundary tension"},
                "patterns": {"headline": "boundary tension", "signals": signals} if signals else None,
            }
        elif kind == "pd_fusion":
            data = {"fusion_assessment": {
                "fusion_detected": True,
                "new_dimensions": [{
                    "name": "elastic-boundary", "description": "typed yet adaptive exchange",
                    "triggered_by_spawn": "elastic typed boundary",
                }],
            }}
        elif kind == "generator_collision":
            attacks = payload.get("phase_input", {}).get("challenger_attacks", [])
            data = {"concessions": [], "rebuttals": [{
                "target_attack": item.get("attack", ""),
                "rebuttal": f"response to {item.get('headline', 'attack')}",
            } for item in attacks], "spawns": ([{
                "text": "elastic typed boundary", "triggered_by": attacks[0].get("attack", ""),
                "parent_refs": [attacks[0].get("target", ""), *attacks[0].get("topology_refs", [])],
            }] if attacks else [])}
        elif kind == "challenger_collision":
            candidates = payload.get("phase_input", {}).get("generator_candidates", [])
            attacks = payload.get("phase_input", {}).get("own_attacks", [])
            attacked = {item.get("target", "") for item in attacks}
            data = {"coverage_map": [{
                "candidate": item.get("title", ""),
                "covered": item.get("title", "") in attacked,
                "covering_attack": next((
                    attack.get("attack") for attack in attacks
                    if attack.get("target") == item.get("title")
                ), None),
            } for item in candidates], "supplemental_attacks": [{
                "text": f"uncovered boundary in {item.get('title', '')}", "severity": "high",
                "target_candidate": item.get("title", ""),
            } for item in candidates if item.get("title", "") not in attacked], "spawns": []}
        elif kind == "generator_closure":
            attacks = payload.get("phase_input", {}).get("supplemental_attacks", [])
            data = {"concessions": [], "rebuttals": [{
                "target_attack": item.get("text", ""),
                "rebuttal": f"closed response to {item.get('target_candidate', 'candidate')}",
            } for item in attacks]}
        elif kind == "challenger_closure":
            spawns = payload.get("phase_input", {}).get("generator_spawns", [])
            data = {"attacks": [{
                "text": f"closure attack on {item.get('text', '')}", "severity": "high",
                "target_candidate": item.get("text", ""),
            } for item in spawns]}
        elif kind == "challenger_anchor_completion":
            anchors = payload.get("phase_input", {}).get("post_collision_anchors", [])
            candidates = workspace.get("think", {}).get("candidates") or []
            target = candidates[0].get("title", "") if candidates else ""
            data = {"challenges": [{
                "headline": f"{item.get('source', 'structural')} completion",
                "target": target, "severity": "high",
                "attack": f"{item.get('source', 'structural')} exposes an unresolved boundary",
                "provenance": [
                    item.get("source", "structural"),
                    f"collision_anchor:{item.get('anchor_id', '')}",
                ],
                "topology_refs": [],
            } for item in anchors]}
        elif kind == "generator_lateral":
            data = {"revised_candidates": None, "lateral_signal": {
                "target": "pattern_detector", "message": "inspect elastic boundary pattern", "urgency": "high",
            }}
        elif kind == "challenger_lateral":
            data = {"revised_challenges": None, "lateral_signal": None}
        elif kind in {"retriever_lateral", "pattern_detector_lateral"}:
            data = {"lateral_signal": None}
        elif kind == "causal_validator":
            data = {"graph": {
                "nodes": ["schema rigidity", "novelty loss", "role collapse"],
                "edges": [
                    {"source": "schema rigidity", "target": "novelty loss"},
                    {"source": "role collapse", "target": "novelty loss"},
                ],
                "treatments": ["schema rigidity"], "outcomes": ["novelty loss"],
            }}
        elif kind == "critic":
            data = {
                "scores": [{"item": "elastic typed boundary", "source": "collision_spawn", "v_i": 3, "reason": "preserves isolation and novelty"}],
                "stats": {"variance": 0.0, "p_estimate": 0.8, "generator_collapse": False, "isomorphism_warning": None},
                "collision_raw": {"productive_collision": 1, "commentary": "attack produced a new boundary design"},
            }
        elif kind == "arbitrator":
            data = {
                "verdict": "RESPONSE",
                "W_t": {"title": "elastic typed boundary", "summary": "Use typed exchange boundaries without constraining private role search.", "source": "collision_spawn", "basis": "survived challenge and preserved novelty"},
                "GVU_Fitness_Score": 0.85,
                "dcm": {"status": "not_triggered", "reason": "claim remains conditional"},
                "unresolved_tension": None,
            }
        elif kind == "grounder":
            catalog = workspace.get("grounding", {}).get("support_catalog", [])
            candidate_ref = next((item["ref"] for item in catalog if item.get("source") == "candidate"), "")
            challenge_ref = next((item["ref"] for item in catalog if item.get("critical")), "")
            data = {"raw": {
                "assertions": [{
                    "assertion_id": "a1",
                    "text": workspace.get("arbitration", {}).get("W_t", {}).get("summary", ""),
                    "support_refs": [candidate_ref] if candidate_ref else [],
                }],
                "omission_candidates": ([{
                    "ref": challenge_ref, "reason": "high-severity challenge is not explicit in the answer",
                }] if challenge_ref else []),
            }}
        elif kind == "memory_encoder":
            winner = workspace.get("arbitration", {}).get("W_t", {})
            audit = workspace.get("grounding", {}).get("audit", {})
            refs = [
                ref for assertion in audit.get("assertions", [])
                for ref in assertion.get("support_refs", [])
            ]
            data = {
                "encoding": {
                    "title": winner.get("title", ""),
                    "narrative": winner.get("summary", ""),
                    "encoding_context": "adaptive architecture analysis",
                    "consolidation_target": "procedural",
                },
                "ltm_candidate": {
                    "summary": winner.get("summary", ""),
                    "reason": "reusable isolated-agent design principle",
                    "source_refs": list(dict.fromkeys(refs)),
                } if winner.get("summary") else None,
                "belief_revision": None,
            }
        elif kind == "review":
            draft = payload["draft"]
            data = {
                "accepted": True,
                "issues": [],
                "final_answer": draft["answer"],
                "summary": draft["summary"],
            }
        else:
            query = payload["query"]
            data = {
                "answer": f"FAKE: {query}",
                "summary": query[:160],
                "claims": [],
                "uncertainties": [],
            }
        return GenerationResult(data=data, usage={"input_tokens": 10, "output_tokens": 10, "total_tokens": 20})
