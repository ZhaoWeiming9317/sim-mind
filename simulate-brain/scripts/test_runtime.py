from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from brain import BrainEngine, BrainStore, FakeProvider
from brain.models import Route, RunStatus
from brain.routing import route_query


class RoutingTests(unittest.TestCase):
    def test_simple_task_is_direct(self) -> None:
        decision = route_query("你好")
        self.assertEqual(decision.route, Route.DIRECT)
        self.assertFalse(decision.review)

    def test_complex_task_is_deliberate_and_reviewed(self) -> None:
        decision = route_query("分析并对比这两个架构的设计权衡")
        self.assertEqual(decision.route, Route.DELIBERATE)
        self.assertTrue(decision.review)

    def test_evidence_request_retrieves(self) -> None:
        decision = route_query("查找当前记忆并给出来源")
        self.assertEqual(decision.route, Route.RETRIEVE)
        self.assertTrue(decision.review)


class EngineTests(unittest.TestCase):
    def test_run_persists_trace_and_memory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            provider = FakeProvider()
            record = BrainEngine(provider, store).run("分析这个设计", "s1", "always")
            self.assertEqual(record.status, RunStatus.COMPLETED)
            self.assertEqual(record.model_calls, 2)
            self.assertEqual(provider.calls, 2)
            self.assertEqual(record.usage["total_tokens"], 40)
            self.assertIsNotNone(record.duration_ms)
            inspected = store.inspect(record.run_id)
            self.assertIsNotNone(inspected)
            self.assertEqual(inspected["events"][-1]["kind"], "completed")
            self.assertEqual(len(store.recent_memories("s1")), 1)

    def test_retrieval_uses_prior_session_memory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            engine = BrainEngine(FakeProvider(), store)
            engine.run("first fact", "s1", "never")
            record = engine.run("检索历史记忆", "s1", "never")
            self.assertEqual(record.status, RunStatus.COMPLETED)
            self.assertEqual(len(record.evidence), 1)

    def test_model_call_budget_skips_review(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            record = BrainEngine(FakeProvider(), store).run(
                "分析并对比这两个架构", "s1", "always", max_model_calls=1
            )
            self.assertEqual(record.status, RunStatus.COMPLETED)
            self.assertEqual(record.model_calls, 1)
            self.assertIn("review_skipped_budget", record.reasons)

    def test_constellation_import_rejects_dangling_or_unknown_edges(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = BrainStore(Path(directory) / "brain.db")
            with self.assertRaises(ValueError):
                store.import_constellation({
                    "nodes": [{"node_id": "a", "summary": "a"}],
                    "edges": [{
                        "source": "a", "target": "missing", "edge_type": "REM_dream",
                        "strength": 0.5,
                    }],
                })
            with self.assertRaises(ValueError):
                store.import_constellation({
                    "nodes": [{"node_id": "a", "summary": "a"}, {"node_id": "b", "summary": "b"}],
                    "edges": [{
                        "source": "a", "target": "b", "edge_type": "observability_trace",
                        "strength": 0.5,
                    }],
                })


if __name__ == "__main__":
    unittest.main()
