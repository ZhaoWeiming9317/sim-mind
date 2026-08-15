from __future__ import annotations

import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from agent_host import PendingModelJob

from .collision import merge_collision
from .collision_sources import (
    build_collision_anchors, build_post_broadcast_anchors,
    validate_anchor_participation, validate_anchor_responses,
    validate_collision_closure,
)
from .causal import apply_fusion, has_causal_signal, validate_graph
from .competition import apply_spotlight_competition
from .coverage import compute_dimension_coverage
from .contracts import contract
from .dispatcher import IsolatedDispatcher
from .evidence import gate_evidence
from .feedback import (
    apply_response_update, apply_think_more_update, default_session_state,
)
from .grounding import audit_grounding, build_support_catalog
from .gating import HEARTBEAT_INSTRUCTION, apply_skip_update, heartbeat_active
from .dynamic import validate_intent_drift, validate_self_selection
from .bridge import prepare_ltm_candidate, sleep_input, story_entry
from .lifecycle import LifecycleState, advance_lifecycle
from .lateral import lateral_trigger_reasons, reactivation_targets, select_signals
from .providers import ModelProvider
from .registry import capabilities_for_phase
from .reentry import critic_reentry_decision, reentry_inputs
from .reporting import format_report
from .store import BrainStore
from .topology import (
    CognitiveEdge, CognitiveEffectLog, MemoryConstellation, collision_material,
    validate_topological_participation,
)
from .workspace import Workspace


@dataclass
class AdaptiveResult:
    status: str
    verdict: str | None
    final: str | None
    workspace: dict[str, Any]
    cognitive_effects: list[dict[str, Any]]
    model_calls: int
    report: str | None = None
    usage: dict[str, int] = field(default_factory=lambda: {
        "input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
    })
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AdaptiveEngine:
    """One isolated cognitive tick. It dispatches but performs no semantic reasoning."""

    def __init__(
        self, provider: ModelProvider, constellation: MemoryConstellation | None = None,
        store: BrainStore | None = None,
    ) -> None:
        self.provider = provider
        self.constellation = constellation
        self.store = store

    def run(
        self,
        query: str,
        session_id: str = "default",
        lifecycle: LifecycleState | None = None,
        memory_seed_ids: list[str] | None = None,
        max_model_calls: int = 26,
    ) -> AdaptiveResult:
        workspace = Workspace()
        topology = CognitiveEffectLog()
        dispatcher = IsolatedDispatcher(self.provider, topology)
        persisted = self.store.load_adaptive_session(session_id) if self.store else None
        session_state = persisted or default_session_state()
        stored_entropy = session_state["entropy"]
        state = lifecycle or LifecycleState(
            stored_entropy["current_mode"], stored_entropy["collision_fsm_state"],
            int(stored_entropy["convergent_streak"]),
        )
        fragmentation_report = self.store.latest_fragmentation_report() if self.store else None
        fragmentation_override = bool(
            fragmentation_report and fragmentation_report.get("status") == "severely_fragmented"
        )
        if fragmentation_override:
            state = LifecycleState("divergent", state.fsm, 0)
        tick = int(session_state.get("tick", 0)) + 1
        calls = 0
        usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}

        def spend(value: dict[str, int]) -> None:
            nonlocal calls
            calls += 1
            if calls > max_model_calls:
                raise RuntimeError("adaptive model-call budget exceeded")
            for key in usage:
                usage[key] += int(value.get(key, 0))

        def refreshed_coverage() -> dict[str, Any]:
            previous = workspace.read("think.dimension_coverage", {}) or {}
            current = compute_dimension_coverage(
                workspace.read("think.dimension_map", {}),
                workspace.read("think.candidates", []) or [],
                workspace.read("think.challenges", []) or [],
            )
            for key in ("fusion_detected", "new_dimensions"):
                if key in previous:
                    current[key] = previous[key]
            return current

        try:
            workspace.write("input.user_query", query)
            workspace.write("state.session_id", session_id)
            workspace.write("state.tick", tick)
            workspace.write("state.core_self", session_state.get("core_self", {"focus": query, "constraints": []}))
            workspace.write("state.entropy", {
                "current_mode": state.mode, "collision_fsm_state": state.fsm,
                "convergent_streak": state.convergent_streak,
            })
            memory = session_state["working_memory"]
            workspace.write("state.stm", memory.get("stm", []))
            workspace.write("state.reentrant_coalitions", memory.get("reentrant_coalitions", []))
            workspace.write("state.competition_log", memory.get("competition_log", []))
            workspace.write("state.collision_debris", memory.get("collision_debris", []))
            workspace.write("state.prev_lateral_edges", memory.get("prev_lateral_edges", []))
            workspace.write("state.grounding_unverified", memory.get("grounding_unverified", []))
            workspace.write("state.activation_history", memory.get("activation_history", []))
            workspace.write("signals.fragmentation_report", fragmentation_report)
            workspace.write("signals.fragmentation_override", fragmentation_override)
            spend(dispatcher.execute("pre_tick_gate", contract("pre_tick_gate"), workspace, tick=tick))
            gate = workspace.read("signals.gate_decision", {})
            tick_type = gate.get("tick_type", "active")
            workspace.write("signals.tick_type", tick_type)
            workspace.write("signals.inspiration_mode", bool(gate.get("inspiration_mode", False)))
            if tick_type == "skip":
                workspace.write("signals.activation_vector", [1, 0, 0, 0, 0, 0, 0, 0, 0])
                workspace.write("grounding.audit", {
                    "assertions": [], "omissions": [], "unverified": [], "all_verified": False,
                })
                if self.store:
                    updated = apply_skip_update(session_state, tick)
                    self.store.save_adaptive_session(session_id, updated)
                return AdaptiveResult(
                    "completed", "RESPONSE", gate.get("short_answer", ""), workspace.snapshot(),
                    topology.export(), calls, usage=usage,
                )

            spend(dispatcher.execute("attention_gate", contract("attention_gate"), workspace, tick=tick))
            spend(dispatcher.execute("spotlight_scorer", contract("spotlight_scorer"), workspace, tick=tick))
            competition = apply_spotlight_competition(
                workspace.read("spotlight.assessment", {}), state.mode
            )
            workspace.write("spotlight.selected", competition.selected)
            workspace.write("spotlight.peripheral", competition.peripheral)
            workspace.write("spotlight.collision_pair", competition.collision_pair)
            workspace.write("spotlight.competition_log", competition.log)

            prior_focus = workspace.read("state.core_self.focus", "")
            if prior_focus and len(competition.selected) >= 2:
                spend(dispatcher.execute("intent_drift", contract("intent_drift"), workspace, tick=tick))
                drift_verdict = validate_intent_drift(workspace.read("drift.*", {}))
                if drift_verdict == "ask-to-clarify":
                    workspace.write("signals.activation_vector", [1, 0, 0, 0, 0, 0, 0, 0, 0])
                    if self.store:
                        self.store.save_adaptive_session(
                            session_id, apply_skip_update(session_state, tick),
                        )
                    return AdaptiveResult(
                        "completed", "CLARIFY", workspace.read("drift.brief"),
                        workspace.snapshot(), topology.export(), calls, usage=usage,
                    )
            else:
                workspace.write("drift.focus_coherence", 3)
                workspace.write("drift.focus_drift", -3)
                workspace.write("drift.verdict", "auto-converge")
                workspace.write("drift.signal", None)
                workspace.write("drift.brief", "")

            constellation = self.constellation or (self.store.load_constellation() if self.store else MemoryConstellation())
            seeds = memory_seed_ids if memory_seed_ids is not None else constellation.select_seed_ids(query)
            workspace.write("ltm.seed_ids", seeds)
            workspace.write("ltm.memories", constellation.seed_items(seeds))
            probes = constellation.expand(seeds, divergent=state.mode == "divergent")
            topological_items = constellation.as_workspace_items(probes)
            if fragmentation_override:
                topological_items.extend(constellation.diversity_probes(
                    seeds, [item["memory_id"] for item in topological_items], limit=1,
                ))
            workspace.write("ltm.topological", topological_items)
            workspace.write("ltm.collision_material", collision_material(topological_items))
            if self.store:
                self.store.record_constellation_access(
                    [*seeds, *(item["memory_id"] for item in topological_items)]
                )
            if state.mode == "convergent" and competition.peripheral:
                spend(dispatcher.execute("dmn", contract("dmn"), workspace, tick=tick))
            else:
                workspace.write("think.dmn_injection", None)

            spend(dispatcher.execute("retriever", contract("retriever"), workspace, tick=tick))
            retriever_active = validate_self_selection(
                workspace.read("evidence.signal", {}), workspace.read("evidence.raw"), "retriever",
            )
            if retriever_active:
                spend(dispatcher.execute("evidence_scorer", contract("evidence_scorer"), workspace, tick=tick))
                evidence_selected, evidence_peripheral, evidence_collision = gate_evidence(
                    workspace.read("evidence.raw") or [], workspace.read("evidence.assessment", []),
                    workspace.read("state.stm", []),
                )
            else:
                workspace.write("evidence.assessment", [])
                evidence_selected, evidence_peripheral, evidence_collision = [], [], None
            workspace.write("evidence.selected", evidence_selected)
            workspace.write("evidence.peripheral", evidence_peripheral)
            workspace.write("evidence.collision_pair", evidence_collision)

            spend(dispatcher.execute("pd_phase0", contract("pd_phase0"), workspace, tick=tick))
            heartbeat = heartbeat_active(workspace.read("state.competition_log", []))
            workspace.write("signals.heartbeat_active", heartbeat)
            collision_anchors = build_collision_anchors(
                workspace.read("think.frame_assessment", {}),
                workspace.read("spotlight.collision_pair"),
                workspace.read("evidence.collision_pair"),
                workspace.read("ltm.collision_material", {}),
                workspace.read("state.competition_log", []),
                workspace.read("state.grounding_unverified", []),
                workspace.read("state.reentrant_coalitions", []),
                heartbeat,
            )
            workspace.write("think.collision_anchors", collision_anchors)
            activation = {"retriever": retriever_active}
            for spec in capabilities_for_phase("broadcast"):
                extra = (
                    {"heartbeat_instruction": HEARTBEAT_INSTRUCTION}
                    if spec.name == "challenger" and heartbeat else None
                )
                spend(dispatcher.execute(spec.name, contract(spec.name), workspace, tick=tick, extra=extra))
                active = validate_self_selection(
                    workspace.read(spec.writes[0], {}), workspace.read(spec.writes[1]), spec.name,
                )
                if spec.name == "challenger" and heartbeat:
                    if not active:
                        spend(dispatcher.execute(
                            spec.name, contract(spec.name), workspace, tick=tick,
                            extra={"heartbeat_instruction": HEARTBEAT_INSTRUCTION, "forced_retry": True},
                        ))
                        active = validate_self_selection(
                            workspace.read(spec.writes[0], {}), workspace.read(spec.writes[1]), spec.name,
                        )
                activation[spec.name] = active
            generator_active = activation.get("generator", False)
            challenger_active = activation.get("challenger", False)
            pattern_active = activation.get("pattern_detector", False)
            structural_bypass = [
                {
                    "pattern": item.get("pattern", ""),
                    "affected_component": item.get("affected_component", ""),
                    "suggested_action": item.get("suggested_action", ""),
                    "source": "Pattern_Detector", "bypass_reason": "confidence=high",
                }
                for item in (workspace.read("think.patterns") or {}).get("signals", [])
                if item.get("confidence") == "high" and item.get("suggested_action")
            ]
            workspace.write("think.structural_bypass", structural_bypass)
            if generator_active:
                workspace.write("think.dimension_coverage", refreshed_coverage())
            else:
                workspace.write("think.dimension_coverage", None)

            candidates = workspace.read("think.candidates") or []
            challenges = workspace.read("think.challenges") or []
            post_anchors = build_post_broadcast_anchors(
                workspace.read("think.dimension_coverage"), workspace.read("think.patterns"),
            ) if candidates else []
            if post_anchors:
                completion, completion_usage = dispatcher.execute_transient(
                    "challenger", contract("challenger_anchor_completion"), workspace,
                    {"post_collision_anchors": post_anchors},
                    phase_kind="challenger_anchor_completion",
                )
                spend(completion_usage)
                challenges.extend(completion["challenges"])
                collision_anchors.extend(post_anchors)
                workspace.write("think.collision_anchors", collision_anchors)
            candidates, challenges = validate_topological_participation(
                topological_items, workspace.read("ltm.collision_material", {}),
                candidates, challenges,
                workspace.read("think.generator_signal.topology_rejections", []),
            )
            workspace.write("think.candidates", candidates)
            workspace.write("think.challenges", challenges)
            validate_anchor_participation(
                collision_anchors, candidates, challenges,
                workspace.read("think.generator_signal.topology_rejections", []),
            )
            if heartbeat and any(
                "heartbeat" in item.get("provenance", []) or "[heartbeat]" in item.get("attack", "")
                for item in challenges
            ):
                topology.add(CognitiveEdge("competition_log", "challenger", "heartbeat", tick, {
                    "window": 3, "effect": "challenge_created",
                }))
            feedback_attacks = [
                item for item in challenges if "grounding_feedback" in item.get("provenance", [])
            ]
            if workspace.read("state.grounding_unverified", []) and feedback_attacks:
                topology.add(CognitiveEdge("prior_grounding", "challenger", "grounding_feedback", tick, {
                    "effect": "challenge_created", "count": len(feedback_attacks),
                }))
            collision_occurred = bool(candidates and challenges)
            productive = 0
            if collision_occurred:
                generator_pass, generator_usage = dispatcher.execute_transient(
                    "generator", contract("generator_collision"), workspace,
                    {"own_candidates": candidates, "challenger_attacks": challenges,
                     "dimension_coverage": workspace.read("think.dimension_coverage")},
                    phase_kind="generator_collision",
                )
                spend(generator_usage)
                challenger_pass, challenger_usage = dispatcher.execute_transient(
                    "challenger", contract("challenger_collision"), workspace,
                    {"own_attacks": challenges, "generator_candidates": candidates,
                     "dimension_coverage": workspace.read("think.dimension_coverage")},
                    phase_kind="challenger_collision",
                )
                spend(challenger_usage)
                validate_anchor_responses(collision_anchors, challenges, generator_pass)
                supplemental = list(challenger_pass.get("supplemental_attacks", []))
                generator_spawns = list(generator_pass.get("spawns", []))
                generator_closure: dict[str, Any] = {"concessions": [], "rebuttals": []}
                challenger_closure: dict[str, Any] = {"attacks": []}
                if supplemental:
                    generator_closure, closure_usage = dispatcher.execute_transient(
                        "generator", contract("generator_closure"), workspace,
                        {"supplemental_attacks": supplemental}, phase_kind="generator_closure",
                    )
                    spend(closure_usage)
                if generator_spawns:
                    challenger_closure, closure_usage = dispatcher.execute_transient(
                        "challenger", contract("challenger_closure"), workspace,
                        {"generator_spawns": generator_spawns}, phase_kind="challenger_closure",
                    )
                    spend(closure_usage)
                validate_collision_closure(
                    supplemental, generator_closure, generator_spawns, challenger_closure,
                )
                generator_pass["concessions"].extend(generator_closure["concessions"])
                generator_pass["rebuttals"].extend(generator_closure["rebuttals"])
                challenger_pass["supplemental_attacks"].extend(challenger_closure["attacks"])
                collision = merge_collision(
                    candidates, challenges, generator_pass, challenger_pass, collision_anchors,
                )
                collision.log["closure"] = {
                    "supplemental_attacks_answered": len(supplemental),
                    "generator_spawns_challenged": len(generator_spawns),
                    "bounded": True,
                }
                workspace.write("think.candidates", collision.candidates)
                workspace.write("think.challenges", collision.challenges)
                workspace.write("think.collision_log", collision.log)
                workspace.write("signals.collision_intensity", collision.intensity)
                productive = collision.productive_collision
                if productive or collision.log.get("structural_collisions"):
                    topology.add(CognitiveEdge("generator_challenger", "battlefield", "collision", tick, {
                        "intensity": collision.intensity, "productive_collision": productive,
                        "topological_effects": collision.log.get("topological_effects", []),
                    }))
                if collision.log.get("all_spawns"):
                    spend(dispatcher.execute("pd_fusion", contract("pd_fusion"), workspace, tick=tick))
                    dimension_map = workspace.read("think.dimension_map", {})
                    coverage = workspace.read("think.dimension_coverage", {})
                    apply_fusion(dimension_map, coverage, workspace.read("think.fusion_assessment", {}))
                    workspace.write("think.dimension_map", dimension_map)
                    workspace.write("think.dimension_coverage", coverage)
            else:
                workspace.write("think.collision_log", {})
                workspace.write("signals.collision_intensity", 0)

            lateral_reasons = lateral_trigger_reasons(
                int(workspace.read("signals.collision_intensity", 0)),
                workspace.read("evidence.collision_pair"), workspace.read("think.patterns"),
                workspace.read("drift.signal"),
            )
            workspace.write("signals.lateral_trigger_reasons", lateral_reasons)
            lateral_outputs = []
            if lateral_reasons and activation["generator"]:
                output, call_usage = dispatcher.execute_transient(
                    "generator", contract("generator_lateral"), workspace,
                    {"peer_headlines": {
                        "challenger": workspace.read("think.challenges", [{}])[0].get("headline", "") if workspace.read("think.challenges", []) else "",
                        "pattern_detector": workspace.read("think.pattern_signal.headline", ""),
                        "retriever": workspace.read("evidence.signal.headline", ""),
                    }, "collision_summary": workspace.read("think.collision_log", {})},
                    phase_kind="generator_lateral",
                )
                spend(call_usage)
                lateral_outputs.append(("generator", output))
                if output.get("revised_candidates") is not None:
                    workspace.write("think.candidates", output["revised_candidates"])
            if lateral_reasons and activation["challenger"]:
                output, call_usage = dispatcher.execute_transient(
                    "challenger", contract("challenger_lateral"), workspace,
                    {"peer_headlines": {
                        "generator": workspace.read("think.candidates", [{}])[0].get("title", "") if workspace.read("think.candidates", []) else "",
                        "pattern_detector": workspace.read("think.pattern_signal.headline", ""),
                        "retriever": workspace.read("evidence.signal.headline", ""),
                    }, "collision_summary": workspace.read("think.collision_log", {})},
                    phase_kind="challenger_lateral",
                )
                spend(call_usage)
                lateral_outputs.append(("challenger", output))
                if output.get("revised_challenges") is not None:
                    workspace.write("think.challenges", output["revised_challenges"])
            for source, active in (
                ("retriever", activation["retriever"]),
                ("pattern_detector", activation["pattern_detector"]),
            ):
                if not lateral_reasons or not active:
                    continue
                output, call_usage = dispatcher.execute_transient(
                    source, contract("observer_lateral"), workspace,
                    {"peer_headlines": {
                        "generator": workspace.read("think.generator_signal.headline", ""),
                        "challenger": workspace.read("think.challenger_signal.headline", ""),
                        "pattern_detector": workspace.read("think.pattern_signal.headline", ""),
                        "retriever": workspace.read("evidence.signal.headline", ""),
                    }, "collision_summary": workspace.read("think.collision_log", {})},
                    phase_kind=f"{source}_lateral",
                )
                spend(call_usage)
                lateral_outputs.append((source, output))

            lateral_signals = select_signals(lateral_outputs, state.mode)
            workspace.write("lateral.signals", lateral_signals)
            workspace.write("lateral.revisions", [
                {"source": source, "revised": any(key.startswith("revised_") and value is not None for key, value in output.items())}
                for source, output in lateral_outputs
            ])
            reactivations = []
            for signal in reactivation_targets(lateral_signals, activation, state.mode):
                target = signal["target"]
                if target == "pattern_detector":
                    spend(dispatcher.execute(
                        "pattern_detector", contract("pattern_detector"), workspace, tick=tick,
                        extra={"top_down_override": signal["message"]},
                    ))
                    activation[target] = validate_self_selection(
                        workspace.read("think.pattern_signal", {}), workspace.read("think.patterns"),
                        "pattern_detector",
                    )
                elif target == "retriever":
                    spend(dispatcher.execute(
                        "retriever", contract("retriever"), workspace, tick=tick,
                        extra={"top_down_override": signal["message"]},
                    ))
                    activation[target] = validate_self_selection(
                        workspace.read("evidence.signal", {}), workspace.read("evidence.raw"), "retriever",
                    )
                    if activation["retriever"]:
                        spend(dispatcher.execute(
                            "evidence_scorer", contract("evidence_scorer"), workspace, tick=tick,
                        ))
                        selected, peripheral, evidence_collision = gate_evidence(
                            workspace.read("evidence.raw") or [], workspace.read("evidence.assessment", []),
                            workspace.read("state.stm", []),
                        )
                    else:
                        workspace.write("evidence.assessment", [])
                        selected, peripheral, evidence_collision = [], [], None
                    workspace.write("evidence.selected", selected)
                    workspace.write("evidence.peripheral", peripheral)
                    workspace.write("evidence.collision_pair", evidence_collision)
                elif target in {"generator", "challenger"}:
                    spec = next(item for item in capabilities_for_phase("broadcast") if item.name == target)
                    spend(dispatcher.execute(
                        target, contract(target), workspace, tick=tick,
                        extra={"top_down_override": signal["message"]},
                    ))
                    activation[target] = validate_self_selection(
                        workspace.read(spec.writes[0], {}), workspace.read(spec.writes[1]), target,
                    )
                else:
                    continue
                reactivations.append({"target": target, "source": signal["source"], "responded": activation[target]})
                if activation[target]:
                    topology.add(CognitiveEdge(signal["source"], target, "lateral", tick, {
                        "effect": "target_responded", "message": signal["message"],
                    }))
            workspace.write("lateral.reactivations", reactivations)
            current_candidates, current_challenges = validate_topological_participation(
                topological_items, workspace.read("ltm.collision_material", {}),
                workspace.read("think.candidates", []) or [],
                workspace.read("think.challenges", []) or [],
                workspace.read("think.generator_signal.topology_rejections", []),
            )
            workspace.write("think.candidates", current_candidates)
            workspace.write("think.challenges", current_challenges)
            if activation["generator"]:
                workspace.write("think.dimension_coverage", refreshed_coverage())

            activation_vector = [
                1, 1 if workspace.read("think.dmn_injection") else 0,
                1 if activation["retriever"] else 0, 1 if activation["generator"] else 0,
                1 if activation["challenger"] else 0, 1 if activation["pattern_detector"] else 0,
                1, 0, 1,
            ]
            workspace.write("signals.activation_vector", activation_vector)

            causal_active = has_causal_signal(workspace.read("think.patterns"))
            if causal_active:
                spend(dispatcher.execute("causal_validator", contract("causal_validator"), workspace, tick=tick))
                workspace.write("causal.validation", validate_graph(workspace.read("causal.graph", {})))
                activation_vector[7] = 1
                workspace.write("signals.activation_vector", activation_vector)
            else:
                workspace.write("causal.validation", None)

            spend(dispatcher.execute("critic", contract("critic"), workspace, tick=tick))
            reentry = critic_reentry_decision(
                workspace.read("critic.stats", {}), workspace.read("critic.scores", []),
                workspace.read("think.patterns") or {},
                workspace.read("state.competition_log", []),
            )
            workspace.write("think.re_entry_signal", {
                "triggered": reentry.triggered, "trigger_type": reentry.trigger_type,
                "signature": reentry.signature, "suppression_reason": reentry.suppression_reason,
            })
            workspace.write("spotlight.competition_log.critic_reentry", {
                "triggered": reentry.triggered, "trigger_type": reentry.trigger_type,
                "signature": reentry.signature, "suppression_reason": reentry.suppression_reason,
            })
            if reentry.triggered:
                generator_input, challenger_input = reentry_inputs(
                    workspace.read("critic.scores", []), workspace.read("think.challenges", [])
                )
                generator_output, call_usage = dispatcher.execute_transient(
                    "generator", contract("generator"), workspace, generator_input,
                    phase_kind="generator_reentry",
                )
                spend(call_usage)
                challenger_output, call_usage = dispatcher.execute_transient(
                    "challenger", contract("challenger"), workspace, challenger_input,
                    phase_kind="challenger_reentry",
                )
                spend(call_usage)
                prior_candidates = workspace.read("think.candidates") or []
                rejected_titles = {
                    item.get("item") for item in workspace.read("critic.scores", [])
                    if int(item.get("v_i", 0)) == -3
                }
                survivors = [item for item in prior_candidates if item.get("title") not in rejected_titles]
                workspace.write("think.candidates", survivors + (generator_output["candidates"] or []))
                workspace.write(
                    "think.challenges",
                    (workspace.read("think.challenges") or []) + (challenger_output["challenges"] or []),
                )
                workspace.write("think.dimension_coverage", refreshed_coverage())
                current_candidates, current_challenges = validate_topological_participation(
                    topological_items, workspace.read("ltm.collision_material", {}),
                    workspace.read("think.candidates", []) or [],
                    workspace.read("think.challenges", []) or [],
                    workspace.read("think.generator_signal.topology_rejections", []),
                )
                workspace.write("think.candidates", current_candidates)
                workspace.write("think.challenges", current_challenges)
                topology.add(CognitiveEdge("critic", "generator", "reentry", tick, {
                    "trigger_type": reentry.trigger_type,
                }))
                topology.add(CognitiveEdge("critic", "challenger", "reentry", tick, {
                    "trigger_type": reentry.trigger_type,
                }))
                spend(dispatcher.execute("critic", contract("critic"), workspace, tick=tick))
                workspace.write("think.re_entry_signal.completed", True)
            if collision_occurred:
                critic_productive = int(workspace.read(
                    "critic.collision_raw.productive_collision", productive,
                ))
                productive = max(0, min(critic_productive, int(workspace.read(
                    "signals.collision_intensity", critic_productive,
                ))))
            next_state = advance_lifecycle(
                state, collision_occurred, productive,
                fragmentation_override=fragmentation_override,
            )
            workspace.write("arbitration.entropy_result", {"current_mode": next_state.mode})
            workspace.write("state.entropy", {
                "current_mode": next_state.mode, "collision_fsm_state": next_state.fsm,
                "convergent_streak": next_state.convergent_streak,
            })
            workspace.write("signals.convergent_streak_warning", next_state.convergent_streak >= 5)
            if next_state.mode != state.mode:
                topology.add(CognitiveEdge("collision_lifecycle", "arbitrator", "mode_regulation", tick, {
                    "from": state.mode, "to": next_state.mode,
                }))
            spend(dispatcher.execute("arbitrator", contract("arbitrator"), workspace, tick=tick))

            verdict = workspace.read("arbitration.verdict")
            winner = workspace.read("arbitration.W_t", {})
            unresolved_tension = workspace.read("arbitration.unresolved_tension")
            if unresolved_tension:
                unresolved_tension.update({
                    "source_tick": tick, "W_t_summary": str(winner.get("summary", ""))[:160],
                })
                workspace.write("arbitration.unresolved_tension", unresolved_tension)
            final = winner.get("summary") if verdict == "RESPONSE" else None
            report_text: str | None = None
            if verdict == "RESPONSE":
                catalog = build_support_catalog(workspace)
                workspace.write("grounding.support_catalog", catalog)
                spend(dispatcher.execute("grounder", contract("grounder"), workspace, tick=tick))
                grounding_audit = audit_grounding(workspace.read("grounding.raw", {}), catalog, tick)
                workspace.write("grounding.audit", grounding_audit)
                spend(dispatcher.execute("memory_encoder", contract("memory_encoder"), workspace, tick=tick))
                workspace.write("memory.ltm_candidate", prepare_ltm_candidate(
                    workspace.read("memory.ltm_candidate"), grounding_audit, session_id, tick,
                ))
                belief_revision = workspace.read("memory.belief_revision")
                known_ticks = {int(item.get("tick", -1)) for item in workspace.read("state.stm", [])}
                if belief_revision and int(belief_revision.get("conflicting_tick", -1)) not in known_ticks:
                    belief_revision = None
                    workspace.write("memory.belief_revision", None)
                story = story_entry(
                    tick, workspace.read("state.entropy.current_mode", state.mode), verdict,
                    float(workspace.read("arbitration.GVU_Fitness_Score", 0.0)),
                    workspace.read("memory.encoding", {}),
                )
                workspace.write("memory.story_entry", story)
                report_text = format_report(
                    winner, grounding_audit,
                    workspace.read("evidence.selected", []),
                    workspace.read("think.challenges", []) or [],
                    workspace.read("think.collision_log", {}),
                    bool(workspace.read("signals.convergent_streak_warning", False)),
                    workspace.read("drift.brief", "")
                    if workspace.read("drift.verdict") == "brief-back" else "",
                )
                workspace.write("report.final", report_text)
            else:
                workspace.write("grounding.support_catalog", [])
                workspace.write("grounding.raw", {"assertions": [], "omission_candidates": []})
                workspace.write("grounding.audit", {
                    "assertions": [], "omissions": [], "unverified": [], "all_verified": False,
                })
                workspace.write("memory.encoding", None)
                workspace.write("memory.ltm_candidate", None)
                workspace.write("memory.story_entry", None)
                workspace.write("report.final", None)
            if self.store:
                entropy_doc = workspace.read("state.entropy")
                if verdict == "RESPONSE":
                    updated = apply_response_update(
                        session_state, tick, entropy_doc, winner,
                        workspace.read("spotlight.competition_log", {}),
                        workspace.read("critic.scores", []), workspace.read("think.challenges", []),
                        workspace.read("think.collision_log", {}), lateral_signals, activation_vector,
                        workspace.read("grounding.audit.unverified", []),
                        workspace.read("memory.ltm_candidate"),
                        belief_revision,
                        workspace.read("arbitration.unresolved_tension"),
                    )
                    payload = sleep_input(
                        session_id, tick, updated, workspace.read("memory.story_entry"),
                        workspace.read("memory.ltm_candidate"), workspace.read("grounding.audit", {}),
                    )
                    self.store.save_response_bundle(
                        session_id, updated, workspace.read("memory.story_entry"), payload,
                    )
                else:
                    updated = apply_think_more_update(
                        session_state, tick, entropy_doc, workspace.read("arbitration.dcm", {}), winner
                    )
                    self.store.save_adaptive_session(session_id, updated)
                workspace.write("state.stm", updated["working_memory"]["stm"])
                workspace.write("state.competition_log", updated["working_memory"]["competition_log"])
                workspace.write("state.collision_debris", updated["working_memory"]["collision_debris"])
                workspace.write("state.reentrant_coalitions", updated["working_memory"]["reentrant_coalitions"])
                workspace.write("state.prev_lateral_edges", updated["working_memory"].get("prev_lateral_edges", []))
                workspace.write("state.activation_history", updated["working_memory"].get("activation_history", []))
                workspace.write("state.grounding_unverified", updated["working_memory"].get("grounding_unverified", []))
                workspace.write("state.ltm_candidates", updated["working_memory"].get("ltm_candidates", []))
            return AdaptiveResult(
                "completed", verdict, final, workspace.snapshot(), topology.export(), calls,
                report_text, usage=usage,
            )
        except PendingModelJob:
            raise
        except Exception as exc:
            return AdaptiveResult(
                "failed", None, None, workspace.snapshot(), topology.export(), calls,
                usage=usage, error=f"{type(exc).__name__}: {exc}",
            )
