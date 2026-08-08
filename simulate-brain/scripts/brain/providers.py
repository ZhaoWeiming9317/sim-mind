from __future__ import annotations

import json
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
            data = {"raw": raw[:5], "speech_act_type": "discuss_about"}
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
        elif kind == "pd_phase0":
            data = {"dimension_map": {"attractor": "structure", "dimensions": [
                {"name": "structure", "description": "component relations", "gravity": "primary"},
                {"name": "boundary", "description": "failure conditions", "gravity": "hidden"},
            ]}}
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
                "title": item.get("summary", "memory"), "source": "LTM",
                "finding": item.get("summary", ""), "direction": "neutral",
                "cue": cues[0] if cues else "focus",
            } for item in memories[:5]]
            relevance = 3 if evidence else -3
            data = {
                "signal": {"relevance": relevance, "headline": "directed evidence" if relevance == 3 else "no retrieval target"},
                "evidence": evidence if relevance == 3 else None,
            }
        elif kind in {"generator", "generator_reentry"}:
            data = {"candidates": [
                {"title": "typed workspace", "summary": "isolate context by schema", "dimension": "structure", "provenance": ["spotlight"]},
                {"title": "dynamic activation", "summary": "activate capability on demand", "dimension": "cost", "provenance": ["dimension_map"]},
                {"title": "topology probe", "summary": "inject remote graph neighbor", "dimension": "boundary", "provenance": ["ltm.topological"]},
            ]}
        elif kind in {"challenger", "challenger_reentry"}:
            candidates = workspace.get("think", {}).get("candidates", [])
            target = candidates[0]["title"] if candidates else "missing candidate"
            heartbeat = payload.get("phase_input", {}).get("heartbeat_instruction")
            data = {"challenges": [{
                "headline": "heartbeat premise attack" if heartbeat else "schema may overconstrain",
                "target": target, "severity": "high",
                "attack": "[heartbeat] hidden boundary may fail" if heartbeat else "fixed schemas can suppress novelty",
                "provenance": ["heartbeat"] if heartbeat else ["candidate"],
            }]}
        elif kind == "pattern_detector":
            top_down = payload.get("phase_input", {}).get("top_down_override")
            signals = ([{
                "pattern": "type_magnitude_conflation", "confidence": "medium",
                "affected_component": "arbitration", "suggested_action": "delay absolute commitment",
                "evidence": top_down,
            }, {
                "pattern": "collider_detection_natural_nodes", "confidence": "high",
                "affected_component": "novelty loss", "suggested_action": "validate converging causes",
                "evidence": top_down,
            }] if top_down else [])
            data = {
                "signal": {"relevance": 3 if signals else -3, "headline": "boundary tension"},
                "patterns": {"headline": "boundary tension", "signals": signals} if signals else None,
            }
        elif kind == "pd_coverage":
            data = {"dimension_coverage": {
                "covered": [{"dimension": "structure", "agents": ["Generator", "Challenger"]}],
                "uncovered": ["boundary"], "coverage_ratio": "1/2",
            }}
        elif kind == "pd_fusion":
            data = {"fusion_assessment": {
                "fusion_detected": True,
                "new_dimensions": [{
                    "name": "elastic-boundary", "description": "typed yet adaptive exchange",
                    "triggered_by_spawn": "elastic typed boundary",
                }],
            }}
        elif kind == "generator_collision":
            data = {"concessions": [], "rebuttals": [{
                "target_attack": "fixed schemas can suppress novelty",
                "rebuttal": "schemas constrain exchange, not private search",
            }], "spawns": [{
                "text": "elastic typed boundary", "triggered_by": "fixed schemas can suppress novelty",
            }]}
        elif kind == "challenger_collision":
            data = {"coverage_map": [], "supplemental_attacks": [], "spawns": []}
        elif kind == "generator_lateral":
            data = {"revised_candidates": None, "lateral_signal": {
                "target": "pattern_detector", "message": "inspect elastic boundary pattern", "urgency": "high",
            }}
        elif kind == "challenger_lateral":
            data = {"revised_challenges": None, "lateral_signal": None}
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


class OpenAIProvider:
    def __init__(self, model: str = "gpt-5-mini") -> None:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("install the openai package to use --provider openai") from exc
        self._client = OpenAI()
        self._model = model

    def generate(
        self, system: str, payload: dict[str, Any], schema: dict[str, Any] | None = None
    ) -> GenerationResult:
        if schema is None and payload.get("kind") == "review":
            schema = {
                "type": "object",
                "properties": {
                    "accepted": {"type": "boolean"},
                    "issues": {"type": "array", "items": {"type": "string"}},
                    "final_answer": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": ["accepted", "issues", "final_answer", "summary"],
                "additionalProperties": False,
            }
        elif schema is None:
            schema = {
                "type": "object",
                "properties": {
                    "answer": {"type": "string"},
                    "summary": {"type": "string"},
                    "claims": {"type": "array", "items": {"type": "string"}},
                    "uncertainties": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["answer", "summary", "claims", "uncertainties"],
                "additionalProperties": False,
            }
        response = self._client.responses.create(
            model=self._model,
            instructions=system,
            input=json.dumps(payload, ensure_ascii=False),
            text={"format": {
                "type": "json_schema", "name": f"brain_{payload.get('kind', 'draft')}",
                "strict": True, "schema": schema,
            }},
        )
        try:
            value = json.loads(response.output_text)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("model did not return a JSON object") from exc
        if not isinstance(value, dict):
            raise ValueError("model output must be a JSON object")
        usage = response.usage
        return GenerationResult(data=value, usage={
            "input_tokens": int(getattr(usage, "input_tokens", 0) or 0),
            "output_tokens": int(getattr(usage, "output_tokens", 0) or 0),
            "total_tokens": int(getattr(usage, "total_tokens", 0) or 0),
        })
