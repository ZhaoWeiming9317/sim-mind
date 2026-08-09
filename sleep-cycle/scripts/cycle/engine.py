from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from agent_host import PendingModelJob

from .models import SleepResult
from .nrem import build_nrem_patch
from .store import SleepStore
from .providers import FakeProvider, ModelProvider
from .rem import build_rem_probes, run_rem
from .community import detect_communities, project_graph
from .forgetting import plan_forgetting
from .causal_density import analyze_activation_history


class SleepCycleEngine:
    def __init__(self, store: SleepStore, provider: ModelProvider | None = None) -> None:
        self.store = store
        self.provider = provider or FakeProvider()

    def run(
        self, session_id: str | None = None, limit: int = 100, dry_run: bool = False,
        max_model_calls: int = 4, claim_id: str | None = None,
    ) -> SleepResult:
        run_id = claim_id or f"sleep-{uuid.uuid4().hex[:12]}"
        try:
            inputs = (
                self.store.pending(session_id, limit) if dry_run
                else self.store.claim_pending(run_id, session_id, limit)
            )
            prepared = self._prepare(inputs)
            existing_nodes, existing_edges = prepared["existing_nodes"], prepared["existing_edges"]
            patch, probes = prepared["patch"], prepared["probes"]
            if probes and max_model_calls < 2:
                raise RuntimeError("REM model-call budget exceeded")
            episodic_context = [item["payload"].get("story", {}) for item in inputs]
            rem_edges, hypotheses, calls, reentry_rounds, usage = run_rem(
                self.provider, probes, episodic_context, patch.phase2_activated, max_model_calls,
            )
            patch.edges.extend(rem_edges)
            projected_nodes, projected_edges = project_graph(existing_nodes, existing_edges, patch)
            connected = {
                node_id for edge in projected_edges for node_id in (edge["source"], edge["target"])
            }
            patch.isolated_nodes_log = sorted(
                item["node_id"] for item in projected_nodes if item["node_id"] not in connected
            )
            report = detect_communities(projected_nodes, projected_edges)
            patch.community_assignments = report["community_assignments"]
            patch.fragmentation_report = report
            candidate_count = sum(1 for item in inputs if item["payload"].get("ltm_candidate"))
            result = SleepResult(
                status="completed", run_id=run_id, input_count=len(inputs),
                candidate_count=candidate_count, nodes_added_or_reinforced=len(patch.nodes),
                edges_reinforced=len(patch.edges), edges_pruned=0, dry_run=dry_run,
                patch=patch.to_dict(), model_calls=calls, rem_hypotheses=hypotheses,
                rem_edges=len(rem_edges), nodes_forgotten=len(patch.remove_nodes),
                rem_reentry_rounds=reentry_rounds,
                fragmentation_status=report["status"], community_count=report["num_communities"],
                usage=usage,
            )
            if not dry_run and (inputs or existing_nodes):
                stats = self.store.commit(patch, run_id, result.to_dict())
                result.edges_pruned = stats["pruned"]
            return result
        except PendingModelJob:
            raise
        except Exception as exc:
            if not dry_run:
                self.store.release_claim(run_id)
            return SleepResult(
                status="failed", run_id=run_id, input_count=0, candidate_count=0,
                nodes_added_or_reinforced=0, edges_reinforced=0, edges_pruned=0,
                dry_run=dry_run, patch={}, error=f"{type(exc).__name__}: {exc}",
            )

    def plan(self, session_id: str | None = None, limit: int = 100) -> dict:
        inputs = self.store.pending(session_id, limit)
        prepared = self._prepare(inputs)
        patch, probes = prepared["patch"], prepared["probes"]
        return {
            "status": "planned", "input_count": len(inputs),
            "candidate_count": sum(1 for item in inputs if item["payload"].get("ltm_candidate")),
            "nrem_nodes": len(patch.nodes), "nrem_edges": len(patch.edges),
            "phase2_activated": patch.phase2_activated, "rem_probe_count": len(probes),
            "rem_probes": probes, "patch": patch.to_dict(),
        }

    def _prepare(self, inputs: list[dict]) -> dict:
        existing_nodes = self.store.graph_nodes()
        existing_edges = self.store.graph_edges()
        causal_density = analyze_activation_history(inputs)
        patch = build_nrem_patch(
            inputs, existing_nodes, self.store.prior_session_nodes(), causal_density,
        )
        causal_density.pop("activation_by_session", None)
        patch.causal_density = causal_density
        forgetting_context = self.store.latest_fragmentation_report() or detect_communities(
            existing_nodes, existing_edges,
        )
        patch.remove_nodes = plan_forgetting(
            existing_nodes, existing_edges, self.store.graph_metadata(), patch, forgetting_context,
        )
        probes = build_rem_probes(inputs, existing_nodes, existing_edges, patch)
        return {
            "existing_nodes": existing_nodes, "existing_edges": existing_edges,
            "patch": patch, "probes": probes,
        }
