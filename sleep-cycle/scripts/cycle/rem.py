from __future__ import annotations

import itertools
import hashlib
import random
import re
from typing import Any

from .models import EdgeIncrement, NremPatch
from .providers import ModelProvider


def _object(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


DREAM_SCHEMA = _object({
    "hypotheses": {"type": "array", "maxItems": 6, "items": _object({
        "hypothesis_id": {"type": "string"}, "probe_id": {"type": "string"},
        "from_id": {"type": "string"}, "to_id": {"type": "string"},
        "association_type": {"type": "string", "enum": ["related_to", "contradicts"]},
        "rationale": {"type": "string"},
    }, ["hypothesis_id", "probe_id", "from_id", "to_id", "association_type", "rationale"])},
}, ["hypotheses"])

JUDGE_SCHEMA = _object({
    "assessments": {"type": "array", "maxItems": 6, "items": _object({
        "hypothesis_id": {"type": "string"},
        "semantic_plausibility": {"type": "integer", "enum": [-3, 1, 3]},
        "novelty": {"type": "integer", "enum": [-3, 1, 3]},
        "actionability": {"type": "integer", "enum": [-3, 1, 3]},
        "reason": {"type": "string"}, "dh_reason": {"type": ["string", "null"]},
    }, ["hypothesis_id", "semantic_plausibility", "novelty", "actionability", "reason", "dh_reason"])},
}, ["assessments"])


def build_rem_probes(
    inputs: list[dict[str, Any]], existing_nodes: list[dict[str, Any]],
    existing_edges: list[dict[str, Any]], patch: NremPatch,
) -> list[dict[str, Any]]:
    removed = set(patch.remove_nodes)
    nodes = {
        item["node_id"]: dict(item) for item in existing_nodes
        if item["node_id"] not in removed
    }
    for item in patch.nodes:
        if item.node_id in removed:
            continue
        nodes[item.node_id] = {
            "node_id": item.node_id, "summary": item.summary,
            "community": None, "importance": item.importance,
        }
    direct = {
        frozenset((item["source"], item["target"])) for item in existing_edges
        if item["source"] not in removed and item["target"] not in removed
    } | {frozenset((item.source, item.target)) for item in patch.edges}
    limit = 6 if patch.phase2_activated else 3
    probes: list[dict[str, Any]] = []
    used_pairs: set[frozenset[str]] = set()

    winner_by_tick = {(item.source_session, item.source_tick): item for item in patch.nodes}
    for row in inputs:
        payload = row["payload"]
        winner = winner_by_tick.get((payload["session_id"], int(payload["tick"])))
        if not winner:
            continue
        discarded = [
            item for log in payload.get("competition_log", [])
            for item in log.get("discarded", [])
            if float(item.get("elimination_energy", 0)) > 0.3
        ]
        for loser in sorted(discarded, key=lambda item: float(item.get("elimination_energy", 0)), reverse=True)[:2]:
            match = _lexical_match(str(loser.get("item", "")), nodes.values(), exclude=winner.node_id)
            if not match:
                continue
            pair = frozenset((match["node_id"], winner.node_id))
            if pair in direct or pair in used_pairs:
                continue
            probes.append(_probe(
                len(probes), "collision_dream", match, nodes[winner.node_id],
                f"elimination replay energy={float(loser.get('elimination_energy', 0)):.2f}",
            ))
            used_pairs.add(pair)
            if len(probes) >= limit:
                return probes

    paths = _traverse_paths(nodes, existing_edges, patch, max_steps=limit)
    candidates = []
    for path in paths:
        if len(path) < 3:
            continue
        left, right = nodes[path[0]], nodes[path[-1]]
        pair = frozenset((left["node_id"], right["node_id"]))
        if pair in direct or pair in used_pairs:
            continue
        cross = _cross_community(left, right)
        candidates.append(((2, 1 if cross else 0, len(path)), left, right, cross, [path]))

    path_endpoints = [(nodes[path[0]], nodes[path[-1]], path) for path in paths]
    for (left_start, left_end, left_path), (right_start, right_end, right_path) in itertools.combinations(path_endpoints, 2):
        left, right = left_end, right_end
        if left["node_id"] == right["node_id"]:
            left, right = left_start, right_end
        pair = frozenset((left["node_id"], right["node_id"]))
        if len(pair) < 2 or pair in direct or pair in used_pairs:
            continue
        cross = _cross_community(left, right)
        similarity = _similarity(left.get("summary", ""), right.get("summary", ""))
        candidates.append(((1, 1 if cross else 0, 1 - similarity), left, right, cross, [left_path, right_path]))
    candidates.sort(key=lambda item: item[0], reverse=True)
    for _, left, right, cross, paths in candidates:
        pair = frozenset((left["node_id"], right["node_id"]))
        if pair in used_pairs:
            continue
        probes.append(_probe(
            len(probes), "REM_dream", left, right,
            "cross-community remote endpoints" if cross else "topologically unconnected remote endpoints",
            paths,
        ))
        used_pairs.add(pair)
        if len(probes) >= limit:
            break
    return probes


def run_rem(
    provider: ModelProvider, probes: list[dict[str, Any]], episodic_context: list[dict[str, Any]],
    phase2_activated: bool = False, max_model_calls: int = 4,
) -> tuple[list[EdgeIncrement], int, int, int, dict[str, int]]:
    if not probes:
        return [], 0, 0, 0, {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    dream = provider.generate(
        "You are REM Dreamer. Use each probe's traverse_paths to generate a specific hidden association for its "
        "fixed endpoints. association_type must be related_to or contradicts. Do not score, accept, reject, add "
        "endpoints, or alter IDs. Association is a hypothesis, not a fact.",
        {"kind": "rem_dream", "probes": probes, "episodic_context": episodic_context[-3:],
         "phase2_activated": phase2_activated}, DREAM_SCHEMA,
    )
    hypotheses = _validate_hypotheses(dream.data, probes)
    endpoint_catalog = [{
        "probe_id": item["probe_id"], "from_id": item["from_id"], "to_id": item["to_id"],
        "from_summary": item["from_summary"], "to_summary": item["to_summary"],
    } for item in probes]
    judge = provider.generate(
        "You are REM Judge in a fresh isolated context. Score semantic plausibility, novelty, and actionability "
        "independently with -3, 1, or 3. Supply dh_reason only when semantic plausibility is -3. Do not rewrite "
        "or create hypotheses.",
        {"kind": "rem_judge", "hypotheses": hypotheses, "endpoint_catalog": endpoint_catalog,
         "phase2_activated": phase2_activated}, JUDGE_SCHEMA,
    )
    assessments = _validate_assessments(judge.data, hypotheses)
    accepted = _accepted_ids(hypotheses, assessments, phase2_activated)
    all_hypotheses = list(hypotheses)
    all_assessments = list(assessments)
    calls = 2
    reentry_rounds = 0
    usage = {key: int(dream.usage.get(key, 0)) + int(judge.usage.get(key, 0))
             for key in ("input_tokens", "output_tokens", "total_tokens")}

    rejected = [
        item for item in assessments
        if item["hypothesis_id"] not in accepted and str(item.get("dh_reason") or "").strip()
    ][:3]
    if rejected and max_model_calls >= 4:
        hypothesis_map = {item["hypothesis_id"]: item for item in hypotheses}
        rejected_ids = {item["hypothesis_id"] for item in rejected}
        rejected_probe_ids = {hypothesis_map[item["hypothesis_id"]]["probe_id"] for item in rejected}
        retry_probes = [item for item in probes if item["probe_id"] in rejected_probe_ids]
        retry_dream = provider.generate(
            "You are REM Dreamer in the single allowed re-entry. Replace rejected rationales using the Judge's "
            "diagnosis and the original traverse paths. Keep probe IDs and endpoints fixed; do not repeat a "
            "rejected rationale. Return fewer hypotheses when no defensible alternative exists.",
            {"kind": "rem_dream", "probes": retry_probes, "episodic_context": episodic_context[-3:],
             "phase2_activated": phase2_activated, "reentry": True, "dh_feedback": rejected}, DREAM_SCHEMA,
        )
        retry_hypotheses = _validate_hypotheses(retry_dream.data, retry_probes)
        retry_judge = provider.generate(
            "You are REM Judge in a fresh isolated context. This is the final judgment; score the replacement "
            "hypotheses on semantic plausibility, novelty, and actionability. No further re-entry is allowed.",
            {"kind": "rem_judge", "hypotheses": retry_hypotheses,
             "endpoint_catalog": [item for item in endpoint_catalog if item["probe_id"] in rejected_probe_ids],
             "phase2_activated": phase2_activated, "final_round": True}, JUDGE_SCHEMA,
        )
        retry_assessments = _validate_assessments(retry_judge.data, retry_hypotheses)
        retry_id_map = {
            item["hypothesis_id"]: f"reentry:{item['hypothesis_id']}"
            for item in retry_hypotheses
        }
        retry_hypotheses = [
            {**item, "hypothesis_id": retry_id_map[item["hypothesis_id"]]}
            for item in retry_hypotheses
        ]
        retry_assessments = [
            {**item, "hypothesis_id": retry_id_map[item["hypothesis_id"]]}
            for item in retry_assessments
        ]
        accepted.update(_accepted_ids(retry_hypotheses, retry_assessments, phase2_activated))
        all_hypotheses = [item for item in all_hypotheses if item["hypothesis_id"] not in rejected_ids]
        all_assessments = [item for item in all_assessments if item["hypothesis_id"] not in rejected_ids]
        all_hypotheses.extend(retry_hypotheses)
        all_assessments.extend(retry_assessments)
        calls, reentry_rounds = 4, 1
        for key in usage:
            usage[key] += int(retry_dream.usage.get(key, 0)) + int(retry_judge.usage.get(key, 0))

    probe_map = {item["probe_id"]: item for item in probes}
    assessment_map = {item["hypothesis_id"]: item for item in all_assessments}
    edges = []
    used_pairs: set[frozenset[str]] = set()
    for item in all_hypotheses:
        if item["hypothesis_id"] not in accepted:
            continue
        probe = probe_map[item["probe_id"]]
        pair = frozenset((item["from_id"], item["to_id"]))
        if pair in used_pairs:
            continue
        edge_type = (
            "collision_dream" if probe["edge_type"] == "collision_dream"
            else "contradicts" if item["association_type"] == "contradicts"
            else "REM_dream"
        )
        delta = 0.1 if edge_type == "collision_dream" else 0.4 if edge_type == "contradicts" else 0.08
        judgment = assessment_map[item["hypothesis_id"]]
        edges.append(EdgeIncrement(
            item["from_id"], item["to_id"], edge_type, delta,
            f"{item['rationale']} | Judge: {judgment['reason']}",
        ))
        used_pairs.add(pair)
    return edges, len(all_hypotheses), calls, reentry_rounds, usage


def _validate_hypotheses(data: dict[str, Any], probes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if set(data) != {"hypotheses"}:
        raise ValueError("REM Dreamer output mismatch")
    probe_map = {item["probe_id"]: item for item in probes}
    seen = set()
    valid = []
    for item in data["hypotheses"]:
        probe = probe_map.get(item.get("probe_id"))
        hypothesis_id = item.get("hypothesis_id")
        if not probe or not hypothesis_id or hypothesis_id in seen:
            raise ValueError("REM Dreamer returned unknown or duplicate IDs")
        if item.get("from_id") != probe["from_id"] or item.get("to_id") != probe["to_id"]:
            raise ValueError("REM Dreamer altered probe endpoints")
        if item.get("association_type") not in {"related_to", "contradicts"}:
            raise ValueError("REM Dreamer returned invalid association type")
        if not str(item.get("rationale", "")).strip():
            raise ValueError("REM Dreamer returned empty rationale")
        seen.add(hypothesis_id)
        valid.append(item)
    return valid


def _validate_assessments(data: dict[str, Any], hypotheses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if set(data) != {"assessments"}:
        raise ValueError("REM Judge output mismatch")
    known = {item["hypothesis_id"] for item in hypotheses}
    ids = [item.get("hypothesis_id") for item in data["assessments"]]
    if set(ids) != known or len(ids) != len(set(ids)):
        raise ValueError("REM Judge must assess every hypothesis exactly once")
    dimensions = ("semantic_plausibility", "novelty", "actionability")
    if any(item.get(key) not in {-3, 1, 3} for item in data["assessments"] for key in dimensions):
        raise ValueError("REM Judge returned invalid dimensional score")
    if any(
        item["semantic_plausibility"] == -3 and not str(item.get("dh_reason") or "").strip()
        for item in data["assessments"]
    ):
        raise ValueError("REM Judge rejection requires dh_reason")
    return data["assessments"]


def _accepted_ids(
    hypotheses: list[dict[str, Any]], assessments: list[dict[str, Any]], phase2_activated: bool,
) -> set[str]:
    hypothesis_map = {item["hypothesis_id"]: item for item in hypotheses}
    accepted = set()
    for item in assessments:
        plausibility = int(item["semantic_plausibility"])
        hypothesis = hypothesis_map[item["hypothesis_id"]]
        if plausibility == -3 and hypothesis["association_type"] == "contradicts":
            plausibility = 1
        if plausibility == -3 and phase2_activated and item["novelty"] == 3:
            plausibility = 1
        if plausibility != -3:
            accepted.add(item["hypothesis_id"])
    return accepted


def _probe(
    index: int, edge_type: str, left: dict[str, Any], right: dict[str, Any],
    trigger: str, paths: list[list[str]] | None = None,
) -> dict[str, Any]:
    return {
        "probe_id": f"probe-{index}", "edge_type": edge_type,
        "from_id": left["node_id"], "to_id": right["node_id"],
        "from_summary": left.get("summary", ""), "to_summary": right.get("summary", ""),
        "trigger": trigger,
        "traverse_paths": paths or [[left["node_id"], right["node_id"]]],
    }


def _traverse_paths(
    nodes: dict[str, dict[str, Any]], existing_edges: list[dict[str, Any]],
    patch: NremPatch, max_steps: int,
) -> list[list[str]]:
    removed = set(patch.remove_nodes)
    weighted_edges = [
        (item["source"], item["target"], float(item.get("strength", 0)))
        for item in existing_edges
        if item["source"] not in removed and item["target"] not in removed
    ] + [(item.source, item.target, max(0.001, item.delta)) for item in patch.edges]
    adjacency: dict[str, list[tuple[str, float]]] = {node_id: [] for node_id in nodes}
    for source, target, strength in weighted_edges:
        if source not in nodes or target not in nodes or source == target or strength <= 0:
            continue
        adjacency[source].append((target, strength))
        adjacency[target].append((source, strength))

    ranked = sorted(
        nodes.values(), key=lambda item: (float(item.get("importance", 0.5)), item["node_id"]),
        reverse=True,
    )[:20]
    representatives: dict[Any, dict[str, Any]] = {}
    for item in ranked:
        community = item.get("community")
        if community is not None:
            representatives.setdefault(community, item)
    seed_ids = list(dict.fromkeys(
        [item["node_id"] for item in ranked] +
        [item["node_id"] for item in representatives.values()]
    ))
    signature = "|".join(
        sorted(nodes) + sorted(f"{a}:{b}:{weight:.6f}" for a, b, weight in weighted_edges)
    )
    rng = random.Random(int(hashlib.sha256(signature.encode("utf-8")).hexdigest()[:16], 16))
    paths: list[list[str]] = []
    for seed_id in seed_ids:
        path = [seed_id]
        while len(path) <= max_steps:
            choices = [(target, weight) for target, weight in adjacency[path[-1]] if target not in path]
            if not choices:
                break
            total = sum(weight for _, weight in choices)
            cursor = rng.random() * total
            chosen = choices[-1][0]
            for target, weight in choices:
                cursor -= weight
                if cursor <= 0:
                    chosen = target
                    break
            path.append(chosen)
        paths.append(path)
    return paths


def _cross_community(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return (
        left.get("community") is not None and right.get("community") is not None
        and left.get("community") != right.get("community")
    )


def _lexical_match(text: str, nodes: Any, exclude: str) -> dict[str, Any] | None:
    scored = [(_similarity(text, item.get("summary", "")), item)
              for item in nodes if item["node_id"] != exclude]
    if not scored:
        return None
    score, item = max(scored, key=lambda pair: pair[0])
    return item if score >= 0.35 else None


def _similarity(left: str, right: str) -> float:
    a, b = _units(left), _units(right)
    return len(a & b) / len(a | b) if a | b else 0.0


def _units(text: str) -> set[str]:
    normalized = text.casefold()
    words = set(re.findall(r"[a-z0-9_]+", normalized))
    cjk = "".join(re.findall(r"[\u3400-\u9fff]", normalized))
    return words | {cjk[index:index + 2] for index in range(max(0, len(cjk) - 1))}
