from __future__ import annotations

import itertools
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
        "association_type": {"type": "string"}, "rationale": {"type": "string"},
    }, ["hypothesis_id", "probe_id", "from_id", "to_id", "association_type", "rationale"])},
}, ["hypotheses"])

JUDGE_SCHEMA = _object({
    "assessments": {"type": "array", "maxItems": 6, "items": _object({
        "hypothesis_id": {"type": "string"}, "score": {"type": "integer", "enum": [-3, 1, 3]},
        "reason": {"type": "string"},
    }, ["hypothesis_id", "score", "reason"])},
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

    ranked_nodes = sorted(
        nodes.values(), key=lambda item: float(item.get("importance", 0.5)), reverse=True,
    )[:20]
    candidates = []
    for left, right in itertools.combinations(ranked_nodes, 2):
        pair = frozenset((left["node_id"], right["node_id"]))
        if pair in direct or pair in used_pairs:
            continue
        cross = (
            left.get("community") is not None and right.get("community") is not None
            and left.get("community") != right.get("community")
        )
        similarity = _similarity(left.get("summary", ""), right.get("summary", ""))
        priority = (
            1 if cross else 0, 1 - similarity,
            min(float(left.get("importance", 0.5)), float(right.get("importance", 0.5))),
        )
        candidates.append((priority, left, right, cross))
    candidates.sort(key=lambda item: item[0], reverse=True)
    for _, left, right, cross in candidates:
        pair = frozenset((left["node_id"], right["node_id"]))
        probes.append(_probe(
            len(probes), "REM_dream", left, right,
            "cross-community remote endpoints" if cross else "topologically unconnected remote endpoints",
        ))
        used_pairs.add(pair)
        if len(probes) >= limit:
            break
    return probes


def run_rem(
    provider: ModelProvider, probes: list[dict[str, Any]], episodic_context: list[dict[str, Any]],
) -> tuple[list[EdgeIncrement], int, int, dict[str, int]]:
    if not probes:
        return [], 0, 0, {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    dream = provider.generate(
        "You are REM Dreamer. Generate a specific hidden association for each supplied probe. Do not score, "
        "accept, reject, add endpoints, or alter IDs. Association is a hypothesis, not a fact.",
        {"kind": "rem_dream", "probes": probes, "episodic_context": episodic_context[-3:]}, DREAM_SCHEMA,
    )
    hypotheses = _validate_hypotheses(dream.data, probes)
    endpoint_catalog = [{
        "probe_id": item["probe_id"], "from_id": item["from_id"], "to_id": item["to_id"],
        "from_summary": item["from_summary"], "to_summary": item["to_summary"],
    } for item in probes]
    judge = provider.generate(
        "You are REM Judge in a fresh isolated context. Score whether each hypothesis is specific, non-duplicate, "
        "endpoint-grounded, and potentially useful. Do not rewrite or create hypotheses.",
        {"kind": "rem_judge", "hypotheses": hypotheses, "endpoint_catalog": endpoint_catalog}, JUDGE_SCHEMA,
    )
    assessments = _validate_assessments(judge.data, hypotheses)
    accepted = {item["hypothesis_id"] for item in assessments if item["score"] == 3}
    probe_map = {item["probe_id"]: item for item in probes}
    edges = []
    for item in hypotheses:
        if item["hypothesis_id"] not in accepted:
            continue
        probe = probe_map[item["probe_id"]]
        delta = 0.1 if probe["edge_type"] == "collision_dream" else 0.08
        edges.append(EdgeIncrement(
            item["from_id"], item["to_id"], probe["edge_type"], delta, item["rationale"],
        ))
    usage = {key: int(dream.usage.get(key, 0)) + int(judge.usage.get(key, 0))
             for key in ("input_tokens", "output_tokens", "total_tokens")}
    return edges, len(hypotheses), 2, usage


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
    if any(item.get("score") not in {-3, 1, 3} for item in data["assessments"]):
        raise ValueError("REM Judge returned invalid score")
    return data["assessments"]


def _probe(index: int, edge_type: str, left: dict[str, Any], right: dict[str, Any], trigger: str) -> dict[str, Any]:
    return {
        "probe_id": f"probe-{index}", "edge_type": edge_type,
        "from_id": left["node_id"], "to_id": right["node_id"],
        "from_summary": left.get("summary", ""), "to_summary": right.get("summary", ""),
        "trigger": trigger,
    }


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
