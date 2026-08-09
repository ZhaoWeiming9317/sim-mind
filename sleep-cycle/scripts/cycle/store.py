from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from .models import NremPatch


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _lease_deadline(seconds: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()


class SleepStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        finally:
            db.close()

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS constellation_nodes (
                    node_id TEXT PRIMARY KEY, summary TEXT NOT NULL, community INTEGER,
                    importance REAL NOT NULL DEFAULT 0.5
                );
                CREATE TABLE IF NOT EXISTS constellation_edges (
                    source TEXT NOT NULL, target TEXT NOT NULL, edge_type TEXT NOT NULL,
                    strength REAL NOT NULL, rationale TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY(source, target, edge_type)
                );
                CREATE TABLE IF NOT EXISTS constellation_node_meta (
                    node_id TEXT PRIMARY KEY, source_session TEXT NOT NULL, source_tick INTEGER NOT NULL,
                    repetition INTEGER NOT NULL DEFAULT 1, access_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    stale_cycles INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS constellation_occurrences (
                    node_id TEXT NOT NULL, session_id TEXT NOT NULL, tick INTEGER NOT NULL,
                    created_at TEXT NOT NULL, PRIMARY KEY(node_id, session_id, tick)
                );
                CREATE INDEX IF NOT EXISTS idx_occurrences_session
                    ON constellation_occurrences(session_id, tick DESC);
                CREATE TABLE IF NOT EXISTS sleep_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, tick INTEGER NOT NULL,
                    schema_version INTEGER NOT NULL, payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL, consumed_at TEXT,
                    claimed_by TEXT, claim_expires_at TEXT,
                    UNIQUE(session_id, tick)
                );
                CREATE TABLE IF NOT EXISTS sleep_runs (
                    run_id TEXT PRIMARY KEY, result_json TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS fragmentation_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
                    report_json TEXT NOT NULL, created_at TEXT NOT NULL
                );
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(constellation_node_meta)")}
            if "stale_cycles" not in columns:
                db.execute(
                    "ALTER TABLE constellation_node_meta ADD COLUMN stale_cycles INTEGER NOT NULL DEFAULT 0"
                )
            outbox_columns = {row["name"] for row in db.execute("PRAGMA table_info(sleep_outbox)")}
            if "claimed_by" not in outbox_columns:
                db.execute("ALTER TABLE sleep_outbox ADD COLUMN claimed_by TEXT")
            if "claim_expires_at" not in outbox_columns:
                db.execute("ALTER TABLE sleep_outbox ADD COLUMN claim_expires_at TEXT")

    def pending(self, session_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as db:
            if session_id:
                rows = db.execute(
                    "SELECT * FROM sleep_outbox WHERE status='pending' AND session_id=? ORDER BY id LIMIT ?",
                    (session_id, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM sleep_outbox WHERE status='pending' ORDER BY id LIMIT ?", (limit,)
                ).fetchall()
        return [{**dict(row), "payload": json.loads(row["payload_json"])} for row in rows]

    def claim_pending(
        self, claim_id: str, session_id: str | None = None, limit: int = 100,
        lease_seconds: int = 3600,
    ) -> list[dict[str, Any]]:
        now, deadline = _now(), _lease_deadline(lease_seconds)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE sleep_outbox SET claimed_by=NULL, claim_expires_at=NULL "
                "WHERE status='pending' AND claim_expires_at IS NOT NULL AND claim_expires_at < ?",
                (now,),
            )
            rows = db.execute(
                "SELECT * FROM sleep_outbox WHERE status='pending' AND claimed_by=? ORDER BY id",
                (claim_id,),
            ).fetchall()
            if rows:
                ids = [int(row["id"]) for row in rows]
                placeholders = ",".join("?" for _ in ids)
                db.execute(
                    f"UPDATE sleep_outbox SET claim_expires_at=? WHERE id IN ({placeholders})",
                    [deadline, *ids],
                )
            else:
                where = "status='pending' AND claimed_by IS NULL"
                params: list[Any] = []
                if session_id:
                    where += " AND session_id=?"
                    params.append(session_id)
                rows = db.execute(
                    f"SELECT * FROM sleep_outbox WHERE {where} ORDER BY id LIMIT ?",
                    [*params, limit],
                ).fetchall()
                ids = [int(row["id"]) for row in rows]
                if ids:
                    placeholders = ",".join("?" for _ in ids)
                    db.execute(
                        f"UPDATE sleep_outbox SET claimed_by=?, claim_expires_at=? WHERE id IN ({placeholders})",
                        [claim_id, deadline, *ids],
                    )
            rows = [{**dict(row), "claimed_by": claim_id, "claim_expires_at": deadline} for row in rows]
        return [{**row, "payload": json.loads(row["payload_json"])} for row in rows]

    def release_claim(self, claim_id: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE sleep_outbox SET claimed_by=NULL, claim_expires_at=NULL "
                "WHERE status='pending' AND claimed_by=?",
                (claim_id,),
            )

    def graph_nodes(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM constellation_nodes").fetchall()
        return [dict(row) for row in rows]

    def graph_edges(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM constellation_edges").fetchall()
        return [dict(row) for row in rows]

    def graph_metadata(self) -> dict[str, dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM constellation_node_meta").fetchall()
        return {row["node_id"]: dict(row) for row in rows}

    def latest_fragmentation_report(self) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT report_json FROM fragmentation_reports ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return json.loads(row["report_json"]) if row else None

    def prior_session_nodes(self) -> dict[str, tuple[int, str, float]]:
        with self._connect() as db:
            rows = db.execute("""
                SELECT o.session_id AS source_session, o.tick AS source_tick, o.node_id, n.importance
                FROM constellation_occurrences o JOIN constellation_nodes n ON n.node_id=o.node_id
                ORDER BY o.session_id, o.tick DESC
            """).fetchall()
        result: dict[str, tuple[int, str, float]] = {}
        for row in rows:
            result.setdefault(row["source_session"], (
                int(row["source_tick"]), row["node_id"], float(row["importance"]),
            ))
        return result

    def commit(self, patch: NremPatch, run_id: str, result: dict[str, Any]) -> dict[str, int]:
        now = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            placeholders = ",".join("?" for _ in patch.input_ids)
            if patch.input_ids:
                count = db.execute(
                    f"SELECT COUNT(*) AS n FROM sleep_outbox "
                    f"WHERE status='pending' AND claimed_by=? AND id IN ({placeholders})",
                    [run_id, *patch.input_ids],
                ).fetchone()["n"]
                if count != len(patch.input_ids):
                    raise RuntimeError("sleep inputs changed before commit")
            db.execute(
                "UPDATE constellation_edges SET strength=MIN(0.4, strength * ?)",
                (patch.scaled_factor,),
            )
            db.execute("UPDATE constellation_node_meta SET stale_cycles=stale_cycles+1")
            for node in patch.nodes:
                db.execute("""
                    INSERT INTO constellation_nodes(node_id, summary, community, importance)
                    VALUES (?, ?, NULL, ?) ON CONFLICT(node_id) DO UPDATE SET
                    summary=excluded.summary, importance=MAX(constellation_nodes.importance, excluded.importance)
                """, (node.node_id, node.summary, node.importance))
                db.execute("""
                    INSERT INTO constellation_node_meta(
                        node_id, source_session, source_tick, repetition, access_count, created_at, updated_at
                    ) VALUES (?, ?, ?, 1, 0, ?, ?) ON CONFLICT(node_id) DO UPDATE SET
                    source_tick=MAX(source_tick, excluded.source_tick), repetition=repetition+1,
                    updated_at=excluded.updated_at, stale_cycles=0
                """, (node.node_id, node.source_session, node.source_tick, now, now))
                db.execute("""
                    INSERT OR IGNORE INTO constellation_occurrences(node_id, session_id, tick, created_at)
                    VALUES (?, ?, ?, ?)
                """, (node.node_id, node.source_session, node.source_tick, now))
            for edge in patch.edges:
                if edge.edge_type not in {"related_to", "contradicts", "REM_dream", "collision_dream", "diversity_probe"}:
                    raise ValueError(f"unsupported constellation edge type: {edge.edge_type}")
                if edge.source == edge.target:
                    raise ValueError("constellation self-edges are not allowed")
                endpoint_count = db.execute(
                    "SELECT COUNT(*) AS n FROM constellation_nodes WHERE node_id IN (?, ?)",
                    (edge.source, edge.target),
                ).fetchone()["n"]
                if endpoint_count != 2:
                    raise ValueError("constellation edge endpoints must exist before commit")
                db.execute("""
                    INSERT INTO constellation_edges(source, target, edge_type, strength, rationale)
                    VALUES (?, ?, ?, MIN(0.4, ?), ?) ON CONFLICT(source,target,edge_type) DO UPDATE SET
                    strength=MIN(0.4, constellation_edges.strength + excluded.strength),
                    rationale=excluded.rationale
                """, (edge.source, edge.target, edge.edge_type, edge.delta, edge.rationale))
            pruned = db.execute(
                "DELETE FROM constellation_edges WHERE strength < ?", (patch.prune_below,)
            ).rowcount
            for node_id in patch.remove_nodes:
                db.execute("DELETE FROM constellation_edges WHERE source=? OR target=?", (node_id, node_id))
                db.execute("DELETE FROM constellation_occurrences WHERE node_id=?", (node_id,))
                db.execute("DELETE FROM constellation_node_meta WHERE node_id=?", (node_id,))
                db.execute("DELETE FROM constellation_nodes WHERE node_id=?", (node_id,))
            for node_id, community in patch.community_assignments.items():
                db.execute(
                    "UPDATE constellation_nodes SET community=? WHERE node_id=?", (community, node_id)
                )
            if patch.fragmentation_report:
                db.execute(
                    "INSERT INTO fragmentation_reports(run_id, report_json, created_at) VALUES (?, ?, ?)",
                    (run_id, json.dumps(patch.fragmentation_report, ensure_ascii=False), now),
                )
            if patch.input_ids:
                db.execute(
                    f"UPDATE sleep_outbox SET status='consumed', consumed_at=?, "
                    f"claimed_by=NULL, claim_expires_at=NULL WHERE id IN ({placeholders})",
                    [now, *patch.input_ids],
                )
            db.execute(
                "INSERT INTO sleep_runs(run_id, result_json, created_at) VALUES (?, ?, ?)",
                (run_id, json.dumps({**result, "edges_pruned": pruned}, ensure_ascii=False), now),
            )
        return {
            "nodes": len(patch.nodes), "edges": len(patch.edges), "pruned": pruned,
            "forgotten": len(patch.remove_nodes),
        }

    def inspect(self) -> dict[str, Any]:
        with self._connect() as db:
            counts = {
                "pending": db.execute("SELECT COUNT(*) n FROM sleep_outbox WHERE status='pending'").fetchone()["n"],
                "consumed": db.execute("SELECT COUNT(*) n FROM sleep_outbox WHERE status='consumed'").fetchone()["n"],
                "nodes": db.execute("SELECT COUNT(*) n FROM constellation_nodes").fetchone()["n"],
                "edges": db.execute("SELECT COUNT(*) n FROM constellation_edges").fetchone()["n"],
            }
            recent = db.execute(
                "SELECT run_id, result_json, created_at FROM sleep_runs ORDER BY created_at DESC LIMIT 10"
            ).fetchall()
            fragmentation = db.execute(
                "SELECT report_json FROM fragmentation_reports ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return {"counts": counts, "recent_runs": [
            {"run_id": row["run_id"], "result": json.loads(row["result_json"]), "created_at": row["created_at"]}
            for row in recent
        ], "fragmentation": json.loads(fragmentation["report_json"]) if fragmentation else None}
