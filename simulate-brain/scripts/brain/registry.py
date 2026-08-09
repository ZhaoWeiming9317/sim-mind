from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Pool(str, Enum):
    CORE = "core"
    DYNAMIC = "dynamic"
    CHAIN = "chain"
    CONDITIONAL = "conditional"
    PRE_BROADCAST = "pre_broadcast"


@dataclass(frozen=True)
class Capability:
    name: str
    phase: str
    pool: Pool
    reads: tuple[str, ...]
    writes: tuple[str, ...]
    trigger: str


CAPABILITIES: dict[str, Capability] = {
    "pre_tick_gate": Capability(
        "pre_tick_gate", "pre_tick", Pool.PRE_BROADCAST,
        ("input.user_query", "state.core_self", "state.entropy", "state.stm"),
        ("signals.gate_decision",), "every_input",
    ),
    "attention_gate": Capability(
        "attention_gate", "spotlight", Pool.CORE,
        ("input.*", "state.core_self", "state.entropy", "state.stm", "state.reentrant_coalitions"),
        ("spotlight.raw", "spotlight.speech_act_type", "meta.comparison_set"), "active",
    ),
    "spotlight_scorer": Capability(
        "spotlight_scorer", "spotlight_competition", Pool.PRE_BROADCAST,
        ("spotlight.raw", "state.core_self", "state.stm", "state.entropy"),
        ("spotlight.assessment",), "active",
    ),
    "intent_drift": Capability(
        "intent_drift", "post_spotlight", Pool.CONDITIONAL,
        ("spotlight.selected", "state.core_self", "state.stm"),
        ("drift.focus_coherence", "drift.focus_drift", "drift.verdict", "drift.signal", "drift.brief"),
        "prior_focus+multiple_selected",
    ),
    "dmn": Capability(
        "dmn", "pre_think", Pool.CONDITIONAL,
        ("state.stm", "spotlight.peripheral"), ("think.dmn_injection",), "mode=convergent",
    ),
    "retriever": Capability(
        "retriever", "retrieve", Pool.DYNAMIC,
        ("spotlight.selected", "ltm.memories", "signals.inspiration_mode", "state.entropy",
         "state.competition_log", "state.collision_debris", "state.prev_lateral_edges",
         "state.activation_history"),
        ("evidence.signal", "evidence.raw"), "broadcast+self_select",
    ),
    "evidence_scorer": Capability(
        "evidence_scorer", "evidence_gate", Pool.PRE_BROADCAST,
        ("evidence.raw", "spotlight.selected", "state.core_self", "state.stm"),
        ("evidence.assessment",), "retriever_active",
    ),
    "pd_phase0": Capability(
        "pd_phase0", "pre_broadcast", Pool.PRE_BROADCAST,
        ("spotlight.selected", "state.core_self"), ("think.dimension_map",), "active",
    ),
    "generator": Capability(
        "generator", "broadcast", Pool.CORE,
        ("spotlight.selected", "spotlight.raw", "spotlight.peripheral", "spotlight.collision_pair",
         "evidence.selected", "evidence.collision_pair", "ltm.topological", "think.re_entry_signal",
         "think.dmn_injection", "think.dimension_map", "meta.comparison_set", "state.core_self",
         "state.entropy", "state.competition_log", "state.prev_lateral_edges",
         "spotlight.speech_act_type"),
        ("think.generator_signal", "think.candidates"), "active+self_select",
    ),
    "challenger": Capability(
        "challenger", "broadcast", Pool.CORE,
        ("think.candidates", "spotlight.selected", "spotlight.peripheral", "spotlight.collision_pair",
         "evidence.selected", "evidence.peripheral", "ltm.topological", "state.grounding_unverified",
         "state.core_self", "state.entropy", "state.prev_lateral_edges"),
        ("think.challenger_signal", "think.challenges"), "active+self_select",
    ),
    "pattern_detector": Capability(
        "pattern_detector", "broadcast", Pool.DYNAMIC,
        ("spotlight.selected", "spotlight.peripheral", "spotlight.collision_pair", "evidence.selected",
         "state.core_self", "state.entropy", "state.stm", "state.prev_lateral_edges",
         "state.activation_history"),
        ("think.pattern_signal", "think.patterns"), "broadcast+self_select",
    ),
    "pd_coverage": Capability(
        "pd_coverage", "post_broadcast", Pool.PRE_BROADCAST,
        ("think.dimension_map", "think.candidates", "think.challenges"),
        ("think.dimension_coverage",), "dimension_map+generator",
    ),
    "pd_fusion": Capability(
        "pd_fusion", "post_collision", Pool.PRE_BROADCAST,
        ("think.dimension_map", "think.collision_log"), ("think.fusion_assessment",), "collision_spawns",
    ),
    "causal_validator": Capability(
        "causal_validator", "causal", Pool.CHAIN,
        ("think.candidates", "think.challenges", "think.patterns", "state.core_self", "state.stm",
         "state.entropy"), ("causal.graph",), "pd_causal_signal",
    ),
    "critic": Capability(
        "critic", "convergent", Pool.CORE,
        ("think.candidates", "think.challenges", "think.patterns", "think.collision_log",
         "spotlight.selected", "spotlight.peripheral", "evidence.selected", "evidence.peripheral",
         "drift.signal", "causal.validation", "meta.comparison_set", "state.core_self", "state.entropy"),
        ("critic.scores", "critic.stats", "critic.collision_raw"), "active",
    ),
    "arbitrator": Capability(
        "arbitrator", "arbitrate", Pool.CORE,
        ("critic.scores", "think.challenges", "evidence.selected", "ltm.memories", "think.patterns",
         "think.structural_bypass", "arbitration.entropy_result", "causal.validation",
         "think.dimension_map", "think.dimension_coverage", "state.core_self", "state.entropy", "state.stm"),
        ("arbitration.verdict", "arbitration.W_t", "arbitration.GVU_Fitness_Score",
         "arbitration.dcm", "arbitration.unresolved_tension"),
        "active",
    ),
    "grounder": Capability(
        "grounder", "post_arbitration", Pool.CHAIN,
        ("input.user_query", "arbitration.W_t", "grounding.support_catalog"),
        ("grounding.raw",), "verdict=RESPONSE",
    ),
    "memory_encoder": Capability(
        "memory_encoder", "post_response", Pool.CHAIN,
        ("input.user_query", "arbitration.W_t", "arbitration.GVU_Fitness_Score",
         "evidence.selected", "grounding.audit", "think.collision_log", "state.entropy", "state.stm"),
        ("memory.encoding", "memory.ltm_candidate", "memory.belief_revision"), "verdict=RESPONSE",
    ),
    "reporter": Capability(
        "reporter", "post_response", Pool.CHAIN,
        ("input.user_query", "arbitration.W_t", "arbitration.GVU_Fitness_Score",
         "evidence.selected", "grounding.audit", "think.candidates", "think.challenges",
         "drift.verdict", "drift.brief"),
        ("report.raw",), "verdict=RESPONSE",
    ),
}


def capability(name: str) -> Capability:
    try:
        return CAPABILITIES[name]
    except KeyError as exc:
        raise KeyError(f"unknown capability: {name}") from exc


def capabilities_for_phase(phase: str) -> tuple[Capability, ...]:
    return tuple(item for item in CAPABILITIES.values() if item.phase == phase)


def latent_write_warnings() -> list[str]:
    """Find outputs with no downstream reader; these are missing information edges."""
    reads = {path for item in CAPABILITIES.values() for path in item.reads}
    warnings = []
    for item in CAPABILITIES.values():
        for path in item.writes:
            namespace = path.split(".", 1)[0] + ".*"
            if path not in reads and namespace not in reads:
                warnings.append(f"{item.name}:{path}")
    return warnings
