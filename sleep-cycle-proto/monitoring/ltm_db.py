#!/usr/bin/env python3
"""LTM SQLite + FTS5 storage backend. stdin JSON -> stdout JSON."""

import json
import os
import re
import sqlite3
import sys
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.normpath(os.path.join(_SCRIPT_DIR, "..", "..", "..", ".."))
DB_PATH = os.path.join(_PROJECT_ROOT, ".sim_mem", "ltm_memory", "ltm.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
    id TEXT PRIMARY KEY,
    summary TEXT NOT NULL,
    task_relevance REAL,
    novelty REAL,
    emotional_valence REAL,
    repetition REAL,
    aha_threshold REAL,
    created_at TEXT,
    source_session TEXT,
    access_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    from_id TEXT NOT NULL REFERENCES nodes(id),
    to_id TEXT NOT NULL REFERENCES nodes(id),
    strength REAL NOT NULL,
    source TEXT,
    rationale TEXT,
    scores TEXT,
    ih_score REAL,
    replay_priority_factor REAL,
    elimination_energy REAL,
    created_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_edges_from ON edges(from_id);
CREATE INDEX IF NOT EXISTS idx_edges_to ON edges(to_id);
CREATE INDEX IF NOT EXISTS idx_edges_type ON edges(type);

CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(node_id UNINDEXED, summary, tokenize='trigram');
"""

def get_conn(db_path=None):
    p = db_path or DB_PATH
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db(conn):
    conn.executescript(SCHEMA)
    conn.commit()

def importance_level(task_relevance):
    if task_relevance is None:
        return 0.5
    if task_relevance >= 3:
        return 1.0
    if task_relevance >= 1:
        return 0.5
    return 0.0

def node_to_dict(row):
    return {
        "id": row["id"],
        "summary": row["summary"],
        "importance_vector": {
            "task_relevance": row["task_relevance"],
            "novelty": row["novelty"],
            "emotional_valence": row["emotional_valence"],
            "repetition": row["repetition"],
        },
        "aha_threshold": row["aha_threshold"],
        "created_at": row["created_at"],
        "source_session": row["source_session"],
        "access_count": row["access_count"],
    }

def edge_to_dict(row):
    d = {
        "type": row["type"],
        "from": row["from_id"],
        "to": row["to_id"],
        "strength": row["strength"],
        "source": row["source"],
        "created_at": row["created_at"],
    }
    if row["rationale"]:
        d["rationale"] = row["rationale"]
    if row["scores"]:
        d["scores"] = json.loads(row["scores"])
    if row["ih_score"] is not None:
        d["ih_score"] = row["ih_score"]
    if row["replay_priority_factor"] is not None:
        d["replay_priority_factor"] = row["replay_priority_factor"]
    if row["elimination_energy"] is not None:
        d["elimination_energy"] = row["elimination_energy"]
    return d

def add_unique_term(terms, seen_terms, term):
    normalized = term.strip()
    if not normalized or normalized in seen_terms:
        return
    seen_terms.add(normalized)
    terms.append(normalized)

def extract_query_terms(query):
    candidates = re.findall(r"[A-Za-z0-9_+-]{3,}|[\u4e00-\u9fff]{2,}", query)
    terms = []
    seen_terms = set()

    for candidate in candidates:
        add_unique_term(terms, seen_terms, candidate)

        if re.fullmatch(r"[\u4e00-\u9fff]+", candidate):
            for ngram_size in (2, 3):
                if len(candidate) < ngram_size:
                    continue
                for start_index in range(0, len(candidate) - ngram_size + 1):
                    add_unique_term(
                        terms,
                        seen_terms,
                        candidate[start_index:start_index + ngram_size]
                    )

    return terms[:80]

def quote_fts_term(term):
    return '"' + term.replace('"', '""') + '"'

# --- Actions ---

def action_init_db(conn, _params):
    init_db(conn)
    return {"ok": True}

def action_read_graph(conn, _params):
    nodes = [node_to_dict(r) for r in conn.execute("SELECT * FROM nodes")]
    edges = [edge_to_dict(r) for r in conn.execute("SELECT * FROM edges")]
    trs = [r["task_relevance"] for r in conn.execute("SELECT task_relevance FROM nodes")]
    if trs:
        mu_il = sum(importance_level(tr) for tr in trs) / len(trs)
    else:
        mu_il = 0.5
    return {"nodes": nodes, "edges": edges, "mu_il": round(mu_il, 4)}

def rank_search_matches(candidate_nodes, terms, limit):
    ranked_matches = []

    for node_id, candidate in candidate_nodes.items():
        summary = candidate["node"]["summary"]
        normalized_summary = summary.lower()
        matched_term_count = sum(
            1 for term in terms
            if term.lower() in normalized_summary
        )

        if matched_term_count <= 0:
            continue

        node_dict = node_to_dict(candidate["node"])
        node_dict["rank"] = candidate.get("rank", 0)
        node_dict["matched_term_count"] = matched_term_count
        ranked_matches.append(node_dict)

    ranked_matches.sort(
        key=lambda item: (
            -item["matched_term_count"],
            item.get("rank", 0),
            -importance_level(item["importance_vector"].get("task_relevance")),
        )
    )
    return ranked_matches[:limit]

def action_search_similar(conn, params):
    query = params["query"]
    limit = params.get("limit", 5)
    terms = extract_query_terms(query)
    candidate_nodes = {}
    candidate_limit = max(limit * 5, 50)

    fts_terms = [term for term in terms if len(term) >= 3]
    if fts_terms:
        fts_expr = " OR ".join(quote_fts_term(term) for term in fts_terms)
        try:
            rows = conn.execute(
                "SELECT node_id, summary, rank FROM nodes_fts "
                "WHERE nodes_fts MATCH ? ORDER BY rank LIMIT ?",
                (fts_expr, candidate_limit),
            ).fetchall()
            for row in rows:
                node = conn.execute("SELECT * FROM nodes WHERE id = ?", (row["node_id"],)).fetchone()
                if node:
                    candidate_nodes[node["id"]] = {"node": node, "rank": row["rank"]}
        except sqlite3.OperationalError:
            pass

    like_terms = terms or [query]
    clauses = " OR ".join("summary LIKE ?" for _ in like_terms)
    rows = conn.execute(
        f"SELECT *, 0 as rank FROM nodes WHERE {clauses} LIMIT ?",
        ([f"%{term}%" for term in like_terms] + [candidate_limit]),
    ).fetchall()
    for row in rows:
        candidate_nodes.setdefault(row["id"], {"node": row, "rank": row["rank"]})

    return {"matches": rank_search_matches(candidate_nodes, like_terms, limit)}

def action_get_node_edges(conn, params):
    nid = params["node_id"]
    rows = conn.execute(
        "SELECT * FROM edges WHERE from_id = ? OR to_id = ?", (nid, nid)
    ).fetchall()
    return {"edges": [edge_to_dict(r) for r in rows]}

def action_get_seeds(conn, params):
    aha_min = params.get("aha_min", 8)
    rows = conn.execute(
        "SELECT * FROM nodes WHERE aha_threshold >= ?", (aha_min,)
    ).fetchall()
    return {"seeds": [node_to_dict(r) for r in rows]}

def action_get_isolated_nodes(conn, _params):
    rows = conn.execute("""
        SELECT n.* FROM nodes n
        WHERE NOT EXISTS (
            SELECT 1 FROM edges e WHERE e.from_id = n.id OR e.to_id = n.id
        )
    """).fetchall()
    return {"nodes": [node_to_dict(r) for r in rows]}

def action_get_connected_node_ids(conn, _params):
    rows = conn.execute("""
        SELECT DISTINCT id FROM nodes n
        WHERE EXISTS (SELECT 1 FROM edges e WHERE e.from_id = n.id OR e.to_id = n.id)
    """).fetchall()
    return {"ids": [r["id"] for r in rows]}

def action_check_session_nodes(conn, params):
    sid = params["source_session"]
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM nodes WHERE source_session = ?", (sid,)
    ).fetchone()
    return {"exists": row["cnt"] > 0}

def action_apply_patch(conn, params):
    patch = params["patch"]
    stats = {
        "edges_scaled": 0,
        "nodes_added": 0,
        "edges_added": 0,
        "edges_updated": 0,
        "edges_removed": 0,
        "nodes_removed": 0,
        "nodes_updated": 0,
    }

    try:
        if "scale_all_edges" in patch:
            factor = patch["scale_all_edges"]
            cur = conn.execute("UPDATE edges SET strength = strength * ?", (factor,))
            stats["edges_scaled"] = cur.rowcount

        for node in patch.get("add_nodes", []):
            iv = node.get("importance_vector", {})
            conn.execute(
                "INSERT OR IGNORE INTO nodes (id, summary, task_relevance, novelty, emotional_valence, repetition, aha_threshold, created_at, source_session, access_count) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    node["id"],
                    node["summary"],
                    iv.get("task_relevance"),
                    iv.get("novelty"),
                    iv.get("emotional_valence"),
                    iv.get("repetition"),
                    node.get("aha_threshold"),
                    node.get("created_at"),
                    node.get("source_session"),
                    node.get("access_count", 0),
                ),
            )
            conn.execute(
                "INSERT INTO nodes_fts (node_id, summary) VALUES (?, ?)",
                (node["id"], node["summary"])
            )
            stats["nodes_added"] += 1

        for edge in patch.get("add_edges", []):
            scores_json = json.dumps(edge["scores"]) if "scores" in edge else None
            conn.execute(
                "INSERT INTO edges (type, from_id, to_id, strength, source, rationale, scores, ih_score, replay_priority_factor, elimination_energy, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    edge["type"],
                    edge["from"],
                    edge["to"],
                    edge["strength"],
                    edge.get("source"),
                    edge.get("rationale"),
                    scores_json,
                    edge.get("ih_score"),
                    edge.get("replay_priority_factor"),
                    edge.get("elimination_energy"),
                    edge.get("created_at"),
                ),
            )
            stats["edges_added"] += 1

        for ue in patch.get("update_edges", []):
            if "delta_strength" in ue:
                conn.execute(
                    "UPDATE edges SET strength = strength + ? WHERE from_id = ? AND to_id = ?",
                    (ue["delta_strength"], ue["from"], ue["to"]),
                )
            if "strength" in ue:
                conn.execute(
                    "UPDATE edges SET strength = ? WHERE from_id = ? AND to_id = ?",
                    (ue["strength"], ue["from"], ue["to"]),
                )
            stats["edges_updated"] += 1

        for cond in patch.get("remove_edges", []):
            if "max_strength" in cond:
                cur = conn.execute(
                    "DELETE FROM edges WHERE strength < ?", (cond["max_strength"],)
                )
                stats["edges_removed"] += cur.rowcount
            elif "from" in cond and "to" in cond:
                conn.execute(
                    "DELETE FROM edges WHERE from_id = ? AND to_id = ?",
                    (cond["from"], cond["to"]),
                )
                stats["edges_removed"] += 1

        if "clip_edge_strength" in patch:
            cap = patch["clip_edge_strength"]
            conn.execute("UPDATE edges SET strength = ? WHERE strength > ?", (cap, cap))

        for un in patch.get("update_nodes", []):
            sets = []
            vals = []
            for k in ["aha_threshold", "access_count", "repetition"]:
                if k in un:
                    if k == "repetition":
                        sets.append("repetition = ?")
                    else:
                        sets.append(f"{k} = ?")
                    vals.append(un[k])
            if sets:
                vals.append(un["id"])
                conn.execute(f"UPDATE nodes SET {', '.join(sets)} WHERE id = ?", vals)
                stats["nodes_updated"] += 1

        for nid in patch.get("remove_nodes", []):
            conn.execute("DELETE FROM edges WHERE from_id = ? OR to_id = ?", (nid, nid))
            conn.execute("DELETE FROM nodes_fts WHERE node_id = ?", (nid,))
            conn.execute("DELETE FROM nodes WHERE id = ?", (nid,))
            stats["nodes_removed"] += 1

        conn.commit()
        return {"ok": True, "stats": stats}
    except Exception as e:
        conn.rollback()
        return {"ok": False, "error": str(e)}

def action_migrate_from_json(conn, params):
    index_path = params["index_path"]
    with open(index_path) as f:
        data = json.load(f)

    init_db(conn)

    nodes = data.get("nodes", [])
    edges = data.get("reasoning_chain", [])

    for node in nodes:
        iv = node.get("importance_vector", {})
        conn.execute(
            "INSERT OR IGNORE INTO nodes (id, summary, task_relevance, novelty, emotional_valence, repetition, aha_threshold, created_at, source_session, access_count) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                node["id"],
                node["summary"],
                iv.get("task_relevance"),
                iv.get("novelty"),
                iv.get("emotional_valence"),
                iv.get("repetition"),
                node.get("aha_threshold"),
                node.get("created_at"),
                node.get("source_session"),
                node.get("access_count", 0),
            ),
        )
        conn.execute(
            "INSERT INTO nodes_fts (node_id, summary) VALUES (?, ?)",
            (node["id"], node["summary"])
        )

    for edge in edges:
        scores_json = json.dumps(edge["scores"]) if "scores" in edge else None
        conn.execute(
            "INSERT INTO edges (type, from_id, to_id, strength, source, rationale, scores, ih_score, replay_priority_factor, elimination_energy, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                edge["type"],
                edge["from"],
                edge["to"],
                edge["strength"],
                edge.get("source"),
                edge.get("rationale"),
                scores_json,
                edge.get("ih_score"),
                edge.get("replay_priority_factor"),
                edge.get("elimination_energy"),
                edge.get("created_at"),
            ),
        )

    conn.commit()
    node_count = conn.execute("SELECT COUNT(*) as c FROM nodes").fetchone()["c"]
    edge_count = conn.execute("SELECT COUNT(*) as c FROM edges").fetchone()["c"]
    return {
        "ok": True,
        "migrated_nodes": node_count,
        "migrated_edges": edge_count,
        "source_nodes": len(nodes),
        "source_edges": len(edges),
    }

ACTIONS = {
    "init_db": action_init_db,
    "read_graph": action_read_graph,
    "search_similar": action_search_similar,
    "get_node_edges": action_get_node_edges,
    "get_seeds": action_get_seeds,
    "get_isolated_nodes": action_get_isolated_nodes,
    "get_connected_node_ids": action_get_connected_node_ids,
    "check_session_nodes": action_check_session_nodes,
    "apply_patch": action_apply_patch,
    "migrate_from_json": action_migrate_from_json,
}

def main():
    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"error": "empty input"}))
        sys.exit(1)

    params = json.loads(raw)
    action = params.get("action")

    if action not in ACTIONS:
        print(json.dumps({"error": f"unknown action: {action}"}))
        sys.exit(1)

    db_path = params.get("db_path", DB_PATH)
    conn = get_conn(db_path)
    init_db(conn)

    try:
        result = ACTIONS[action](conn, params)
        print(json.dumps(result, ensure_ascii=False))
    finally:
        conn.close()

if __name__ == "__main__":
    main()
