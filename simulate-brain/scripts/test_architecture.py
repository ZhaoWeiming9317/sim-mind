from __future__ import annotations

import unittest

from brain.contracts import contract
from brain.collision import merge_collision
from brain.competition import apply_spotlight_competition
from brain.coverage import compute_dimension_coverage
from brain.dispatcher import CapabilityContractError, IsolatedDispatcher
from brain.providers import GenerationResult
from brain.registry import capability, capabilities_for_phase
from brain.topology import CognitiveEdge, CognitiveTopology, MemoryConstellation, MemoryEdge, MemoryNode
from brain.workspace import Workspace
from brain.lifecycle import LifecycleState, advance_lifecycle
from brain.lateral import lateral_trigger_reasons, reactivation_targets, select_signals
from brain.reentry import critic_reentry_decision
from brain.grounding import audit_grounding
from brain.gating import heartbeat_active
from brain.dynamic import DynamicSelectionError, validate_intent_drift, validate_self_selection
from brain.bridge import prepare_ltm_candidate
from brain.evidence import gate_evidence


class RecordingProvider:
    def __init__(self, output):
        self.output = output
        self.payload = None
        self.schema = None

    def generate(self, system, payload, schema=None):
        self.payload = payload
        self.schema = schema
        return GenerationResult(self.output, {"total_tokens": 1})


class RegistryTests(unittest.TestCase):
    def test_broadcast_order_comes_from_registry(self) -> None:
        self.assertEqual(
            [item.name for item in capabilities_for_phase("broadcast")],
            ["generator", "challenger", "pattern_detector"],
        )
        for item in capabilities_for_phase("broadcast"):
            self.assertEqual(len(item.writes), 2)
            self.assertTrue(item.writes[0].endswith("_signal"))

    def test_intent_drift_relationship_is_mechanically_validated(self) -> None:
        self.assertEqual(validate_intent_drift({
            "focus_coherence": -3, "focus_drift": 3,
            "verdict": "ask-to-clarify", "signal": "intent_ambiguous",
        }), "ask-to-clarify")
        with self.assertRaises(DynamicSelectionError):
            validate_intent_drift({
                "focus_coherence": 3, "focus_drift": 1,
                "verdict": "ask-to-clarify", "signal": "intent_ambiguous",
            })

    def test_brief_back_preserves_ambiguity_signal_without_clarify_exit(self) -> None:
        self.assertEqual(validate_intent_drift({
            "focus_coherence": -3, "focus_drift": 1,
            "verdict": "brief-back", "signal": "intent_ambiguous",
        }), "brief-back")
        with self.assertRaises(DynamicSelectionError):
            validate_intent_drift({
                "focus_coherence": -3, "focus_drift": 1,
                "verdict": "brief-back", "signal": None,
            })


class EvidenceGateTests(unittest.TestCase):
    def test_direct_contradiction_becomes_collision_anchor(self) -> None:
        raw = [
            {"title": "new study", "source": "https://example.test/study", "finding": "B", "direction": "oppose", "cue": "focus"},
            {"title": "aside", "source": "https://example.test/aside", "finding": "C", "direction": "neutral", "cue": "focus"},
        ]
        assessment = [
            {"evidence_index": 0, "evidence_relevance": 3, "contradiction_score": 3, "contradicted_stm_index": 0},
            {"evidence_index": 1, "evidence_relevance": 1, "contradiction_score": -3, "contradicted_stm_index": None},
        ]
        selected, peripheral, collision = gate_evidence(
            raw, assessment, [{"tick": 4, "W_t_summary": "A"}],
        )
        self.assertEqual(selected[0]["contradiction_score"], 3)
        self.assertEqual(peripheral, [{"headline": "aside", "level": 1}])
        self.assertEqual(collision["challenger"], "A")
        self.assertEqual(collision["contradicted_tick"], 4)
        self.assertEqual(collision["conflict_type"], "evidence_vs_belief")

    def test_assessment_must_cover_each_evidence_exactly_once(self) -> None:
        with self.assertRaises(ValueError):
            gate_evidence(
                [{"title": "a"}, {"title": "b"}],
                [
                    {"evidence_index": 0, "evidence_relevance": 3, "contradiction_score": -3},
                    {"evidence_index": 0, "evidence_relevance": 3, "contradiction_score": -3},
                ], [],
            )


class WorkspaceIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Workspace()
        self.workspace.write("input.user_query", "why")
        self.workspace.write("spotlight.selected", ["focus"])
        self.workspace.write("think.candidates", ["candidate"])
        self.workspace.write("think.challenges", ["secret challenge"])
        self.workspace.write("critic.scores", [{"item": "candidate", "v_i": 3}])

    def test_generator_cannot_see_challenges_or_scores(self) -> None:
        view = self.workspace.project(capability("generator").reads)
        self.assertNotIn("challenges", view.get("think", {}))
        self.assertNotIn("critic", view)

    def test_challenger_sees_candidate_but_not_critic(self) -> None:
        view = self.workspace.project(capability("challenger").reads)
        self.assertEqual(view["think"]["candidates"], ["candidate"])
        self.assertNotIn("critic", view)

    def test_grounder_sees_catalog_and_winner_but_not_critic_reasoning(self) -> None:
        self.workspace.write("arbitration.W_t", {"summary": "answer"})
        self.workspace.write("grounding.support_catalog", [{"ref": "candidate:0"}])
        view = self.workspace.project(capability("grounder").reads)
        self.assertEqual(view["arbitration"]["W_t"]["summary"], "answer")
        self.assertNotIn("critic", view)

    def test_memory_encoder_sees_grounding_but_not_critic_reasoning(self) -> None:
        self.workspace.write("arbitration.W_t", {"summary": "answer"})
        self.workspace.write("grounding.audit", {"assertions": []})
        view = self.workspace.project(capability("memory_encoder").reads)
        self.assertIn("grounding", view)
        self.assertNotIn("critic", view)

    def test_projection_is_a_deep_copy(self) -> None:
        view = self.workspace.project(("think.candidates",))
        view["think"]["candidates"].append("mutated")
        self.assertEqual(self.workspace.read("think.candidates"), ["candidate"])


class TopologyTests(unittest.TestCase):
    def test_information_edges_do_not_count_as_causal(self) -> None:
        graph = CognitiveTopology()
        graph.add(CognitiveEdge("attention", "generator", "feedforward", 1))
        graph.add(CognitiveEdge("generator", "challenger", "collision", 1))
        self.assertEqual(len(graph.edges), 2)
        self.assertEqual(len(graph.causal_edges()), 1)

    def test_divergent_expansion_prioritizes_cross_community_spark(self) -> None:
        constellation = MemoryConstellation(
            nodes=[
                MemoryNode("seed", "agent isolation", community=1),
                MemoryNode("near", "context filtering", community=1),
                MemoryNode("spark", "immune-system antagonism", community=2),
            ],
            edges=[
                MemoryEdge("seed", "near", "contradicts", 0.9),
                MemoryEdge("seed", "spark", "REM_dream", 0.6, "shared selective pressure"),
            ],
        )
        probes = constellation.expand(["seed"], divergent=True)
        self.assertEqual(probes[0].node.node_id, "spark")
        self.assertTrue(probes[0].cross_community)
        item = constellation.as_workspace_items(probes)[0]
        self.assertEqual(item["seed_id"], "seed")
        self.assertEqual(item["edge_type"], "REM_dream")

    def test_convergent_expansion_blocks_dream_edges(self) -> None:
        constellation = MemoryConstellation(
            [MemoryNode("a", "a", 1), MemoryNode("b", "b", 2)],
            [MemoryEdge("a", "b", "REM_dream", 1.0)],
        )
        self.assertEqual(constellation.expand(["a"], divergent=False), [])

    def test_convergent_expansion_keeps_ordinary_semantic_edges(self) -> None:
        constellation = MemoryConstellation(
            [MemoryNode("a", "a", 1), MemoryNode("b", "b", 1)],
            [MemoryEdge("a", "b", "related_to", 0.7)],
        )
        self.assertEqual(constellation.expand(["a"], divergent=False)[0].node.node_id, "b")

    def test_lexical_seed_selection_does_not_invent_semantic_matches(self) -> None:
        constellation = MemoryConstellation([
            MemoryNode("agent", "agent isolation boundary", 1),
            MemoryNode("plant", "botanical root pressure", 2),
        ])
        self.assertEqual(constellation.select_seed_ids("isolation design"), ["agent"])
        self.assertEqual(constellation.select_seed_ids("unrelated phrase"), [])

    def test_diversity_probe_crosses_disconnected_communities_without_writing_edge(self) -> None:
        constellation = MemoryConstellation([
            MemoryNode("seed", "agent boundary", 1, 0.7),
            MemoryNode("remote", "immune selection", 2, 0.9),
        ])
        probes = constellation.diversity_probes(["seed"])
        self.assertEqual(probes[0]["memory_id"], "remote")
        self.assertEqual(probes[0]["edge_type"], "diversity_probe")
        self.assertEqual(constellation.edges, [])


class DispatcherTests(unittest.TestCase):
    def test_dispatcher_projects_and_commits_declared_output(self) -> None:
        workspace = Workspace()
        workspace.write("spotlight.selected", ["focus"])
        workspace.write("think.challenges", ["must stay hidden"])
        provider = RecordingProvider({
            "signal": {"relevance": 3, "headline": "three paths"}, "candidates": [
            {"title": "a", "summary": "a", "dimension": "structure", "provenance": ["focus"]},
            {"title": "b", "summary": "b", "dimension": "risk", "provenance": ["focus"]},
            {"title": "c", "summary": "c", "dimension": "boundary", "provenance": ["focus"]},
        ]})
        topology = CognitiveTopology()
        usage = IsolatedDispatcher(provider, topology).execute(
            "generator", contract("generator"), workspace, tick=1
        )
        self.assertNotIn("challenges", provider.payload["workspace"].get("think", {}))
        self.assertEqual(len(workspace.read("think.candidates")), 3)
        self.assertEqual(usage["total_tokens"], 1)
        self.assertEqual(topology.edges[-1].target, "think.candidates")

    def test_dispatcher_rejects_undeclared_write_contract(self) -> None:
        invalid = contract("generator")
        invalid = type(invalid)(invalid.prompt, invalid.schema, {"candidates": "critic.scores"})
        with self.assertRaises(CapabilityContractError):
            IsolatedDispatcher(RecordingProvider({}), CognitiveTopology()).execute(
                "generator", invalid, Workspace(), tick=1
            )


class CollisionLifecycleTests(unittest.TestCase):
    def test_spawn_keeps_system_divergent_and_preserves_provenance(self) -> None:
        result = merge_collision(
            [{"title": "fixed chain", "summary": "fixed chain", "dimension": "structure", "provenance": []}],
            [{"headline": "chain collapses", "target": "fixed chain", "severity": "high", "attack": "chain collapses", "provenance": []}],
            {"concessions": [], "rebuttals": [], "spawns": [
                {"text": "adaptive recurrence", "triggered_by": "chain collapses"}
            ]},
            {"coverage_map": [], "supplemental_attacks": [], "spawns": []},
        )
        self.assertEqual(result.productive_collision, 1)
        self.assertEqual(result.candidates[-1]["dimension"], "emergent")
        self.assertIn("chain collapses", result.candidates[-1]["provenance"])
        state = advance_lifecycle(LifecycleState(), True, result.productive_collision)
        self.assertEqual(state.mode, "divergent")
        self.assertEqual(state.fsm, "active")

    def test_empty_concession_does_not_count_as_productive(self) -> None:
        result = merge_collision(
            [{"title": "a", "summary": "a"}], [],
            {"concessions": [{
                "target_attack": "x", "withdrawn_candidate": "a", "specific_correction": None,
            }], "rebuttals": [], "spawns": []},
            {"coverage_map": [], "supplemental_attacks": [], "spawns": []},
        )
        self.assertEqual(result.productive_collision, 0)
        self.assertEqual(result.log["concessions"][0]["verification"], "empty_concession")
        state = advance_lifecycle(LifecycleState(), True, 0)
        self.assertEqual(state.mode, "convergent")
        self.assertEqual(state.convergent_streak, 1)

    def test_fragmentation_override_prevents_convergence(self) -> None:
        state = advance_lifecycle(LifecycleState(), True, 0, fragmentation_override=True)
        self.assertEqual(state.mode, "divergent")
        self.assertEqual(state.convergent_streak, 0)

    def test_correction_cannot_ground_against_withdrawn_candidate(self) -> None:
        result = merge_collision(
            [{"title": "旧论点依赖缓存", "summary": "旧论点依赖缓存"}], [],
            {"concessions": [{
                "target_attack": "缓存不稳定", "withdrawn_candidate": "旧论点依赖缓存",
                "specific_correction": "改为依赖缓存隔离",
            }], "rebuttals": [], "spawns": []},
            {"coverage_map": [], "supplemental_attacks": [], "spawns": []},
        )
        self.assertEqual(
            result.log["concessions"][0]["verification"], "ungrounded_concession"
        )


class SpotlightCompetitionTests(unittest.TestCase):
    def test_capacity_overflow_becomes_peripheral_and_conflict_becomes_anchor(self) -> None:
        scores = [
            {"item": f"item-{index}", "primary": 3, "secondary": 3 if index < 4 else 1}
            for index in range(5)
        ]
        result = apply_spotlight_competition({
            "scores": scores,
            "relations": [{
                "left": "item-0", "right": "item-1", "sim": 3,
                "conclusion_conflict": True,
            }],
        }, "divergent")
        self.assertEqual(len(result.selected), 4)
        self.assertEqual(len(result.peripheral), 1)
        self.assertEqual(result.peripheral[0]["headline"], "item-4")
        self.assertEqual(result.collision_pair["tension_score"], 3)

    def test_negative_primary_is_discarded_not_peripheral(self) -> None:
        result = apply_spotlight_competition({
            "scores": [{"item": "noise", "primary": -3, "secondary": -3}], "relations": [],
        }, "convergent")
        self.assertEqual(result.peripheral, [])
        self.assertEqual(result.discarded[0]["item"], "noise")


class DimensionCoverageTests(unittest.TestCase):
    def test_exact_dimensions_and_targets_are_mapped_without_model_call(self) -> None:
        result = compute_dimension_coverage(
            {"dimensions": [{"name": "structure"}, {"name": "risk"}]},
            [{"title": "typed boundary", "dimension": "structure"}],
            [{"target": "typed boundary"}, {"target": "unknown"}],
        )
        self.assertEqual(result["coverage_ratio"], "1/2")
        self.assertEqual(result["covered"][0]["agents"], ["Challenger", "Generator"])
        self.assertEqual(result["uncovered"], ["risk"])
        self.assertEqual(result["unresolved"][0]["reason"], "unknown_target")


class LateralBudgetTests(unittest.TestCase):
    def test_lateral_requires_a_structural_event(self) -> None:
        self.assertEqual(lateral_trigger_reasons(0, None, None, None), [])
        self.assertEqual(
            lateral_trigger_reasons(0, None, {
                "signals": [{"confidence": "high"}],
            }, None),
            ["high_confidence_pattern"],
        )

    def test_convergent_budget_limits_signals_and_reactivation(self) -> None:
        outputs = [
            (f"source-{index}", {"lateral_signal": {
                "target": f"target-{index}", "message": str(index), "urgency": "high",
            }}) for index in range(4)
        ]
        signals = select_signals(outputs, "convergent")
        self.assertEqual(len(signals), 2)
        targets = reactivation_targets(signals, {}, "convergent")
        self.assertEqual(len(targets), 1)

    def test_active_target_is_not_reactivated(self) -> None:
        signals = [{
            "source": "generator", "target": "pattern_detector", "message": "x", "urgency": "high",
        }]
        self.assertEqual(
            reactivation_targets(signals, {"pattern_detector": True}, "divergent"), []
        )


class ReentryTriggerTests(unittest.TestCase):
    def test_template_concentration_triggers(self) -> None:
        pattern = {"pattern": "template_concentration", "affected_component": "generator", "evidence": "same", "suggested_action": "vary"}
        decision = critic_reentry_decision({}, [], {"signals": [pattern]})
        self.assertTrue(decision.triggered)
        self.assertEqual(decision.trigger_type, "template_concentration")
        suppressed = critic_reentry_decision({}, [], {"signals": [pattern]}, [{
            "critic_reentry": {
                "trigger_type": "template_concentration", "signature": decision.signature,
            },
        }])
        self.assertFalse(suppressed.triggered)
        self.assertEqual(suppressed.suppression_reason, "cooldown_same_signal")

    def test_stable_scores_do_not_trigger(self) -> None:
        decision = critic_reentry_decision(
            {"variance": 0, "generator_collapse": False},
            [{"source": "Generator", "v_i": 3}], {"signals": []},
        )
        self.assertFalse(decision.triggered)


class GroundingAuditTests(unittest.TestCase):
    def test_unknown_pointer_is_unverified_and_valid_omission_becomes_attack(self) -> None:
        catalog = [
            {"ref": "candidate:0", "source": "candidate", "text": "x", "critical": False},
            {"ref": "challenge:0", "source": "challenge", "text": "risk", "critical": True},
        ]
        result = audit_grounding({
            "assertions": [{"assertion_id": "a", "text": "claim", "support_refs": ["invented:9"]}],
            "omission_candidates": [{"ref": "challenge:0", "reason": "risk omitted"}],
        }, catalog, tick=4)
        self.assertFalse(result["all_verified"])
        self.assertEqual(result["assertions"][0]["unknown_refs"], ["invented:9"])
        self.assertEqual({item["type"] for item in result["unverified"]}, {
            "unsupported_assertion", "grounding_omission",
        })
        self.assertTrue(result["probe_triggered"])
        self.assertEqual(result["grounding_rate"], 0.0)
        self.assertIn("下一轮", result["probe"]["message"])

    def test_critical_contradictory_evidence_is_mechanically_scanned(self) -> None:
        catalog = [{
            "ref": "evidence:0", "source": "evidence", "text": "contrary result", "critical": True,
        }]
        result = audit_grounding({
            "assertions": [{"assertion_id": "a", "text": "claim", "support_refs": []}],
            "omission_candidates": [],
        }, catalog, tick=2)
        self.assertEqual(result["omissions"][0]["ref"], "evidence:0")
        self.assertTrue(result["probe_triggered"])


class TickBoundaryTests(unittest.TestCase):
    def test_heartbeat_requires_three_consecutive_missing_pairs(self) -> None:
        self.assertFalse(heartbeat_active([{"collision_pair": None}] * 2))
        self.assertTrue(heartbeat_active([{"collision_pair": None}] * 3))
        self.assertFalse(heartbeat_active([
            {"collision_pair": None}, {"collision_pair": {"winner": "x"}}, {"collision_pair": None},
        ]))


class DynamicSelectionTests(unittest.TestCase):
    def test_null_response_is_required_when_role_selects_out(self) -> None:
        self.assertFalse(validate_self_selection(
            {"relevance": -3, "headline": "none"}, None, "retriever"
        ))
        with self.assertRaises(DynamicSelectionError):
            validate_self_selection(
                {"relevance": -3, "headline": "none"}, [{"finding": "leak"}], "retriever"
            )

    def test_non_null_response_is_required_when_role_selects_in(self) -> None:
        with self.assertRaises(DynamicSelectionError):
            validate_self_selection(
                {"relevance": 3, "headline": "pattern"}, None, "pattern_detector"
            )
        with self.assertRaises(DynamicSelectionError):
            validate_self_selection(
                {"relevance": 3, "headline": "retrieval"}, [], "retriever"
            )


class SleepBridgeTests(unittest.TestCase):
    def test_ltm_candidate_rejects_invented_grounding_pointer(self) -> None:
        with self.assertRaises(ValueError):
            prepare_ltm_candidate(
                {"summary": "x", "reason": "reuse", "source_refs": ["invented:1"]},
                {"assertions": [{"support_refs": ["candidate:0"]}]}, "s", 1,
            )


if __name__ == "__main__":
    unittest.main()
