from __future__ import annotations

import unittest
import tempfile
import json
import sqlite3
from pathlib import Path

from brain import AdaptiveEngine, BrainStore, FakeProvider
from brain.providers import GenerationResult
from brain.topology import MemoryConstellation, MemoryEdge, MemoryNode
from brain.host import resume_host_run, start_host_run, submit_host_result


class AdaptiveEngineTests(unittest.TestCase):
    def test_pd_frame_assessment_reaches_challenger_and_arbitrator(self) -> None:
        class FrameAuditProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.views = {}

            def generate(self, system, payload, schema=None):
                result = super().generate(system, payload, schema)
                kind = payload.get("kind")
                if kind == "pd_phase0":
                    self.assert_frame_input = payload["workspace"]
                    result.data["frame_assessment"] = {
                        "dominant_frame": "token demand",
                        "decision_objective": "US AI company profitability",
                        "proxy_metric": "token volume",
                        "proxy_risk": "high",
                        "missing_perspectives": ["customer substitution", "pricing power"],
                        "alternative_frames": [{
                            "name": "unit economics",
                            "question": "can price times volume preserve gross profit?",
                        }],
                    }
                if kind in {"challenger", "arbitrator"}:
                    self.views[kind] = payload["workspace"]["think"]["frame_assessment"]
                return result

        provider = FrameAuditProvider()
        result = AdaptiveEngine(provider).run("DeepSeek pricing impact on profitability")
        self.assertEqual(result.status, "completed")
        self.assertIn("input", provider.assert_frame_input)
        self.assertEqual(provider.views["challenger"]["proxy_metric"], "token volume")
        self.assertEqual(provider.views["arbitrator"]["decision_objective"], "US AI company profitability")

    def test_contradicts_probe_produces_auditable_topological_collision(self) -> None:
        constellation = MemoryConstellation(
            [
                MemoryNode("seed", "AI profitability pricing power", 1),
                MemoryNode("remote", "token usage is a proxy not profit", 2),
            ],
            [MemoryEdge("seed", "remote", "contradicts", 0.9, "price-volume identity")],
        )
        result = AdaptiveEngine(FakeProvider(), constellation).run(
            "AI profitability pricing power", memory_seed_ids=["seed"],
        )
        self.assertEqual(result.status, "completed")
        material = result.workspace["ltm"]["collision_material"]
        self.assertEqual(material["contradictions"][0]["ref"], "memory:remote")
        effects = result.workspace["think"]["collision_log"]["topological_effects"]
        self.assertTrue(any("memory:remote" in item["memory_refs"] for item in effects))
        structural = result.workspace["think"]["collision_log"]["structural_collisions"]
        self.assertEqual(
            {item["source"] for item in structural},
            {"frame_conflict", "spotlight_internal", "topology_contradiction"},
        )
        collision = next(
            edge for edge in result.cognitive_effects if edge["edge_type"] == "collision"
        )
        self.assertTrue(collision["payload"]["topological_effects"])

    def test_adopted_collision_dream_must_enter_its_own_challenge_lane(self) -> None:
        constellation = MemoryConstellation(
            [
                MemoryNode("seed", "pricing power", 1),
                MemoryNode("revived", "discarded unit economics frame", 2),
            ],
            [MemoryEdge("seed", "revived", "collision_dream", 0.8, "eliminated alternative")],
        )
        result = AdaptiveEngine(FakeProvider(), constellation).run(
            "pricing power", memory_seed_ids=["seed"],
        )
        self.assertEqual(result.status, "completed")
        lane = next(
            item for item in result.workspace["think"]["collision_log"]["structural_collisions"]
            if item["source"] == "collision_dream"
        )
        self.assertEqual(lane["refs"], ["memory:revived"])
        self.assertGreaterEqual(lane["responses"]["rebuttals"], 1)

    def test_anchored_attack_cannot_be_counted_when_generator_is_silent(self) -> None:
        class SilentCollisionProvider(FakeProvider):
            def generate(self, system, payload, schema=None):
                result = super().generate(system, payload, schema)
                if payload.get("kind") == "generator_collision":
                    result.data["concessions"] = []
                    result.data["rebuttals"] = []
                    result.data["spawns"] = []
                return result

        result = AdaptiveEngine(SilentCollisionProvider()).run("structural collision")
        self.assertEqual(result.status, "failed")
        self.assertIn("received no Generator response", result.error)

    def test_core_self_selection_changes_the_executed_path(self) -> None:
        class SilentCore(FakeProvider):
            def __init__(self):
                super().__init__()
                self.kinds = []

            def generate(self, system, payload, schema=None):
                kind = payload.get("kind")
                self.kinds.append(kind)
                if kind == "generator":
                    return GenerationResult({
                        "signal": {"relevance": -3, "headline": "no useful construction"},
                        "candidates": None,
                    })
                if kind == "challenger":
                    return GenerationResult({
                        "signal": {"relevance": -3, "headline": "no material attack"},
                        "challenges": None,
                    })
                result = super().generate(system, payload, schema)
                if kind == "spotlight_scorer":
                    result.data["assessment"]["relations"] = []
                if kind == "pd_phase0":
                    result.data["frame_assessment"]["proxy_metric"] = None
                    result.data["frame_assessment"]["proxy_risk"] = "none"
                return result

        provider = SilentCore()
        result = AdaptiveEngine(provider).run("underspecified thought")
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.workspace["signals"]["activation_vector"][3:5], [0, 0])
        self.assertNotIn("generator_collision", provider.kinds)
        self.assertNotIn("challenger_collision", provider.kinds)
        self.assertNotIn("generator_lateral", provider.kinds)
        self.assertNotIn("pd_coverage", provider.kinds)

    def test_convergent_tick_enables_dmn_on_next_tick(self) -> None:
        class SettlingProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.kinds = []

            def generate(self, system, payload, schema=None):
                kind = payload.get("kind")
                self.kinds.append(kind)
                result = super().generate(system, payload, schema)
                if kind == "spotlight_scorer":
                    result.data["assessment"]["scores"][-1]["primary"] = 1
                if kind == "generator_collision":
                    result.data["concessions"] = []
                    result.data["spawns"] = []
                if kind == "critic":
                    result.data["collision_raw"]["productive_collision"] = 0
                return result

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            provider = SettlingProvider()
            engine = AdaptiveEngine(provider, store=store)
            first = engine.run("settle this frame", "same-session", max_model_calls=28)
            split = len(provider.kinds)
            second = engine.run("continue this frame", "same-session", max_model_calls=28)
            self.assertEqual(first.workspace["state"]["entropy"]["current_mode"], "convergent")
            self.assertIn("dmn", provider.kinds[split:])
            self.assertEqual(second.workspace["signals"]["activation_vector"][1], 1)

    def test_free_text_pattern_uses_structured_causal_kind(self) -> None:
        class CausalLabelProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.kinds = []

            def generate(self, system, payload, schema=None):
                kind = payload.get("kind")
                self.kinds.append(kind)
                if kind == "pattern_detector":
                    return GenerationResult({
                        "signal": {"relevance": 3, "headline": "隐藏混杂"},
                        "patterns": {"headline": "自由文本", "signals": [{
                            "pattern": "中文自由描述，不需匹配英文名称",
                            "causal_kind": "confounding", "confidence": "high",
                            "affected_component": "claim", "suggested_action": "validate",
                            "evidence": "two causes move together",
                        }]},
                    })
                return super().generate(system, payload, schema)

        provider = CausalLabelProvider()
        result = AdaptiveEngine(provider).run("causal ambiguity", max_model_calls=28)
        self.assertEqual(result.status, "completed")
        self.assertIn("causal_validator", provider.kinds)
        self.assertEqual(result.workspace["think"]["structural_bypass"][0]["source"], "Pattern_Detector")
        self.assertIn(
            "pattern_conflict",
            {item["source"] for item in result.workspace["think"]["collision_log"]["structural_collisions"]},
        )

    def test_uncovered_dimensions_become_separate_collision_lanes(self) -> None:
        class NarrowGenerator(FakeProvider):
            def generate(self, system, payload, schema=None):
                result = super().generate(system, payload, schema)
                if payload.get("kind") == "generator":
                    result.data["candidates"] = result.data["candidates"][:1]
                return result

        result = AdaptiveEngine(NarrowGenerator()).run("narrow frame")
        lanes = [
            item for item in result.workspace["think"]["collision_log"]["structural_collisions"]
            if item["source"] == "uncovered_dimension"
        ]
        self.assertEqual(len(lanes), 2)
        self.assertEqual({item["anchor_id"].rsplit(":", 1)[-1] for item in lanes}, {"boundary", "cost"})

    def test_intent_drift_can_exit_before_think(self) -> None:
        class ClarifyingProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.kinds = []

            def generate(self, system, payload, schema=None):
                self.kinds.append(payload.get("kind"))
                if payload.get("kind") == "intent_drift":
                    return GenerationResult({
                        "focus_coherence": -3, "focus_drift": 3,
                        "verdict": "ask-to-clarify", "signal": "intent_ambiguous",
                        "brief": "Please clarify which prior frame should remain authoritative.",
                    })
                return super().generate(system, payload, schema)

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            AdaptiveEngine(FakeProvider(), store=store).run("establish frame", "drift-session")
            provider = ClarifyingProvider()
            result = AdaptiveEngine(provider, store=store).run("replace or extend it", "drift-session")
            self.assertEqual(result.verdict, "CLARIFY")
            self.assertEqual(provider.kinds[-1], "intent_drift")
            self.assertNotIn("generator", provider.kinds)

    def test_intent_brief_back_continues_tick_and_reaches_report(self) -> None:
        class BriefingProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.kinds = []

            def generate(self, system, payload, schema=None):
                self.kinds.append(payload.get("kind"))
                if payload.get("kind") == "intent_drift":
                    return GenerationResult({
                        "focus_coherence": -3, "focus_drift": 1,
                        "verdict": "brief-back", "signal": "intent_ambiguous",
                        "brief": "以下分析按同一目标下的两个并行子问题处理。",
                    })
                return super().generate(system, payload, schema)

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            AdaptiveEngine(FakeProvider(), store=store).run("establish frame", "brief-session")
            provider = BriefingProvider()
            result = AdaptiveEngine(provider, store=store).run(
                "compare both branches without changing the goal", "brief-session",
            )
        self.assertEqual(result.status, "completed")
        self.assertIn("generator", provider.kinds)
        self.assertIn("意图对齐", result.report)
        self.assertIn("两个并行子问题", result.report)

    def test_belief_revision_and_unresolved_tension_reenter_next_tick(self) -> None:
        class FeedbackProvider(FakeProvider):
            def generate(self, system, payload, schema=None):
                result = super().generate(system, payload, schema)
                if payload.get("kind") == "arbitrator":
                    result.data["unresolved_tension"] = {
                        "attack_headline": "boundary remains open", "attack_target": "elastic typed boundary",
                        "reason": "winner does not answer the boundary",
                    }
                if payload.get("kind") == "memory_encoder" and payload["workspace"]["state"].get("stm"):
                    prior = payload["workspace"]["state"]["stm"][0]
                    result.data["belief_revision"] = {
                        "conflicting_tick": prior["tick"], "old_summary": prior["W_t_summary"],
                        "reason": "new conclusion reverses the old boundary",
                    }
                return result

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            engine = AdaptiveEngine(FeedbackProvider(), store=store)
            engine.run("first belief", "feedback-session", max_model_calls=28)
            engine.run("reverse belief", "feedback-session", max_model_calls=28)
            state = store.load_adaptive_session("feedback-session")
            self.assertEqual(state["working_memory"]["reentrant_coalitions"][0]["type"], "belief_revision")
            self.assertEqual(
                state["working_memory"]["competition_log"][-1]["unresolved_tension"]["source_tick"], 2,
            )

    def test_dynamic_role_can_send_lateral_signal_and_history_is_visible(self) -> None:
        class DynamicLateralProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.history = None

            def generate(self, system, payload, schema=None):
                kind = payload.get("kind")
                if kind == "generator" and not payload.get("phase_input", {}).get("top_down_override"):
                    return GenerationResult({
                        "signal": {"relevance": -3, "headline": "no initial construction"},
                        "candidates": None,
                    })
                if kind == "pattern_detector":
                    self.history = payload["workspace"]["state"]["activation_history"]
                    return GenerationResult({
                        "signal": {"relevance": 3, "headline": "dynamic pattern"},
                        "patterns": {"headline": "dynamic pattern", "signals": [{
                            "pattern": "weak recurrence", "causal_kind": None, "confidence": "high",
                            "affected_component": "frame", "suggested_action": "inspect recurrence",
                            "evidence": "repeated boundary",
                        }]},
                    })
                if kind == "pattern_detector_lateral":
                    return GenerationResult({"lateral_signal": {
                        "target": "generator", "message": "construct from the repeated boundary", "urgency": "high",
                    }})
                return super().generate(system, payload, schema)

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            AdaptiveEngine(FakeProvider(), store=store).run("seed history", "dynamic-session")
            provider = DynamicLateralProvider()
            result = AdaptiveEngine(provider, store=store).run(
                "use dynamic history", "dynamic-session", max_model_calls=28,
            )
            self.assertTrue(provider.history)
            self.assertTrue(any(
                edge["source"] == "pattern_detector" and edge["edge_type"] == "lateral"
                for edge in result.cognitive_effects
            ))
            self.assertTrue(any(
                item["target"] == "generator" and item["responded"]
                for item in result.workspace["lateral"]["reactivations"]
            ))
            self.assertEqual(result.workspace["signals"]["activation_vector"][3], 1)
            self.assertIsNotNone(result.workspace["think"]["dimension_coverage"])

    def test_fifth_convergent_tick_emits_common_blindness_warning(self) -> None:
        from brain.lifecycle import LifecycleState

        class NoGrowthProvider(FakeProvider):
            def generate(self, system, payload, schema=None):
                result = super().generate(system, payload, schema)
                if payload.get("kind") == "generator_collision":
                    result.data["concessions"] = []
                    result.data["spawns"] = []
                if payload.get("kind") == "critic":
                    result.data["collision_raw"]["productive_collision"] = 0
                return result

        result = AdaptiveEngine(NoGrowthProvider()).run(
            "stable frame", lifecycle=LifecycleState("convergent", "active", 4), max_model_calls=28,
        )
        self.assertTrue(result.workspace["signals"]["convergent_streak_warning"])
        self.assertIn("共盲风险", result.report)

    def test_host_protocol_runs_complete_tick_without_model_sdk(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            executor = FakeProvider()
            state = start_host_run(store, "host-neutral cognition", "host-session")
            self.assertEqual(state["job"]["dispatch"]["mode"], "fresh_isolated_subagent_required")
            self.assertEqual(state["job"]["dispatch"]["protocol_version"], 3)
            seen_jobs = []
            while state["status"] == "waiting":
                job = state["job"]
                seen_jobs.append(job["job_id"])
                if job["kind"] == "retriever":
                    self.assertIn(
                        "native_external_retrieval", job["dispatch"]["required_capabilities"]
                    )
                generated = executor.generate(job["system"], job["payload"], job["schema"])
                state = submit_host_result(store, state["run_id"], job["job_id"], generated.data)
            self.assertEqual(state["status"], "completed")
            self.assertEqual(state["result"]["verdict"], "RESPONSE")
            self.assertEqual(len(seen_jobs), 21)
            self.assertEqual(len(seen_jobs), len(set(seen_jobs)))
            self.assertEqual(len(store.list_sleep_inputs("host-session")), 1)

    def test_old_pending_host_run_fails_with_explicit_protocol_version(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            state = start_host_run(store, "versioned cognition", "version-session")
            with sqlite3.connect(store.path) as db:
                db.execute(
                    "UPDATE model_host_runs SET protocol_version=1 WHERE run_id=?",
                    (state["run_id"],),
                )
            resumed = resume_host_run(store, state["run_id"])
        self.assertEqual(resumed["status"], "failed")
        self.assertIn("protocol version mismatch", resumed["result"]["error"])

    def test_invalid_host_response_remains_pending_for_retry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            state = start_host_run(store, "schema validation", "schema-session")
            job = state["job"]
            invalid = {"gate_decision": {
                "tick_type": "maybe", "inspiration_mode": False,
                "short_answer": "", "reason_code": "analysis_needed",
            }}
            with self.assertRaisesRegex(ValueError, "schema validation failed"):
                submit_host_result(store, state["run_id"], job["job_id"], invalid)
            with sqlite3.connect(store.path) as db:
                status = db.execute(
                    "SELECT status FROM model_host_jobs WHERE job_id=?", (job["job_id"],)
                ).fetchone()[0]
            self.assertEqual(status, "pending")
            valid = FakeProvider().generate(job["system"], job["payload"], job["schema"])
            resumed = submit_host_result(store, state["run_id"], job["job_id"], valid.data)
            self.assertEqual(resumed["status"], "waiting")

    def test_complete_isolated_tick_produces_collision_spawn(self) -> None:
        result = AdaptiveEngine(FakeProvider()).run("分析隔离架构", max_model_calls=21)
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.verdict, "RESPONSE")
        self.assertEqual(result.model_calls, 21)
        self.assertEqual(result.workspace["signals"]["collision_intensity"], 8)
        self.assertEqual(
            {item["source"] for item in result.workspace["think"]["collision_log"]["structural_collisions"]},
            {"frame_conflict", "spotlight_internal"},
        )
        self.assertEqual(result.workspace["think"]["collision_log"]["closure"], {
            "supplemental_attacks_answered": 2,
            "generator_spawns_challenged": 1,
            "bounded": True,
        })
        self.assertEqual(result.workspace["state"]["entropy"]["current_mode"], "divergent")
        self.assertTrue(any(
            item.get("dimension") == "emergent"
            for item in result.workspace["think"]["candidates"]
        ))
        collision_edges = [edge for edge in result.cognitive_effects if edge["edge_type"] == "collision"]
        self.assertEqual(len(collision_edges), 1)
        self.assertEqual(result.workspace["spotlight"]["collision_pair"]["tension_score"], 3)
        self.assertEqual(result.workspace["signals"]["activation_vector"], [1, 0, 0, 1, 1, 1, 1, 1, 1])
        self.assertEqual(result.workspace["lateral"]["signals"][0]["target"], "pattern_detector")
        self.assertTrue(result.workspace["lateral"]["reactivations"][0]["responded"])
        self.assertTrue(result.workspace["think"]["dimension_coverage"]["fusion_detected"])
        self.assertEqual(result.workspace["think"]["dimension_map"]["dimensions"][-1]["gravity"], "emergent")
        self.assertEqual(result.workspace["causal"]["validation"]["collider_detection"][0]["node"], "novelty loss")
        self.assertTrue(result.workspace["grounding"]["audit"]["assertions"][0]["status"] == "verified")
        self.assertEqual(result.workspace["grounding"]["audit"]["unverified"][0]["type"], "grounding_omission")
        self.assertEqual(result.workspace["memory"]["ltm_candidate"]["source_session"], "default")
        self.assertIsNotNone(result.report)
        self.assertIn("# ", result.report)
        self.assertEqual(result.workspace["report"]["final"], result.report)

    def test_evidence_scorer_routes_direct_belief_collision_to_generator(self) -> None:
        class ContradictingEvidenceProvider(FakeProvider):
            def generate(self, system, payload, schema=None):
                if payload.get("kind") == "retriever":
                    return GenerationResult({
                        "signal": {"relevance": 3, "headline": "new contrary evidence"},
                        "evidence": [{
                            "title": "contrary result", "source": "https://example.test/result",
                            "finding": "the prior conclusion fails", "direction": "oppose", "cue": "focus",
                        }],
                    })
                if payload.get("kind") == "evidence_scorer":
                    return GenerationResult({"assessment": [{
                        "evidence_index": 0, "evidence_relevance": 3,
                        "contradiction_score": 3, "contradicted_stm_index": 0,
                    }]})
                return super().generate(system, payload, schema)

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            state = {
                "tick": 1,
                "core_self": {"focus": "prior", "constraints": []},
                "entropy": {"current_mode": "divergent", "collision_fsm_state": "cold", "convergent_streak": 0},
                "working_memory": {
                    "stm": [{"tick": 1, "W_t_summary": "the prior conclusion holds"}],
                    "competition_log": [], "reentrant_coalitions": [], "collision_debris": [],
                    "prev_lateral_edges": [], "grounding_unverified": [], "activation_history": [],
                    "ltm_candidates": [],
                },
            }
            store.save_adaptive_session("belief", state)
            result = AdaptiveEngine(ContradictingEvidenceProvider(), store=store).run(
                "recheck the prior conclusion", "belief",
            )
        collision = result.workspace["evidence"]["collision_pair"]
        self.assertEqual(result.status, "completed")
        self.assertLessEqual(result.model_calls, 28)
        self.assertEqual(collision["conflict_type"], "evidence_vs_belief")
        self.assertTrue(result.workspace["grounding"]["audit"]["probe_triggered"])
        self.assertTrue(any(
            item["ref"] == "evidence:0"
            for item in result.workspace["grounding"]["audit"]["omissions"]
        ))
        self.assertIn("接地验证", result.report)
        self.assertFalse(any(
            edge["source"] == "evidence_scorer" for edge in result.cognitive_effects
        ))

    def test_constellation_injection_increments_access_count(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "brain.db"
            store = BrainStore(path)
            store.import_constellation({
                "nodes": [
                    {"node_id": "seed", "summary": "agent boundary", "community": 1},
                    {"node_id": "spark", "summary": "immune selection", "community": 2},
                ],
                "edges": [{
                    "source": "seed", "target": "spark", "edge_type": "REM_dream",
                    "strength": 0.8, "rationale": "remote analogy",
                }],
            })
            AdaptiveEngine(FakeProvider(), store=store).run(
                "agent boundary", "access", memory_seed_ids=["seed"],
            )
            with sqlite3.connect(path) as db:
                counts = dict(db.execute(
                    "SELECT node_id, access_count FROM constellation_node_meta"
                ).fetchall())
        self.assertEqual(counts, {"seed": 1, "spark": 1})

    def test_constellation_probe_reaches_generator_workspace(self) -> None:
        constellation = MemoryConstellation(
            [MemoryNode("seed", "agent isolation", 1), MemoryNode("spark", "immune antagonism", 2)],
            [MemoryEdge("seed", "spark", "REM_dream", 0.8, "selective pressure")],
        )
        result = AdaptiveEngine(FakeProvider(), constellation).run(
            "分析隔离架构", memory_seed_ids=["seed"], max_model_calls=21
        )
        probe = result.workspace["ltm"]["topological"][0]
        self.assertEqual(probe["memory_id"], "spark")
        self.assertTrue(probe["cross_community"])
        self.assertEqual(probe["seed_id"], "seed")
        self.assertEqual(result.workspace["evidence"]["signal"]["relevance"], 3)
        self.assertEqual(result.workspace["evidence"]["selected"][0]["source"], "LTM:seed")

    def test_budget_failure_is_explicit(self) -> None:
        result = AdaptiveEngine(FakeProvider()).run("分析隔离架构", max_model_calls=3)
        self.assertEqual(result.status, "failed")
        self.assertIn("budget exceeded", result.error)

    def test_response_state_is_available_to_next_tick(self) -> None:
        class CapturingFake(FakeProvider):
            def __init__(self):
                super().__init__()
                self.attention_payloads = []

            def generate(self, system, payload, schema=None):
                if payload.get("kind") == "attention_gate":
                    self.attention_payloads.append(payload)
                return super().generate(system, payload, schema)

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            provider = CapturingFake()
            engine = AdaptiveEngine(provider, store=store)
            first = engine.run("分析隔离架构", "session-a")
            second = engine.run("继续检查", "session-a")
            self.assertEqual(first.workspace["state"]["tick"], 1)
            self.assertEqual(second.workspace["state"]["tick"], 2)
            self.assertEqual(len(second.workspace["state"]["stm"]), 2)
            prior_reentry = provider.attention_payloads[1]["workspace"]["state"]["reentrant_coalitions"]
            self.assertTrue(prior_reentry)
            second_raw = provider.attention_payloads[1]["workspace"]["state"]["reentrant_coalitions"][0]["text"]
            self.assertIn("挑战回声", second_raw)

    def test_dmn_runs_only_for_convergent_peripheral(self) -> None:
        from brain.lifecycle import LifecycleState

        class PeripheralFake(FakeProvider):
            def generate(self, system, payload, schema=None):
                result = super().generate(system, payload, schema)
                if payload.get("kind") == "spotlight_scorer":
                    assessment = result.data["assessment"]
                    assessment["scores"][-1]["primary"] = 1
                return result

        result = AdaptiveEngine(PeripheralFake()).run(
            "converged frame", lifecycle=LifecycleState("convergent", "active", 1),
            max_model_calls=22,
        )
        self.assertEqual(result.status, "completed")
        self.assertIsNotNone(result.workspace["think"]["dmn_injection"])
        self.assertFalse(any(edge["source"] == "dmn" for edge in result.cognitive_effects))

    def test_think_more_preserves_cognitive_content(self) -> None:
        class ThinkMoreFake(FakeProvider):
            def generate(self, system, payload, schema=None):
                if payload.get("kind") == "arbitrator":
                    return GenerationResult({
                        "verdict": "THINK_MORE",
                        "W_t": {"title": "absolute claim", "summary": "not committed", "source": "candidate", "basis": "type magnitude risk"},
                        "GVU_Fitness_Score": 0.4,
                        "dcm": {"status": "triggered", "reason": "absolute claim may be scalar"},
                        "unresolved_tension": None,
                    }, {"total_tokens": 20})
                return super().generate(system, payload, schema)

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            AdaptiveEngine(FakeProvider(), store=store).run("first", "session-b")
            before = store.load_adaptive_session("session-b")
            result = AdaptiveEngine(ThinkMoreFake(), store=store).run("second", "session-b")
            after = store.load_adaptive_session("session-b")
            self.assertEqual(result.verdict, "THINK_MORE")
            self.assertIsNone(result.final)
            self.assertEqual(after["working_memory"]["stm"], before["working_memory"]["stm"])
            self.assertEqual(after["working_memory"]["competition_log"], before["working_memory"]["competition_log"])
            self.assertEqual(after["working_memory"]["collision_debris"], before["working_memory"]["collision_debris"])
            self.assertEqual(after["working_memory"]["reentrant_coalitions"][0]["type"], "dcm_challenge")
            self.assertEqual(len(store.list_sleep_inputs("session-b")), 1)

    def test_lateral_edges_and_activation_persist(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            result = AdaptiveEngine(FakeProvider(), store=store).run(
                "lateral tick", "session-l", max_model_calls=21
            )
            state = store.load_adaptive_session("session-l")
            self.assertEqual(state["working_memory"]["prev_lateral_edges"][0]["target"], "pattern_detector")
            self.assertEqual(state["working_memory"]["activation_history"][0]["vector"], result.workspace["signals"]["activation_vector"])

    def test_lateral_jobs_skip_when_no_structural_event_occurs(self) -> None:
        class QuietCollisionProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.kinds = []

            def generate(self, system, payload, schema=None):
                self.kinds.append(payload.get("kind"))
                result = super().generate(system, payload, schema)
                if payload.get("kind") == "spotlight_scorer":
                    result.data["assessment"]["relations"] = []
                if payload.get("kind") == "pd_phase0":
                    result.data["frame_assessment"]["proxy_metric"] = None
                    result.data["frame_assessment"]["proxy_risk"] = "none"
                if payload.get("kind") == "challenger":
                    result.data["signal"] = {"relevance": -3, "headline": "no structural attack"}
                    result.data["challenges"] = None
                if payload.get("kind") == "critic":
                    result.data["collision_raw"]["productive_collision"] = 0
                return result

        provider = QuietCollisionProvider()
        result = AdaptiveEngine(provider).run("stable bounded analysis")
        self.assertLess(result.model_calls, 14)
        self.assertEqual(result.workspace["signals"]["lateral_trigger_reasons"], [])
        self.assertFalse(any(kind and kind.endswith("_lateral") for kind in provider.kinds))

    def test_critic_reentry_runs_once(self) -> None:
        class ReentryFake(FakeProvider):
            def __init__(self):
                super().__init__()
                self.critic_calls = 0

            def generate(self, system, payload, schema=None):
                result = super().generate(system, payload, schema)
                if payload.get("kind") == "critic":
                    self.critic_calls += 1
                    if self.critic_calls == 1:
                        result.data["stats"]["variance"] = 4.0
                return result

        provider = ReentryFake()
        result = AdaptiveEngine(provider).run("force critic reentry", max_model_calls=24)
        self.assertEqual(result.status, "completed")
        self.assertEqual(provider.critic_calls, 2)
        self.assertEqual(result.model_calls, 24)
        self.assertTrue(result.workspace["think"]["re_entry_signal"]["completed"])
        reentry_edges = [edge for edge in result.cognitive_effects if edge["edge_type"] == "reentry"]
        self.assertEqual({edge["target"] for edge in reentry_edges}, {"generator", "challenger"})

    def test_repeated_template_reentry_is_cooled_down_across_ticks(self) -> None:
        class TemplateProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.kinds = []

            def generate(self, system, payload, schema=None):
                self.kinds.append(payload.get("kind"))
                if payload.get("kind") == "pattern_detector":
                    return GenerationResult({
                        "signal": {"relevance": 3, "headline": "same template"},
                        "patterns": {"headline": "same template", "signals": [{
                            "pattern": "template_concentration", "causal_kind": None,
                            "confidence": "high", "affected_component": "generator",
                            "suggested_action": "vary structure", "evidence": "same repeated frame",
                        }]},
                    })
                return super().generate(system, payload, schema)

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            provider = TemplateProvider()
            engine = AdaptiveEngine(provider, store=store)
            first = engine.run("inspect repeated frame", "cooldown")
            split = len(provider.kinds)
            second = engine.run("inspect repeated frame again", "cooldown")
        self.assertTrue(first.workspace["think"]["re_entry_signal"]["triggered"])
        self.assertFalse(second.workspace["think"]["re_entry_signal"]["triggered"])
        self.assertEqual(
            second.workspace["think"]["re_entry_signal"]["suppression_reason"],
            "cooldown_same_signal",
        )
        self.assertNotIn("generator_reentry", provider.kinds[split:])

    def test_grounding_failures_reach_next_tick_challenger_only(self) -> None:
        class CapturingFake(FakeProvider):
            def __init__(self):
                super().__init__()
                self.challenger_payloads = []

            def generate(self, system, payload, schema=None):
                if payload.get("kind") == "challenger":
                    self.challenger_payloads.append(payload)
                return super().generate(system, payload, schema)

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            provider = CapturingFake()
            engine = AdaptiveEngine(provider, store=store)
            engine.run("first", "session-grounding")
            engine.run("second", "session-grounding")
            feedback = provider.challenger_payloads[1]["workspace"]["state"]["grounding_unverified"]
            self.assertEqual(feedback[0]["type"], "grounding_omission")
            self.assertEqual(provider.challenger_payloads[0]["workspace"]["state"]["grounding_unverified"], [])

    def test_pre_tick_skip_is_one_call_and_preserves_cognitive_memory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            engine = AdaptiveEngine(FakeProvider(), store=store)
            engine.run("first active tick", "session-skip")
            before = store.load_adaptive_session("session-skip")
            result = engine.run("你好", "session-skip")
            after = store.load_adaptive_session("session-skip")
            self.assertEqual(result.status, "completed")
            self.assertEqual(result.model_calls, 1)
            self.assertEqual(result.workspace["signals"]["tick_type"], "skip")
            self.assertEqual(result.workspace["signals"]["activation_vector"], [1, 0, 0, 0, 0, 0, 0, 0, 0])
            self.assertEqual(after["working_memory"], before["working_memory"])
            self.assertEqual(after["tick"], before["tick"] + 1)
            self.assertEqual(len(store.list_sleep_inputs("session-skip")), 1)

    def test_heartbeat_activates_after_three_collisionless_competitions(self) -> None:
        class NoSpotlightCollisionFake(FakeProvider):
            def __init__(self):
                super().__init__()
                self.challenger_payloads = []

            def generate(self, system, payload, schema=None):
                result = super().generate(system, payload, schema)
                if payload.get("kind") == "spotlight_scorer":
                    result.data["assessment"]["relations"] = []
                if payload.get("kind") == "pd_phase0":
                    result.data["frame_assessment"]["proxy_metric"] = None
                    result.data["frame_assessment"]["proxy_risk"] = "none"
                if payload.get("kind") == "challenger":
                    self.challenger_payloads.append(payload)
                return result

        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            provider = NoSpotlightCollisionFake()
            engine = AdaptiveEngine(provider, store=store)
            for index in range(3):
                engine.run(f"active-{index}", "session-heartbeat")
            result = engine.run("active-3", "session-heartbeat")
            self.assertTrue(result.workspace["signals"]["heartbeat_active"])
            self.assertIn("heartbeat_instruction", provider.challenger_payloads[-1]["phase_input"])
            self.assertTrue(any(edge["edge_type"] == "heartbeat" for edge in result.cognitive_effects))
            self.assertIn(
                "heartbeat",
                {item["source"] for item in result.workspace["think"]["collision_log"]["structural_collisions"]},
            )

    def test_persistent_constellation_is_loaded_read_only_by_tick(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            store.import_constellation({
                "nodes": [
                    {"node_id": "seed", "summary": "agent isolation", "community": 1},
                    {"node_id": "spark", "summary": "immune antagonism", "community": 2},
                ],
                "edges": [{
                    "source": "seed", "target": "spark", "edge_type": "REM_dream",
                    "strength": 0.8, "rationale": "selective pressure",
                }],
            })
            result = AdaptiveEngine(FakeProvider(), store=store).run(
                "agent isolation topology", "session-star"
            )
            self.assertEqual(result.workspace["ltm"]["seed_ids"], ["seed"])
            self.assertEqual(result.workspace["ltm"]["topological"][0]["memory_id"], "spark")
            self.assertTrue(result.workspace["ltm"]["topological"][0]["cross_community"])

    def test_dynamic_roles_select_out_without_content_or_causal_chain(self) -> None:
        class NoReactivationFake(FakeProvider):
            def __init__(self):
                super().__init__()
                self.kinds = []

            def generate(self, system, payload, schema=None):
                self.kinds.append(payload.get("kind"))
                if payload.get("kind") == "generator_lateral":
                    return GenerationResult({
                        "revised_candidates": None, "lateral_signal": None,
                    }, {"total_tokens": 20})
                return super().generate(system, payload, schema)

        provider = NoReactivationFake()
        result = AdaptiveEngine(provider).run("dynamic roles may remain silent")
        self.assertEqual(result.status, "completed")
        self.assertIsNone(result.workspace["evidence"]["raw"])
        self.assertIsNone(result.workspace["think"]["patterns"])
        self.assertEqual(result.workspace["evidence"]["selected"], [])
        self.assertEqual(result.workspace["signals"]["activation_vector"], [1, 0, 0, 1, 1, 0, 1, 0, 1])
        self.assertIsNone(result.workspace["causal"]["validation"])
        self.assertNotIn("causal_validator", provider.kinds)

    def test_response_atomically_publishes_versioned_sleep_input_and_story(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            result = AdaptiveEngine(FakeProvider(), store=store).run("publish memory", "session-outbox")
            pending = store.list_sleep_inputs("session-outbox")
            story = store.list_story("session-outbox")
            state = store.load_adaptive_session("session-outbox")
            self.assertEqual(result.status, "completed")
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["schema_version"], 1)
            self.assertEqual(pending[0]["payload"]["story"]["tick"], 1)
            self.assertEqual(pending[0]["payload"]["ltm_candidate"]["source_session"], "session-outbox")
            self.assertEqual(story[0]["episodic_metadata"]["replay_priority"], 0.85)
            self.assertEqual(state["working_memory"]["ltm_candidates"][0]["tick"], 1)

    def test_severe_fragmentation_feedback_forces_divergent_input_mode(self) -> None:
        from brain.lifecycle import LifecycleState

        class CapturingFake(FakeProvider):
            def __init__(self):
                super().__init__()
                self.gate_payload = None

            def generate(self, system, payload, schema=None):
                if payload.get("kind") == "pre_tick_gate":
                    self.gate_payload = payload
                return super().generate(system, payload, schema)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "brain.db"
            store = BrainStore(path)
            with sqlite3.connect(path) as db:
                db.execute("""
                    CREATE TABLE fragmentation_reports(
                        id INTEGER PRIMARY KEY, run_id TEXT, report_json TEXT, created_at TEXT
                    )
                """)
                db.execute(
                    "INSERT INTO fragmentation_reports VALUES (1, 'sleep-x', ?, 'now')",
                    (json.dumps({"status": "severely_fragmented", "num_communities": 3}),),
                )
            provider = CapturingFake()
            result = AdaptiveEngine(provider, store=store).run(
                "fragmented graph", "fragmented-session",
                lifecycle=LifecycleState("convergent", "active", 2),
            )
            self.assertEqual(result.status, "completed")
            self.assertTrue(result.workspace["signals"]["fragmentation_override"])
            self.assertEqual(
                provider.gate_payload["workspace"]["state"]["entropy"]["current_mode"], "divergent"
            )

    def test_severe_fragmentation_injects_volatile_cross_community_probe(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "brain.db"
            store = BrainStore(path)
            store.import_constellation({
                "nodes": [
                    {"node_id": "seed", "summary": "agent boundary", "community": 1, "importance": 0.7},
                    {"node_id": "remote", "summary": "immune selection", "community": 2, "importance": 0.9},
                ],
                "edges": [],
            })
            with sqlite3.connect(path) as db:
                db.execute("""
                    CREATE TABLE fragmentation_reports(
                        id INTEGER PRIMARY KEY, run_id TEXT, report_json TEXT, created_at TEXT
                    )
                """)
                db.execute(
                    "INSERT INTO fragmentation_reports VALUES (1, 'sleep-y', ?, 'now')",
                    (json.dumps({"status": "severely_fragmented", "num_communities": 2}),),
                )
            result = AdaptiveEngine(FakeProvider(), store=store).run(
                "agent boundary", "probe-session", memory_seed_ids=["seed"],
            )
            probe = result.workspace["ltm"]["topological"][0]
            self.assertEqual(probe["memory_id"], "remote")
            self.assertEqual(probe["edge_type"], "diversity_probe")
            self.assertEqual(store.load_constellation().edges, [])


if __name__ == "__main__":
    unittest.main()
