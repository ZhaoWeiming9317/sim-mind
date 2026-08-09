from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict
from typing import Any

from .models import EdgeIncrement, NodePatch, NremPatch
from .causal_density import local_edge_boost


def build_nrem_patch(
    inputs: list[dict[str, Any]], existing_nodes: list[dict[str, Any]],
    prior_session_nodes: dict[str, tuple[int, str, float]],
    causal_density: dict[str, Any] | None = None,
) -> NremPatch:
    patch = NremPatch(input_ids=[int(item["id"]) for item in inputs])
    node_index = {item["node_id"]: item for item in existing_nodes}
    accepted_by_session: dict[str, list[tuple[int, str, float]]] = defaultdict(list)

    for row in inputs:
        payload = row["payload"]
        _validate_input(row, payload)
        candidate = payload.get("ltm_candidate")
        if not candidate or not str(candidate.get("summary", "")).strip():
            continue
        summary = str(candidate["summary"]).strip()
        session_id = str(payload["session_id"])
        tick = int(payload["tick"])
        importance = _importance(payload)
        matched = _best_match(summary, node_index.values())
        node_id = matched["node_id"] if matched else _stable_id(summary)
        patch.nodes.append(NodePatch(node_id, summary, importance, session_id, tick))
        node_index[node_id] = {
            "node_id": node_id, "summary": summary,
            "importance": max(importance, float((matched or {}).get("importance", 0))),
        }
        accepted_by_session[session_id].append((tick, node_id, importance))

    for session_id, current in accepted_by_session.items():
        chain = sorted(current)
        prior = prior_session_nodes.get(session_id)
        if prior and (not chain or prior[0] < chain[0][0]):
            chain.insert(0, prior)
        for left, right in zip(chain, chain[1:]):
            left_tick, left_id, left_importance = left
            right_tick, right_id, right_importance = right
            if left_id == right_id or right_tick <= left_tick:
                continue
            replay_factor = (left_importance + right_importance) / 2
            cd_boost, correction = local_edge_boost(
                causal_density or {}, session_id, left_tick, right_tick,
            )
            delta = 0.05 * left_importance * right_importance * (0.5 + 1.5 * replay_factor)
            delta *= 1 + cd_boost
            if delta > 0:
                patch.edges.append(EdgeIncrement(
                    left_id, right_id, "related_to", round(delta, 6),
                    f"NREM Phase I adjacent ticks {left_tick}->{right_tick}; cd_boost={cd_boost:.3f}",
                ))
                if correction is not None:
                    causal_density.setdefault("applied_edges", []).append({
                        **correction, "from_id": left_id, "to_id": right_id,
                    })

    levels = [_importance_level(node.importance) for node in patch.nodes]
    patch.phase2_activated = bool(levels) and max(levels) - min(levels) >= 0.5
    if patch.phase2_activated:
        by_session = {session: sorted(items) for session, items in accepted_by_session.items()}
        for session_id, chain in by_session.items():
            for left, right in zip(chain, chain[1:]):
                left_tick, left_id, left_importance = left
                right_tick, right_id, right_importance = right
                if left_id == right_id or right_tick <= left_tick:
                    continue
                il_i, il_j = _importance_level(left_importance), _importance_level(right_importance)
                replay_factor = (left_importance + right_importance) / 2
                delta = 0.08 * il_i * il_j * (1 + 0.5 * math.sin(il_i)) * (0.5 + 1.5 * replay_factor)
                if delta > 0:
                    patch.edges.append(EdgeIncrement(
                        left_id, right_id, "related_to", round(delta, 6),
                        f"NREM Phase II transition ticks {left_tick}->{right_tick}",
                    ))
    return patch


def _importance_level(importance: float) -> float:
    if importance >= 0.75:
        return 1.0
    if importance >= 0.4:
        return 0.5
    return 0.0


def _validate_input(row: dict[str, Any], payload: dict[str, Any]) -> None:
    if int(row.get("schema_version", -1)) != 1 or int(payload.get("schema_version", -1)) != 1:
        raise ValueError("unsupported sleep input schema version")
    if row.get("session_id") != payload.get("session_id") or int(row.get("tick", -1)) != int(payload.get("tick", -2)):
        raise ValueError("sleep input envelope does not match payload")
    candidate = payload.get("ltm_candidate")
    if candidate is None:
        return
    known_refs = {
        ref for assertion in (payload.get("grounding_audit") or {}).get("assertions", [])
        for ref in assertion.get("support_refs", [])
    }
    unknown = [ref for ref in candidate.get("source_refs", []) if ref not in known_refs]
    if unknown:
        raise ValueError(f"sleep input candidate has unknown grounding refs: {unknown}")


def _importance(payload: dict[str, Any]) -> float:
    story = payload.get("story") or {}
    replay = float((story.get("episodic_metadata") or {}).get("replay_priority", 0.5))
    assertions = (payload.get("grounding_audit") or {}).get("assertions", [])
    if assertions:
        verified = sum(1 for item in assertions if item.get("status") == "verified") / len(assertions)
    else:
        verified = 0.5
    return round(max(0.1, min(1.0, replay * (0.75 + 0.25 * verified))), 6)


def _stable_id(summary: str) -> str:
    digest = hashlib.sha256(_normalize(summary).encode("utf-8")).hexdigest()[:16]
    return f"mem-{digest}"


def _best_match(summary: str, nodes: Any) -> dict[str, Any] | None:
    units = _units(summary)
    best: tuple[float, dict[str, Any]] | None = None
    for node in nodes:
        other = _units(str(node.get("summary", "")))
        union = units | other
        score = len(units & other) / len(union) if union else 0
        if score >= 0.82 and (best is None or score > best[0]):
            best = (score, node)
    return best[1] if best else None


def _normalize(text: str) -> str:
    return " ".join(text.casefold().split())


def _units(text: str) -> set[str]:
    normalized = _normalize(text)
    words = set(re.findall(r"[a-z0-9_]+", normalized))
    cjk = "".join(re.findall(r"[\u3400-\u9fff]", normalized))
    grams = {cjk[index:index + 2] for index in range(max(0, len(cjk) - 1))}
    return words | grams
