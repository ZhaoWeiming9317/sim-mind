#!/usr/bin/env python3
"""
Read-only LTM query adapter for simulate-brain.

stdin JSON -> stdout JSON.

This script intentionally exposes only query actions. LTM writes, consolidation,
compression, and forgetting remain owned by the sleep-cycle skill.
"""

import json
import os
import re
import sqlite3
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, "..", "..", "..", ".."))
DB_PATH = os.path.join(PROJECT_ROOT, ".sim_mem", "ltm_memory", "ltm.db")

MUTATING_ACTIONS = {"init_db", "apply_patch", "migrate_from_json"}
STRUCTURAL_EDGE_TYPES = {"contradicts", "REM_dream", "collision_dream"}

def importance_level(task_relevance):
    if task_relevance is None:
        return 0.5
    if task_relevance >= 3:
        return 1.0
    if task_relevance >= 1:
        return 0.5
    return 0.0

def empty_result_for(action):
    if action == "read_graph":
        return {"nodes": [], "edges": [], "mu_il": 0.5}
    if action == "search_similar":
        return {"matches": []}
    if action == "get_node_edges":
        return {"edges": [], "nodes": {}}
    if action == "get_node":
        return {"node": None}
    if action == "get_seeds":
        return {"seeds": []}
    if action == "get_isolated_nodes":
        return {"nodes": []}
    if action == "get_connected_node_ids":
        return {"ids": []}
    if action == "check_session_nodes":
        return {"exists": False}
    return {"error": f"unknown action: {action}"}

def get_readonly_conn(db_path):
    if not Path(db_path).exists():
        return None

    try:
        uri = f"file:{Path(db_path).absolute()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.OperationalError:
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA query_only = ON")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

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
    edge = {
        "type": row["type"],
        "from": row["from_id"],
        "to": row["to_id"],
        "strength": row["strength"],
        "source": row["source"],
        "created_at": row["created_at"],
    }
    if row["rationale"]:
        edge["rationale"] = row["rationale"]
    if row["scores"]:
        edge["scores"] = json.loads(row["scores"])
    if row["ih_score"] is not None:
        edge["ih_score"] = row["ih_score"]
    if row["replay_priority_factor"] is not None:
        edge["replay_priority_factor"] = row["replay_priority_factor"]
    if row["elimination_energy"] is not None:
        edge["elimination_energy"] = row["elimination_energy"]
    return edge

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
                if len(candidate) <= ngram_size:
                    continue
                for start_index in range(0, len(candidate) - ngram_size + 1):
                    add_unique_term(
                        terms,
                        seen_terms,
                        candidate[start_index:start_index + ngram_size]
                    )

    return terms[:10]

def quote_fts_term(term):
    return '"' + term.replace('"', '""') + '"'

def query_nodes_by_ids(conn, node_ids):
    if not node_ids:
        return {}
    
    placeholders = ",".join("?" for _ in node_ids)
    rows = conn.execute(
        f"SELECT * FROM nodes WHERE id IN ({placeholders})",
        list(node_ids),
    ).fetchall()
    return {row["id"]: node_to_dict(row) for row in rows}

def action_read_graph(conn, _params):
    nodes = [node_to_dict(row) for row in conn.execute("SELECT * FROM nodes")]
    edges = [edge_to_dict(row) for row in conn.execute("SELECT * FROM edges")]
    task_relevance_values = [
        row["task_relevance"]
        for row in conn.execute("SELECT task_relevance FROM nodes")
    ]
    if task_relevance_values:
        mu_il = sum(importance_level(value) for value in task_relevance_values) / len(task_relevance_values)
    else:
        mu_il = 0.5
    return {"nodes": nodes, "edges": edges, "mu_il": round(mu_il, 4)}

def action_get_node(conn, params):
    node_id = params["node_id"]
    row = conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
    return {"node": node_to_dict(row) if row else None}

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
        
        node_dict = candidate["node"]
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
    node_id = params["node_id"]
    include_nodes = params.get("include_nodes", True)
    edge_type = params.get("edge_type")
    structural_only = params.get("structural_only", False)

    clauses = ["(from_id = ? OR to_id = ?)"]
    values = [node_id, node_id]

    if edge_type:
        clauses.append("type = ?")
        values.append(edge_type)
    elif structural_only:
        placeholders = ",".join("?" for _ in STRUCTURAL_EDGE_TYPES)
        clauses.append(f"type IN ({placeholders})")
        values.extend(sorted(STRUCTURAL_EDGE_TYPES))
    
    rows = conn.execute(
        f"SELECT * FROM edges WHERE {' AND '.join(clauses)}",
        values,
    ).fetchall()
    edges = [edge_to_dict(row) for row in rows]

    result = {"edges": edges}
    if include_nodes:
        endpoint_ids = set()
        for edge in edges:
            endpoint_ids.add(edge["from"])
            endpoint_ids.add(edge["to"])
        result["nodes"] = query_nodes_by_ids(conn, endpoint_ids)
    
    return result

def action_get_seeds(conn, params):
    aha_min = params.get("aha_min", 8)
    rows = conn.execute(
        "SELECT * FROM nodes WHERE aha_threshold >= ?",
        (aha_min,),
    ).fetchall()
    return {"seeds": [node_to_dict(row) for row in rows]}

def action_get_isolated_nodes(conn, _params):
    rows = conn.execute("""
        SELECT n.* FROM nodes n
        WHERE NOT EXISTS (
            SELECT 1 FROM edges e WHERE e.from_id = n.id OR e.to_id = n.id
        )
    """).fetchall()
    return {"nodes": [node_to_dict(row) for row in rows]}

def action_get_connected_node_ids(conn, _params):
    rows = conn.execute("""
        SELECT DISTINCT id FROM nodes n
        WHERE EXISTS (
            SELECT 1 FROM edges e WHERE e.from_id = n.id OR e.to_id = n.id
        )
    """).fetchall()
    return {"ids": [row["id"] for row in rows]}

def action_check_session_nodes(conn, params):
    source_session = params["source_session"]
    row = conn.execute(
        "SELECT COUNT(*) AS count FROM nodes WHERE source_session = ?",
        (source_session,),
    ).fetchone()
    return {"exists": row["count"] > 0}

ACTIONS = {
    "read_graph": action_read_graph,
    "search_similar": action_search_similar,
    "get_node": action_get_node,
    "get_node_edges": action_get_node_edges,
    "get_seeds": action_get_seeds,
    "get_isolated_nodes": action_get_isolated_nodes,
    "get_connected_node_ids": action_get_connected_node_ids,
    "check_session_nodes": action_check_session_nodes,
}

def main():
    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"error": "empty input"}), ensure_ascii=False)
        sys.exit(1)
        
    params = json.loads(raw)
    action = params.get("action")

    if action in MUTATING_ACTIONS:
        print(json.dumps({"error": f"read-only adapter rejects mutating action: {action}"}), ensure_ascii=False)
        sys.exit(2)

    if action not in ACTIONS:
        print(json.dumps({"error": f"unknown action: {action}"}), ensure_ascii=False)
        sys.exit(1)

    db_path = params.get("db_path", DB_PATH)
    conn = get_readonly_conn(db_path)
    if conn is None:
        print(json.dumps(empty_result_for(action)), ensure_ascii=False)
        return

    try:
        result = ACTIONS[action](conn, params)
        print(json.dumps(result, ensure_ascii=False))
    finally:
        conn.close()

if __name__ == "__main__":
    main()
