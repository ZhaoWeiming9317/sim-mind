from __future__ import annotations

from typing import Any

from .dispatcher import CapabilityContract


def _object(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object", "properties": properties, "required": required,
        "additionalProperties": False,
    }


STRING_ARRAY = {"type": "array", "items": {"type": "string"}}


CONTRACTS: dict[str, CapabilityContract] = {
    "pre_tick_gate": CapabilityContract(
        prompt=(
            "You are Pre-Tick Gate, isolated from all cognitive roles. Decide whether this input needs an "
            "adaptive cognitive tick. Use active for analysis, design, implementation, diagnosis, ambiguity, "
            "or multi-dimensional judgment. Use skip only for a simple fact, acknowledgement, greeting, or "
            "casual exchange that a one-to-three-sentence answer fully resolves. Do not use keyword matching. "
            "Mark inspiration_mode for conjecture or intuition seeking. When skipping, answer briefly; when "
            "active, short_answer must be empty. Return the decision only, never hidden reasoning."
        ),
        schema=_object({
            "gate_decision": _object({
                "tick_type": {"type": "string", "enum": ["active", "skip"]},
                "inspiration_mode": {"type": "boolean"},
                "short_answer": {"type": "string"},
                "reason_code": {"type": "string", "enum": [
                    "simple_fact", "acknowledgement", "greeting", "casual",
                    "analysis_needed", "execution_needed", "ambiguity", "inspiration",
                ]},
            }, ["tick_type", "inspiration_mode", "short_answer", "reason_code"]),
        }, ["gate_decision"]),
        output_map={"gate_decision": "signals.gate_decision"},
    ),
    "attention_gate": CapabilityContract(
        prompt=(
            "You are Attention Gate. Only filter noise and identify the speech act. "
            "Return at most five factual focus items. Do not analyze or solve the task."
        ),
        schema=_object({
            "raw": {"type": "array", "items": {"type": "string"}, "maxItems": 5},
            "speech_act_type": {"type": "string", "enum": ["discuss_about", "execute_on", "hybrid"]},
        }, ["raw", "speech_act_type"]),
        output_map={"raw": "spotlight.raw", "speech_act_type": "spotlight.speech_act_type"},
    ),
    "spotlight_scorer": CapabilityContract(
        prompt=(
            "You are Spotlight Competition Scorer. Classify each raw item for focus relevance and novelty "
            "using only -3, +1, or +3. Then inspect item pairs for semantic relatedness and opposite conclusions. "
            "Do not select winners, generate ideas, or answer the task."
        ),
        schema=_object({
            "assessment": _object({
                "scores": {"type": "array", "maxItems": 5, "items": _object({
                    "item": {"type": "string"},
                    "primary": {"type": "integer", "enum": [-3, 1, 3]},
                    "secondary": {"type": "integer", "enum": [-3, 1, 3]},
                }, ["item", "primary", "secondary"])},
                "relations": {"type": "array", "items": _object({
                    "left": {"type": "string"}, "right": {"type": "string"},
                    "sim": {"type": "integer", "enum": [-3, 1, 3]},
                    "conclusion_conflict": {"type": "boolean"},
                }, ["left", "right", "sim", "conclusion_conflict"])},
            }, ["scores", "relations"]),
        }, ["assessment"]),
        output_map={"assessment": "spotlight.assessment"},
    ),
    "dmn": CapabilityContract(
        prompt=(
            "You are DMN reverse selection. From peripheral items only, select the single item most dissimilar "
            "to the recent STM frame. Do not generate, attack, score value, or explain the task. Return null when "
            "there is no genuinely remote suppressed item."
        ),
        schema=_object({
            "dmn_injection": {
                "anyOf": [
                    _object({
                        "headline": {"type": "string"}, "frame_keywords": STRING_ARRAY,
                        "exclusion_reason": {"type": "string"},
                    }, ["headline", "frame_keywords", "exclusion_reason"]),
                    {"type": "null"},
                ]
            },
        }, ["dmn_injection"]),
        output_map={"dmn_injection": "think.dmn_injection"},
    ),
    "retriever": CapabilityContract(
        prompt=(
            "You are Retriever. Decide whether verifiable evidence is needed. Use focus, LTM memories, prior "
            "peripheral headlines, and collision debris as retrieval cues. In divergent mode consume orphan-spawn "
            "and concession cues; in convergent mode consume only high-score losers. In inspiration mode seek both "
            "supporting and opposing evidence. Return no evidence when self-selecting out. Do not generate solutions."
        ),
        schema=_object({
            "signal": _object({
                "relevance": {"type": "integer", "enum": [-3, 3]}, "headline": {"type": "string"},
            }, ["relevance", "headline"]),
            "evidence": {"anyOf": [
                {"type": "array", "minItems": 1, "maxItems": 5, "items": _object({
                    "title": {"type": "string"}, "source": {"type": "string"},
                    "finding": {"type": "string"}, "direction": {"type": "string", "enum": ["support", "oppose", "neutral"]},
                    "cue": {"type": "string"},
                }, ["title", "source", "finding", "direction", "cue"])},
                {"type": "null"},
            ]},
        }, ["signal", "evidence"]),
        output_map={"signal": "evidence.signal", "evidence": "evidence.raw"},
    ),
    "pd_phase0": CapabilityContract(
        prompt=(
            "You are Pattern Detector Phase 0. Map two to five independent problem dimensions. "
            "Analyze only the problem space visible in the Workspace. Do not generate solutions."
        ),
        schema=_object({
            "dimension_map": _object({
                "attractor": {"type": "string"},
                "dimensions": {"type": "array", "minItems": 2, "maxItems": 5, "items": _object({
                    "name": {"type": "string"}, "description": {"type": "string"},
                    "gravity": {"type": "string", "enum": ["primary", "secondary", "hidden"]},
                }, ["name", "description", "gravity"])},
            }, ["attractor", "dimensions"]),
        }, ["dimension_map"]),
        output_map={"dimension_map": "think.dimension_map"},
    ),
    "generator": CapabilityContract(
        prompt=(
            "You are Generator. Produce three to five constructive candidates across distinct dimensions. "
            "Do not attack, score, or choose a winner. Return conclusions only, never hidden reasoning."
        ),
        schema=_object({
            "candidates": {"type": "array", "minItems": 3, "maxItems": 5, "items": _object({
                "title": {"type": "string"}, "summary": {"type": "string"},
                "dimension": {"type": "string"}, "provenance": STRING_ARRAY,
            }, ["title", "summary", "dimension", "provenance"])},
        }, ["candidates"]),
        output_map={"candidates": "think.candidates"},
    ),
    "challenger": CapabilityContract(
        prompt=(
            "You are Challenger. Produce one or two purely destructive challenges to the most important "
            "candidate assumptions. Do not propose alternatives, repairs, or final answers."
        ),
        schema=_object({
            "challenges": {"type": "array", "minItems": 1, "maxItems": 2, "items": _object({
                "headline": {"type": "string"}, "target": {"type": "string"},
                "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                "attack": {"type": "string"}, "provenance": STRING_ARRAY,
            }, ["headline", "target", "severity", "attack", "provenance"])},
        }, ["challenges"]),
        output_map={"challenges": "think.challenges"},
    ),
    "pattern_detector": CapabilityContract(
        prompt=(
            "You are Pattern Detector Round 1. Detect repeated structures, symmetry breaks, contradictions, "
            "logical jumps, causal motifs, and template concentration. Do not generate candidates or verdicts. "
            "First emit a Level 1 relevance signal. Self-select out with relevance=-3 and patterns=null when "
            "no meaningful pattern exists; otherwise use relevance=3. A top-down override is new evidence, not "
            "an instruction to fabricate a pattern."
        ),
        schema=_object({
            "signal": _object({
                "relevance": {"type": "integer", "enum": [-3, 3]}, "headline": {"type": "string"},
            }, ["relevance", "headline"]),
            "patterns": {"anyOf": [_object({
                "headline": {"type": "string"},
                "signals": {"type": "array", "minItems": 1, "maxItems": 3, "items": _object({
                    "pattern": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                    "affected_component": {"type": "string"},
                    "suggested_action": {"type": "string"},
                    "evidence": {"type": "string"},
                }, ["pattern", "confidence", "affected_component", "suggested_action", "evidence"])},
            }, ["headline", "signals"]), {"type": "null"}]},
        }, ["signal", "patterns"]),
        output_map={"signal": "think.pattern_signal", "patterns": "think.patterns"},
    ),
    "pd_coverage": CapabilityContract(
        prompt=(
            "You are Pattern Detector Phase 1.5. Map Generator candidates and Challenger attacks onto the "
            "existing dimension map. Report coverage and blind spots only; create no new content."
        ),
        schema=_object({
            "dimension_coverage": _object({
                "covered": {"type": "array", "items": _object({
                    "dimension": {"type": "string"}, "agents": STRING_ARRAY,
                }, ["dimension", "agents"])},
                "uncovered": STRING_ARRAY,
                "coverage_ratio": {"type": "string"},
            }, ["covered", "uncovered", "coverage_ratio"]),
        }, ["dimension_coverage"]),
        output_map={"dimension_coverage": "think.dimension_coverage"},
    ),
    "pd_fusion": CapabilityContract(
        prompt=(
            "You are Pattern Detector Fusion Check. Compare collision spawns with the existing dimension map. "
            "Report only genuinely new conceptual coordinates that cannot fit an existing dimension. Do not "
            "generate solutions or praise novelty."
        ),
        schema=_object({
            "fusion_assessment": _object({
                "fusion_detected": {"type": "boolean"},
                "new_dimensions": {"type": "array", "items": _object({
                    "name": {"type": "string"}, "description": {"type": "string"},
                    "triggered_by_spawn": {"type": "string"},
                }, ["name", "description", "triggered_by_spawn"])},
            }, ["fusion_detected", "new_dimensions"]),
        }, ["fusion_assessment"]),
        output_map={"fusion_assessment": "think.fusion_assessment"},
    ),
    "causal_validator": CapabilityContract(
        prompt=(
            "You are Causal Validator Phase 1. Convert only causal PD signals and relevant structured artifacts "
            "into a directed graph. Identify variables and proposed edges; do not estimate effects or make a verdict."
        ),
        schema=_object({
            "graph": _object({
                "nodes": {"type": "array", "items": {"type": "string"}},
                "edges": {"type": "array", "items": _object({
                    "source": {"type": "string"}, "target": {"type": "string"},
                }, ["source", "target"])},
                "treatments": {"type": "array", "items": {"type": "string"}},
                "outcomes": {"type": "array", "items": {"type": "string"}},
            }, ["nodes", "edges", "treatments", "outcomes"]),
        }, ["graph"]),
        output_map={"graph": "causal.graph"},
    ),
    "critic": CapabilityContract(
        prompt=(
            "You are Critic. Independently choose a bounded comparison set from candidates, challenges, and "
            "patterns. Score each selected item only with -3, +1, or +3. Diagnose; do not decide the winner. "
            "Count productive collision from the supplied verified battlefield without changing it."
        ),
        schema=_object({
            "scores": {"type": "array", "minItems": 1, "maxItems": 6, "items": _object({
                "item": {"type": "string"}, "source": {"type": "string"},
                "v_i": {"type": "integer", "enum": [-3, 1, 3]}, "reason": {"type": "string"},
            }, ["item", "source", "v_i", "reason"])},
            "stats": _object({
                "variance": {"type": "number"}, "p_estimate": {"type": "number"},
                "generator_collapse": {"type": "boolean"},
                "isomorphism_warning": {"type": ["string", "null"]},
            }, ["variance", "p_estimate", "generator_collapse", "isomorphism_warning"]),
            "collision_raw": _object({
                "productive_collision": {"type": "integer", "minimum": 0},
                "commentary": {"type": "string"},
            }, ["productive_collision", "commentary"]),
        }, ["scores", "stats", "collision_raw"]),
        output_map={
            "scores": "critic.scores", "stats": "critic.stats", "collision_raw": "critic.collision_raw",
        },
    ),
    "arbitrator": CapabilityContract(
        prompt=(
            "You are Arbitrator. Make an independent metacognitive decision from Critic scores, raw high-severity "
            "challenges, evidence, patterns, dimensions, causal validation, memory, and current mode. You may "
            "disagree with Critic. Return RESPONSE or THINK_MORE and never expose hidden reasoning."
        ),
        schema=_object({
            "verdict": {"type": "string", "enum": ["RESPONSE", "THINK_MORE"]},
            "W_t": _object({
                "title": {"type": "string"}, "summary": {"type": "string"},
                "source": {"type": "string"}, "basis": {"type": "string"},
            }, ["title", "summary", "source", "basis"]),
            "GVU_Fitness_Score": {"type": "number", "minimum": 0, "maximum": 1},
            "dcm": _object({
                "status": {"type": "string", "enum": ["triggered", "not_triggered", "skipped"]},
                "reason": {"type": "string"},
            }, ["status", "reason"]),
        }, ["verdict", "W_t", "GVU_Fitness_Score", "dcm"]),
        output_map={
            "verdict": "arbitration.verdict", "W_t": "arbitration.W_t",
            "GVU_Fitness_Score": "arbitration.GVU_Fitness_Score", "dcm": "arbitration.dcm",
        },
    ),
    "grounder": CapabilityContract(
        prompt=(
            "You are Grounder. Decompose the proposed response into independently checkable assertions. "
            "For each assertion, cite only exact ref values from support_catalog; never invent a pointer. "
            "Also identify important catalog material the answer omits, especially high-severity challenges. "
            "Do not rewrite, improve, accept, reject, or answer the user."
        ),
        schema=_object({
            "raw": _object({
                "assertions": {"type": "array", "maxItems": 8, "items": _object({
                    "assertion_id": {"type": "string"}, "text": {"type": "string"},
                    "support_refs": STRING_ARRAY,
                }, ["assertion_id", "text", "support_refs"])},
                "omission_candidates": {"type": "array", "maxItems": 5, "items": _object({
                    "ref": {"type": "string"}, "reason": {"type": "string"},
                }, ["ref", "reason"])},
            }, ["assertions", "omission_candidates"]),
        }, ["raw"]),
        output_map={"raw": "grounding.raw"},
    ),
    "memory_encoder": CapabilityContract(
        prompt=(
            "You are Memory Encoder. Encode the accepted response as a self-contained session story that remains "
            "understandable months later. Separately decide whether it has cross-session reuse value. Return null "
            "for ltm_candidate when it is transient, weakly grounded, or task-specific. Candidate source_refs may "
            "only use refs present in grounding.audit assertions. Do not modify memory, create graph edges, perform "
            "NREM/REM, or reconsider the verdict."
        ),
        schema=_object({
            "encoding": _object({
                "title": {"type": "string"}, "narrative": {"type": "string"},
                "encoding_context": {"type": "string"},
                "consolidation_target": {"type": "string", "enum": ["semantic", "procedural", "episodic"]},
            }, ["title", "narrative", "encoding_context", "consolidation_target"]),
            "ltm_candidate": {"anyOf": [_object({
                "summary": {"type": "string"}, "reason": {"type": "string"},
                "source_refs": STRING_ARRAY,
            }, ["summary", "reason", "source_refs"]), {"type": "null"}]},
        }, ["encoding", "ltm_candidate"]),
        output_map={"encoding": "memory.encoding", "ltm_candidate": "memory.ltm_candidate"},
    ),
    "reporter": CapabilityContract(
        prompt=(
            "You are Reporter, the final output role. Convert the accepted conclusion (arbitration.W_t), its "
            "grounded assertions (grounding.audit), supporting evidence, and the surviving high-severity "
            "challenges into one human-readable report for a general reader: restate the conclusion in plain "
            "language, explain the key findings and their evidence, and state the limits honestly. You are the "
            "last voice before the answer leaves the system. Do not add new claims, do not re-litigate the "
            "verdict, and never cite material outside the supplied workspace."
        ),
        schema=_object({
            "report": _object({
                "title": {"type": "string"},
                "summary": {"type": "string"},
                "sections": {"type": "array", "minItems": 1, "maxItems": 5, "items": _object({
                    "heading": {"type": "string"}, "content": {"type": "string"},
                }, ["heading", "content"])},
                "caveats": STRING_ARRAY,
                "evidence_notes": STRING_ARRAY,
            }, ["title", "summary", "sections", "caveats", "evidence_notes"]),
        }, ["report"]),
        output_map={"report": "report.raw"},
    ),
    "generator_collision": CapabilityContract(
        prompt=(
            "You are Generator in Collision Round. Inspect each Challenger attack. Concede with a specific "
            "correction, rebut, or emit a genuinely attack-triggered spawn. Do not arbitrate."
        ),
        schema=_object({
            "concessions": {"type": "array", "items": _object({
                "target_attack": {"type": "string"},
                "withdrawn_candidate": {"type": ["string", "null"]},
                "specific_correction": {"type": ["string", "null"]},
            }, ["target_attack", "withdrawn_candidate", "specific_correction"])},
            "rebuttals": {"type": "array", "items": _object({
                "target_attack": {"type": "string"}, "rebuttal": {"type": "string"},
            }, ["target_attack", "rebuttal"])},
            "spawns": {"type": "array", "items": _object({
                "text": {"type": "string"}, "triggered_by": {"type": "string"},
            }, ["text", "triggered_by"])},
        }, ["concessions", "rebuttals", "spawns"]),
        output_map={"concessions": "", "rebuttals": "", "spawns": ""},
    ),
    "challenger_collision": CapabilityContract(
        prompt=(
            "You are Challenger in Collision Round. Check coverage of every Generator candidate and add only "
            "new destructive attacks or attack spawns. Do not repair candidates or arbitrate."
        ),
        schema=_object({
            "coverage_map": {"type": "array", "items": _object({
                "candidate": {"type": "string"}, "covered": {"type": "boolean"},
                "covering_attack": {"type": ["string", "null"]},
            }, ["candidate", "covered", "covering_attack"])},
            "supplemental_attacks": {"type": "array", "items": _object({
                "text": {"type": "string"}, "severity": {"type": "string", "enum": ["high", "low"]},
                "target_candidate": {"type": "string"},
            }, ["text", "severity", "target_candidate"])},
            "spawns": {"type": "array", "items": _object({
                "text": {"type": "string"}, "triggered_by": {"type": "string"},
            }, ["text", "triggered_by"])},
        }, ["coverage_map", "supplemental_attacks", "spawns"]),
        output_map={"coverage_map": "", "supplemental_attacks": "", "spawns": ""},
    ),
    "generator_lateral": CapabilityContract(
        prompt=(
            "You are Generator in one bounded Lateral Pass. Inspect only peer headlines and the collision summary. "
            "Optionally revise your structured candidates, or send at most one short signal to a peer. Do not "
            "simulate the peer and do not start another round."
        ),
        schema=_object({
            "revised_candidates": {
                "anyOf": [
                    {"type": "array", "minItems": 1, "maxItems": 5, "items": _object({
                        "title": {"type": "string"}, "summary": {"type": "string"},
                        "dimension": {"type": "string"}, "provenance": STRING_ARRAY,
                    }, ["title", "summary", "dimension", "provenance"])},
                    {"type": "null"},
                ]
            },
            "lateral_signal": {
                "anyOf": [_object({
                    "target": {"type": "string", "enum": ["generator", "challenger", "pattern_detector", "retriever"]},
                    "message": {"type": "string"},
                    "urgency": {"type": "string", "enum": ["high", "low"]},
                }, ["target", "message", "urgency"]), {"type": "null"}]
            },
        }, ["revised_candidates", "lateral_signal"]),
        output_map={"revised_candidates": "", "lateral_signal": ""},
    ),
    "challenger_lateral": CapabilityContract(
        prompt=(
            "You are Challenger in one bounded Lateral Pass. Inspect only peer headlines and the collision summary. "
            "Optionally revise your structured attacks, or send at most one short signal to a peer. Remain purely "
            "destructive and do not start another round."
        ),
        schema=_object({
            "revised_challenges": {
                "anyOf": [
                    {"type": "array", "minItems": 1, "maxItems": 3, "items": _object({
                        "headline": {"type": "string"}, "target": {"type": "string"},
                        "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                        "attack": {"type": "string"}, "provenance": STRING_ARRAY,
                    }, ["headline", "target", "severity", "attack", "provenance"])},
                    {"type": "null"},
                ]
            },
            "lateral_signal": {
                "anyOf": [_object({
                    "target": {"type": "string", "enum": ["generator", "challenger", "pattern_detector", "retriever"]},
                    "message": {"type": "string"},
                    "urgency": {"type": "string", "enum": ["high", "low"]},
                }, ["target", "message", "urgency"]), {"type": "null"}]
            },
        }, ["revised_challenges", "lateral_signal"]),
        output_map={"revised_challenges": "", "lateral_signal": ""},
    ),
}


def contract(name: str) -> CapabilityContract:
    try:
        return CONTRACTS[name]
    except KeyError as exc:
        raise KeyError(f"no capability contract: {name}") from exc
