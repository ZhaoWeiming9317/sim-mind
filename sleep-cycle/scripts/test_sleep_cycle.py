from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from cycle import FakeProvider, SleepCycleEngine, SleepStore
from cycle.providers import GenerationResult
from cycle.community import detect_communities
from cycle.host import start_host_run, submit_host_result


def payload(session: str, tick: int, summary: str | None, replay: float = 0.8) -> dict:
    candidate = None if summary is None else {
        "tick": tick, "summary": summary, "reason": "reusable",
        "source_refs": ["candidate:0"], "source_session": session,
    }
    return {
        "schema_version": 1, "session_id": session, "tick": tick,
        "stm_entry": {"tick": tick, "W_t_summary": summary or "transient"},
        "story": {
            "tick": tick, "episodic_metadata": {"replay_priority": replay},
        },
        "ltm_candidate": candidate, "competition_log": [], "collision_debris": [],
        "activation_history": [],
        "grounding_audit": {
            "assertions": [{"status": "verified", "support_refs": ["candidate:0"]}],
        },
    }


class SleepCycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "brain.db"
        self.store = SleepStore(self.path)

    def tearDown(self) -> None:
        self.directory.cleanup()

    def enqueue(self, document: dict) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("""
                INSERT INTO sleep_outbox(
                    session_id, tick, schema_version, payload_json, status, created_at
                ) VALUES (?, ?, 1, ?, 'pending', ?)
            """, (document["session_id"], document["tick"], json.dumps(document), now))

    def test_dry_run_neither_consumes_input_nor_writes_graph(self) -> None:
        self.enqueue(payload("s", 1, "typed isolation boundary"))
        result = SleepCycleEngine(self.store).run(dry_run=True)
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.candidate_count, 1)
        self.assertEqual(self.store.inspect()["counts"]["pending"], 1)
        self.assertEqual(self.store.inspect()["counts"]["nodes"], 0)

    def test_plan_has_no_claim_or_host_job_side_effect(self) -> None:
        self.enqueue(payload("s", 1, "typed isolation boundary"))
        plan = SleepCycleEngine(self.store).plan()
        self.assertEqual(plan["status"], "planned")
        self.assertEqual(plan["nrem_nodes"], 1)
        with sqlite3.connect(self.path) as db:
            claim = db.execute("SELECT claimed_by FROM sleep_outbox").fetchone()[0]
            host_tables = db.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='model_host_jobs'"
            ).fetchone()[0]
        self.assertIsNone(claim)
        self.assertEqual(host_tables, 0)

    def test_sleep_batch_claim_prevents_duplicate_work(self) -> None:
        self.enqueue(payload("s", 1, "typed isolation boundary"))
        self.assertEqual(len(self.store.claim_pending("run-a")), 1)
        self.enqueue(payload("s", 2, "new input after first claim"))
        self.assertEqual(len(self.store.claim_pending("run-a")), 1)
        self.assertEqual(len(self.store.claim_pending("run-b")), 1)
        self.store.release_claim("run-a")
        self.assertEqual(len(self.store.claim_pending("run-c")), 1)

    def test_nrem_atomically_builds_nodes_edge_and_consumes_inputs(self) -> None:
        self.enqueue(payload("s", 1, "typed isolation boundary", 0.9))
        self.enqueue(payload("s", 2, "controlled topology probe", 0.7))
        result = SleepCycleEngine(self.store).run()
        counts = self.store.inspect()["counts"]
        self.assertEqual(result.status, "completed")
        self.assertEqual(counts, {"pending": 0, "consumed": 2, "nodes": 2, "edges": 1})
        with sqlite3.connect(self.path) as db:
            edge = db.execute("SELECT edge_type, strength FROM constellation_edges").fetchone()
        self.assertEqual(edge[0], "related_to")
        self.assertGreater(edge[1], 0.02)
        self.assertLessEqual(edge[1], 0.4)

    def test_activation_history_restores_bounded_causal_density_bridge(self) -> None:
        first = payload("cd", 1, "first selected memory")
        second = payload("cd", 2, "second selected memory")
        first["activation_history"] = [{"tick": 1, "vector": [1, 0, 0, 1, 0, 0, 1, 0, 1]}]
        second["activation_history"] = first["activation_history"] + [{
            "tick": 2, "vector": [1, 1, 0, 1, 1, 0, 1, 0, 1],
        }]
        self.enqueue(first)
        self.enqueue(second)
        self.enqueue(payload("cd", 3, "third memory without activation vector"))
        result = SleepCycleEngine(self.store).run()
        report = result.patch["causal_density"]
        self.assertEqual(report["transition_count"], 1)
        self.assertEqual(report["strategy"], "local_endpoint_activation")
        self.assertEqual(len(report["applied_edges"]), 1)
        self.assertGreater(report["applied_edges"][0]["boost"], 0)
        self.assertTrue(any(edge["from"] == "generator" for edge in report["edges"]))
        phase1 = [edge for edge in result.patch["edges"] if "Phase I" in edge["rationale"]]
        self.assertEqual(len(phase1), 2)
        self.assertIn("cd_boost=0.100", phase1[0]["rationale"])
        self.assertIn("cd_boost=0.000", phase1[1]["rationale"])

    def test_phase2_adds_distinct_transition_reinforcement(self) -> None:
        self.enqueue(payload("phase2", 1, "high priority memory", 0.9))
        self.enqueue(payload("phase2", 2, "medium priority memory", 0.4))
        result = SleepCycleEngine(self.store).run()
        phase_edges = [
            edge for edge in result.patch["edges"]
            if edge["edge_type"] == "related_to"
        ]
        self.assertTrue(result.patch["phase2_activated"])
        self.assertEqual(len(phase_edges), 2)
        self.assertTrue(any("Phase II" in edge["rationale"] for edge in phase_edges))

    def test_duplicate_memory_reinforces_one_node_and_tracks_both_sessions(self) -> None:
        self.enqueue(payload("a", 1, "preserve role isolation"))
        SleepCycleEngine(self.store).run()
        self.enqueue(payload("b", 1, "preserve role isolation"))
        SleepCycleEngine(self.store).run()
        with sqlite3.connect(self.path) as db:
            nodes = db.execute("SELECT COUNT(*) FROM constellation_nodes").fetchone()[0]
            repetitions = db.execute("SELECT repetition FROM constellation_node_meta").fetchone()[0]
            occurrences = db.execute("SELECT COUNT(*) FROM constellation_occurrences").fetchone()[0]
        self.assertEqual(nodes, 1)
        self.assertEqual(repetitions, 2)
        self.assertEqual(occurrences, 2)

    def test_transient_response_is_consumed_without_graph_mutation(self) -> None:
        self.enqueue(payload("s", 1, None))
        result = SleepCycleEngine(self.store).run()
        self.assertEqual(result.candidate_count, 0)
        self.assertEqual(self.store.inspect()["counts"]["consumed"], 1)
        self.assertEqual(self.store.inspect()["counts"]["nodes"], 0)

    def test_unknown_schema_or_forged_pointer_fails_without_consuming(self) -> None:
        unknown = payload("s", 1, "future memory")
        unknown["schema_version"] = 2
        self.enqueue(unknown)
        first = SleepCycleEngine(self.store).run()
        self.assertEqual(first.status, "failed")
        self.assertEqual(self.store.inspect()["counts"]["pending"], 1)

        with sqlite3.connect(self.path) as db:
            db.execute("DELETE FROM sleep_outbox")
        forged = payload("s", 2, "forged memory")
        forged["ltm_candidate"]["source_refs"] = ["invented:9"]
        self.enqueue(forged)
        second = SleepCycleEngine(self.store).run()
        self.assertEqual(second.status, "failed")
        self.assertEqual(self.store.inspect()["counts"]["pending"], 1)
        self.assertEqual(self.store.inspect()["counts"]["nodes"], 0)

    def test_rem_dream_connects_remote_endpoints_after_isolated_judgment(self) -> None:
        class RecordingProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.payloads = []

            def generate(self, system, phase_payload, schema):
                self.payloads.append(phase_payload)
                return super().generate(system, phase_payload, schema)

        for tick, summary in enumerate((
            "typed agent boundary", "adversarial collision pressure", "immune memory selection",
        ), 1):
            self.enqueue(payload("dream", tick, summary))
        provider = RecordingProvider()
        result = SleepCycleEngine(self.store, provider).run()
        with sqlite3.connect(self.path) as db:
            edge_types = [row[0] for row in db.execute("SELECT edge_type FROM constellation_edges")]
        self.assertEqual(result.model_calls, 2)
        self.assertEqual(result.rem_hypotheses, 1)
        self.assertEqual(result.rem_edges, 1)
        self.assertEqual(edge_types.count("related_to"), 2)
        self.assertEqual(edge_types.count("REM_dream"), 1)
        self.assertIn("episodic_context", provider.payloads[0])
        self.assertGreaterEqual(len(provider.payloads[0]["probes"][0]["traverse_paths"][0]), 3)
        self.assertNotIn("episodic_context", provider.payloads[1])
        self.assertNotIn("probes", provider.payloads[1])
        self.assertIn("endpoint_catalog", provider.payloads[1])

    def test_host_protocol_completes_rem_without_model_sdk(self) -> None:
        for tick, summary in enumerate((
            "typed agent boundary", "adversarial collision pressure", "immune memory selection",
        ), 1):
            self.enqueue(payload("host", tick, summary))
        executor = FakeProvider()
        state = start_host_run(self.store)
        self.assertEqual(state["job"]["dispatch"]["mode"], "fresh_isolated_subagent_required")
        jobs = []
        while state["status"] == "waiting":
            job = state["job"]
            jobs.append(job["kind"])
            response = executor.generate(job["system"], job["payload"], job["schema"])
            state = submit_host_result(self.store, state["run_id"], job["job_id"], response.data)
        self.assertEqual(state["status"], "completed")
        self.assertEqual(jobs, ["rem_dream", "rem_judge"])
        self.assertEqual(state["result"]["rem_edges"], 1)

    def test_host_protocol_exposes_one_bounded_reentry_pair(self) -> None:
        for tick, summary in enumerate(("first memory", "middle bridge", "remote memory"), 1):
            self.enqueue(payload("host-retry", tick, summary))
        executor = FakeProvider()
        state = start_host_run(self.store)
        jobs = []
        while state["status"] == "waiting":
            job = state["job"]
            jobs.append(job["kind"])
            response = executor.generate(job["system"], job["payload"], job["schema"])
            if job["kind"] == "rem_judge" and not job["payload"].get("final_round"):
                for item in response.data["assessments"]:
                    item["semantic_plausibility"] = -3
                    item["dh_reason"] = "retry with a path-grounded rationale"
            state = submit_host_result(self.store, state["run_id"], job["job_id"], response.data)
        self.assertEqual(jobs, ["rem_dream", "rem_judge", "rem_dream", "rem_judge"])
        self.assertEqual(state["result"]["rem_reentry_rounds"], 1)

    def test_judge_rejection_keeps_nrem_but_writes_no_dream_edge(self) -> None:
        class RejectingProvider(FakeProvider):
            def generate(self, system, phase_payload, schema):
                result = super().generate(system, phase_payload, schema)
                if phase_payload["kind"] == "rem_judge":
                    for item in result.data["assessments"]:
                        item["semantic_plausibility"] = -3
                        item["novelty"] = -3
                        item["actionability"] = -3
                        item["dh_reason"] = "the proposed relation is not endpoint-grounded"
                return result

        for tick, summary in enumerate(("alpha boundary", "beta pressure", "gamma memory"), 1):
            self.enqueue(payload("reject", tick, summary))
        result = SleepCycleEngine(self.store, RejectingProvider()).run()
        with sqlite3.connect(self.path) as db:
            dream_count = db.execute(
                "SELECT COUNT(*) FROM constellation_edges WHERE edge_type='REM_dream'"
            ).fetchone()[0]
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.rem_edges, 0)
        self.assertEqual(result.rem_reentry_rounds, 1)
        self.assertEqual(result.model_calls, 4)
        self.assertEqual(dream_count, 0)
        self.assertEqual(self.store.inspect()["counts"]["consumed"], 3)

    def test_reentry_can_replace_rejected_dream_once(self) -> None:
        class RetryProvider(FakeProvider):
            def generate(self, system, phase_payload, schema):
                result = super().generate(system, phase_payload, schema)
                if phase_payload["kind"] == "rem_judge" and not phase_payload.get("final_round"):
                    for item in result.data["assessments"]:
                        item["semantic_plausibility"] = -3
                        item["dh_reason"] = "first rationale was too weak"
                return result

        for tick, summary in enumerate(("alpha frame", "beta boundary", "gamma response"), 1):
            self.enqueue(payload("retry", tick, summary))
        result = SleepCycleEngine(self.store, RetryProvider()).run()
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.model_calls, 4)
        self.assertEqual(result.rem_reentry_rounds, 1)
        self.assertEqual(result.rem_edges, 1)
        self.assertIn("[re-entry]", result.patch["edges"][-1]["rationale"])

    def test_accepted_contradiction_writes_contradicts_edge(self) -> None:
        class ContradictionProvider(FakeProvider):
            def generate(self, system, phase_payload, schema):
                result = super().generate(system, phase_payload, schema)
                if phase_payload["kind"] == "rem_dream":
                    for item in result.data["hypotheses"]:
                        item["association_type"] = "contradicts"
                return result

        for tick, summary in enumerate(("policy increases output", "boundary condition", "policy lowers output"), 1):
            self.enqueue(payload("contradiction", tick, summary))
        result = SleepCycleEngine(self.store, ContradictionProvider()).run()
        self.assertTrue(any(edge["edge_type"] == "contradicts" for edge in result.patch["edges"]))

    def test_dreamer_cannot_alter_probe_endpoints(self) -> None:
        class ForgingProvider(FakeProvider):
            def generate(self, system, phase_payload, schema):
                result = super().generate(system, phase_payload, schema)
                if phase_payload["kind"] == "rem_dream":
                    result.data["hypotheses"][0]["to_id"] = "invented-node"
                return result

        for tick, summary in enumerate(("one frame", "two conflict", "three memory"), 1):
            self.enqueue(payload("forge", tick, summary))
        result = SleepCycleEngine(self.store, ForgingProvider()).run()
        self.assertEqual(result.status, "failed")
        self.assertIn("altered probe endpoints", result.error)
        self.assertEqual(self.store.inspect()["counts"]["pending"], 3)
        self.assertEqual(self.store.inspect()["counts"]["nodes"], 0)

    def test_collision_replay_creates_collision_dream_edge(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO constellation_nodes VALUES ('loser', 'discarded cache strategy', 1, 0.7)"
            )
            db.execute(
                "INSERT INTO constellation_node_meta VALUES ('loser', 'old', 1, 1, 0, ?, ?, 0)",
                (now, now),
            )
            db.execute(
                "INSERT INTO constellation_occurrences VALUES ('loser', 'old', 1, ?)", (now,)
            )
        document = payload("replay", 1, "typed isolation winner")
        document["competition_log"] = [{
            "discarded": [{"item": "discarded cache strategy", "elimination_energy": 0.9}],
        }]
        self.enqueue(document)
        result = SleepCycleEngine(self.store, FakeProvider()).run()
        with sqlite3.connect(self.path) as db:
            types = [row[0] for row in db.execute("SELECT edge_type FROM constellation_edges")]
        self.assertEqual(result.rem_edges, 1)
        self.assertEqual(types, ["collision_dream"])

    def test_rem_budget_fails_before_provider_call(self) -> None:
        for tick, summary in enumerate(("a frame", "b conflict", "c memory"), 1):
            self.enqueue(payload("budget", tick, summary))
        provider = FakeProvider()
        result = SleepCycleEngine(self.store, provider).run(max_model_calls=1)
        self.assertEqual(result.status, "failed")
        self.assertEqual(provider.calls, 0)
        self.assertEqual(self.store.inspect()["counts"]["pending"], 3)

    def test_weighted_community_detection_finds_fragmented_clusters(self) -> None:
        nodes = [{"node_id": name} for name in "abcd"]
        edges = [
            {"source": "a", "target": "b", "strength": 0.4},
            {"source": "c", "target": "d", "strength": 0.4},
            {"source": "b", "target": "c", "strength": 0.02},
        ]
        report = detect_communities(nodes, edges)
        self.assertEqual(report["status"], "fragmented")
        self.assertEqual(report["num_communities"], 2)
        self.assertEqual(report["community_assignments"]["a"], report["community_assignments"]["b"])
        self.assertNotEqual(report["community_assignments"]["a"], report["community_assignments"]["c"])

    def test_three_separate_clusters_report_severe_fragmentation(self) -> None:
        nodes = [{"node_id": name} for name in "abcdef"]
        edges = [
            {"source": "a", "target": "b", "strength": 0.4},
            {"source": "c", "target": "d", "strength": 0.4},
            {"source": "e", "target": "f", "strength": 0.4},
        ]
        report = detect_communities(nodes, edges)
        self.assertEqual(report["status"], "severely_fragmented")
        self.assertEqual(report["num_communities"], 3)

    def test_low_value_stale_isolated_node_is_forgotten_before_rem(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO constellation_nodes VALUES ('stale', 'obsolete transient', NULL, 0.2)")
            db.execute(
                "INSERT INTO constellation_node_meta VALUES ('stale', 'old', 1, 1, 0, ?, ?, 2)",
                (now, now),
            )
            db.execute("INSERT INTO constellation_occurrences VALUES ('stale', 'old', 1, ?)", (now,))
        provider = FakeProvider()
        result = SleepCycleEngine(self.store, provider).run()
        self.assertEqual(result.nodes_forgotten, 1)
        self.assertEqual(provider.calls, 0)
        self.assertEqual(self.store.inspect()["counts"]["nodes"], 0)

    def test_severe_fragmentation_protects_stale_isolated_nodes(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            for node_id in "abcd":
                db.execute(
                    "INSERT INTO constellation_nodes VALUES (?, ?, NULL, 0.15)",
                    (node_id, f"isolated memory {node_id}"),
                )
                db.execute(
                    "INSERT INTO constellation_node_meta VALUES (?, 'old', 1, 1, 0, ?, ?, 2)",
                    (node_id, now, now),
                )
        result = SleepCycleEngine(self.store, FakeProvider()).run()
        self.assertEqual(result.nodes_forgotten, 0)
        self.assertEqual(result.patch["forgetting_policy"]["stale_min"], 5)
        self.assertTrue(set(result.patch["isolated_nodes_log"]).isdisjoint(result.patch["remove_nodes"]))
        self.assertEqual(result.patch["fragmentation_report"]["num_nodes"], 4)

    def test_strong_edge_protects_stale_low_value_nodes(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            for node_id in ("x", "y"):
                db.execute(
                    "INSERT INTO constellation_nodes VALUES (?, ?, NULL, 0.2)",
                    (node_id, f"memory {node_id}"),
                )
                db.execute(
                    "INSERT INTO constellation_node_meta VALUES (?, 'old', 1, 1, 0, ?, ?, 2)",
                    (node_id, now, now),
                )
            db.execute("INSERT INTO constellation_edges VALUES ('x', 'y', 'related_to', 0.2, 'strong')")
        result = SleepCycleEngine(self.store, FakeProvider()).run()
        self.assertEqual(result.nodes_forgotten, 0)
        self.assertEqual(self.store.inspect()["counts"]["nodes"], 2)
        self.assertIsNotNone(self.store.inspect()["fragmentation"])


if __name__ == "__main__":
    unittest.main()
