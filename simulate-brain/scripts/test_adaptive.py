from __future__ import annotations

import unittest
import tempfile
import json
import sqlite3
from pathlib import Path

from brain import AdaptiveEngine, BrainStore, FakeProvider
from brain.providers import GenerationResult
from brain.topology import MemoryConstellation, MemoryEdge, MemoryNode
from brain.host import start_host_run, submit_host_result


class AdaptiveEngineTests(unittest.TestCase):
    def test_host_protocol_runs_complete_tick_without_model_sdk(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            executor = FakeProvider()
            state = start_host_run(store, "host-neutral cognition", "host-session")
            seen_jobs = []
            while state["status"] == "waiting":
                job = state["job"]
                seen_jobs.append(job["job_id"])
                generated = executor.generate(job["system"], job["payload"], job["schema"])
                state = submit_host_result(store, state["run_id"], job["job_id"], generated.data)
            self.assertEqual(state["status"], "completed")
            self.assertEqual(state["result"]["verdict"], "RESPONSE")
            self.assertEqual(len(seen_jobs), 21)
            self.assertEqual(len(seen_jobs), len(set(seen_jobs)))
            self.assertEqual(len(store.list_sleep_inputs("host-session")), 1)

    def test_complete_isolated_tick_produces_collision_spawn(self) -> None:
        result = AdaptiveEngine(FakeProvider()).run("分析隔离架构", max_model_calls=21)
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.verdict, "RESPONSE")
        self.assertEqual(result.model_calls, 21)
        self.assertEqual(result.workspace["signals"]["collision_intensity"], 2)
        self.assertEqual(result.workspace["state"]["entropy"]["current_mode"], "divergent")
        self.assertTrue(any(
            item.get("dimension") == "emergent"
            for item in result.workspace["think"]["candidates"]
        ))
        collision_edges = [edge for edge in result.cognitive_topology if edge["edge_type"] == "collision"]
        self.assertEqual(len(collision_edges), 2)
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
        self.assertEqual(result.workspace["evidence"]["selected"][0]["source"], "LTM")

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
        self.assertTrue(any(edge["source"] == "dmn" for edge in result.cognitive_topology))

    def test_think_more_preserves_cognitive_content(self) -> None:
        class ThinkMoreFake(FakeProvider):
            def generate(self, system, payload, schema=None):
                if payload.get("kind") == "arbitrator":
                    return GenerationResult({
                        "verdict": "THINK_MORE",
                        "W_t": {"title": "absolute claim", "summary": "not committed", "source": "candidate", "basis": "type magnitude risk"},
                        "GVU_Fitness_Score": 0.4,
                        "dcm": {"status": "triggered", "reason": "absolute claim may be scalar"},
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
        reentry_edges = [edge for edge in result.cognitive_topology if edge["edge_type"] == "reentry"]
        self.assertEqual({edge["target"] for edge in reentry_edges}, {"generator", "challenger"})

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
            self.assertTrue(any(edge["edge_type"] == "heartbeat" for edge in result.cognitive_topology))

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
