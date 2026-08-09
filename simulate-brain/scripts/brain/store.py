from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .models import RunRecord, RunStatus


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class BrainStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    query TEXT NOT NULL,
                    status TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_runs_session ON runs(session_id, updated_at DESC);
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id, id);
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    query TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_memories_session ON memories(session_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS adaptive_sessions (
                    session_id TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS constellation_nodes (
                    node_id TEXT PRIMARY KEY,
                    summary TEXT NOT NULL,
                    community INTEGER,
                    importance REAL NOT NULL DEFAULT 0.5
                );
                CREATE TABLE IF NOT EXISTS constellation_edges (
                    source TEXT NOT NULL,
                    target TEXT NOT NULL,
                    edge_type TEXT NOT NULL,
                    strength REAL NOT NULL,
                    rationale TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY(source, target, edge_type)
                );
                CREATE TABLE IF NOT EXISTS constellation_node_meta (
                    node_id TEXT PRIMARY KEY,
                    source_session TEXT NOT NULL,
                    source_tick INTEGER NOT NULL,
                    repetition INTEGER NOT NULL DEFAULT 1,
                    access_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    stale_cycles INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS adaptive_story (
                    session_id TEXT NOT NULL,
                    tick INTEGER NOT NULL,
                    story_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(session_id, tick)
                );
                CREATE TABLE IF NOT EXISTS sleep_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    tick INTEGER NOT NULL,
                    schema_version INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    consumed_at TEXT,
                    UNIQUE(session_id, tick)
                );
                CREATE INDEX IF NOT EXISTS idx_sleep_outbox_status ON sleep_outbox(status, id);
                """
            )
            meta_columns = {
                row["name"] for row in db.execute("PRAGMA table_info(constellation_node_meta)")
            }
            if "stale_cycles" not in meta_columns:
                db.execute(
                    "ALTER TABLE constellation_node_meta ADD COLUMN stale_cycles INTEGER NOT NULL DEFAULT 0"
                )

    def create_run(self, record: RunRecord) -> None:
        now = _now()
        with self._connect() as db:
            db.execute(
                "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?)",
                (record.run_id, record.session_id, record.query, record.status.value,
                 json.dumps(record.to_dict(), ensure_ascii=False), now, now),
            )
        self.add_event(record.run_id, "created", {"session_id": record.session_id})

    def save_run(self, record: RunRecord) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE runs SET status=?, record_json=?, updated_at=? WHERE run_id=?",
                (record.status.value, json.dumps(record.to_dict(), ensure_ascii=False), _now(), record.run_id),
            )

    def add_event(self, run_id: str, kind: str, payload: dict[str, Any]) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO events(run_id, kind, payload_json, created_at) VALUES (?, ?, ?, ?)",
                (run_id, kind, json.dumps(payload, ensure_ascii=False), _now()),
            )

    def add_memory(self, record: RunRecord, summary: str) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO memories(session_id, run_id, query, summary, created_at) VALUES (?, ?, ?, ?, ?)",
                (record.session_id, record.run_id, record.query, summary, _now()),
            )

    def recent_memories(self, session_id: str, limit: int = 5) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT run_id, query, summary, created_at FROM memories WHERE session_id=? ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def inspect(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            run = db.execute("SELECT record_json FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if not run:
                return None
            events = db.execute(
                "SELECT kind, payload_json, created_at FROM events WHERE run_id=? ORDER BY id", (run_id,)
            ).fetchall()
        record = json.loads(run["record_json"])
        record["events"] = [
            {"kind": row["kind"], "payload": json.loads(row["payload_json"]), "created_at": row["created_at"]}
            for row in events
        ]
        return record

    def list_runs(self, session_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as db:
            if session_id:
                rows = db.execute(
                    "SELECT record_json FROM runs WHERE session_id=? ORDER BY updated_at DESC LIMIT ?",
                    (session_id, limit),
                ).fetchall()
            else:
                rows = db.execute("SELECT record_json FROM runs ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [json.loads(row["record_json"]) for row in rows]

    def load_adaptive_session(self, session_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT state_json FROM adaptive_sessions WHERE session_id=?", (session_id,)
            ).fetchone()
        return json.loads(row["state_json"]) if row else None

    def save_adaptive_session(self, session_id: str, state: dict[str, Any]) -> None:
        payload = json.dumps(state, ensure_ascii=False)
        with self._connect() as db:
            db.execute(
                """INSERT INTO adaptive_sessions(session_id, state_json, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET state_json=excluded.state_json,
                updated_at=excluded.updated_at""",
                (session_id, payload, _now()),
            )

    def save_response_bundle(
        self, session_id: str, state: dict[str, Any], story: dict[str, Any], sleep_payload: dict[str, Any],
    ) -> None:
        """Atomically publish online state and the versioned offline-consumer input."""
        now = _now()
        with self._connect() as db:
            db.execute(
                """INSERT INTO adaptive_sessions(session_id, state_json, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET state_json=excluded.state_json,
                updated_at=excluded.updated_at""",
                (session_id, json.dumps(state, ensure_ascii=False), now),
            )
            db.execute(
                """INSERT INTO adaptive_story(session_id, tick, story_json, created_at) VALUES (?, ?, ?, ?)
                ON CONFLICT(session_id, tick) DO UPDATE SET story_json=excluded.story_json""",
                (session_id, int(story["tick"]), json.dumps(story, ensure_ascii=False), now),
            )
            db.execute(
                """INSERT INTO sleep_outbox(session_id, tick, schema_version, payload_json, status, created_at)
                VALUES (?, ?, ?, ?, 'pending', ?) ON CONFLICT(session_id, tick) DO UPDATE SET
                schema_version=excluded.schema_version, payload_json=excluded.payload_json,
                status='pending', created_at=excluded.created_at, consumed_at=NULL""",
                (session_id, int(sleep_payload["tick"]), int(sleep_payload["schema_version"]),
                 json.dumps(sleep_payload, ensure_ascii=False), now),
            )

    def list_sleep_inputs(
        self, session_id: str | None = None, status: str = "pending", limit: int = 100,
    ) -> list[dict[str, Any]]:
        with self._connect() as db:
            if session_id:
                rows = db.execute(
                    """SELECT id, session_id, tick, schema_version, payload_json, status, created_at, consumed_at
                    FROM sleep_outbox WHERE session_id=? AND status=? ORDER BY id LIMIT ?""",
                    (session_id, status, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT id, session_id, tick, schema_version, payload_json, status, created_at, consumed_at
                    FROM sleep_outbox WHERE status=? ORDER BY id LIMIT ?""",
                    (status, limit),
                ).fetchall()
        return [{**dict(row), "payload": json.loads(row["payload_json"])} for row in rows]

    def list_story(self, session_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT story_json FROM adaptive_story WHERE session_id=? ORDER BY tick", (session_id,)
            ).fetchall()
        return [json.loads(row["story_json"]) for row in rows]

    def latest_fragmentation_report(self) -> dict[str, Any] | None:
        with self._connect() as db:
            try:
                row = db.execute(
                    "SELECT report_json FROM fragmentation_reports ORDER BY id DESC LIMIT 1"
                ).fetchone()
            except sqlite3.OperationalError:
                return None
        return json.loads(row["report_json"]) if row else None

    def load_constellation(self):
        from .topology import MemoryConstellation, MemoryEdge, MemoryNode

        with self._connect() as db:
            nodes = db.execute(
                "SELECT node_id, summary, community, importance FROM constellation_nodes"
            ).fetchall()
            edges = db.execute(
                "SELECT source, target, edge_type, strength, rationale FROM constellation_edges"
            ).fetchall()
        return MemoryConstellation(
            [MemoryNode(**dict(row)) for row in nodes],
            [MemoryEdge(**dict(row)) for row in edges],
        )

    def record_constellation_access(self, node_ids: list[str]) -> int:
        """Record graph nodes actually injected into an online cognitive tick."""
        unique_ids = list(dict.fromkeys(node_id for node_id in node_ids if node_id))
        if not unique_ids:
            return 0
        placeholders = ",".join("?" for _ in unique_ids)
        with self._connect() as db:
            return db.execute(
                f"""UPDATE constellation_node_meta
                SET access_count=access_count+1, updated_at=?
                WHERE node_id IN ({placeholders})""",
                [_now(), *unique_ids],
            ).rowcount

    def import_constellation(self, document: dict[str, Any], replace: bool = False) -> dict[str, int]:
        """Explicit offline/admin write path; adaptive ticks never call this method."""
        from .topology import INSPIRATION_EDGE_TYPES

        nodes = list(document.get("nodes", []))
        edges = list(document.get("edges", []))
        with self._connect() as db:
            existing_ids = {
                row["node_id"] for row in db.execute("SELECT node_id FROM constellation_nodes").fetchall()
            }
            incoming_ids = {str(node.get("node_id", "")) for node in nodes}
            available_ids = incoming_ids if replace else existing_ids | incoming_ids
            if "" in incoming_ids or any(not str(node.get("summary", "")).strip() for node in nodes):
                raise ValueError("constellation nodes require non-empty node_id and summary")
            for edge in edges:
                if edge.get("edge_type") not in INSPIRATION_EDGE_TYPES:
                    raise ValueError(f"unsupported constellation edge type: {edge.get('edge_type')}")
                strength = float(edge.get("strength", -1))
                if not 0 <= strength <= 1:
                    raise ValueError("constellation edge strength must be between 0 and 1")
                if edge.get("source") not in available_ids or edge.get("target") not in available_ids:
                    raise ValueError("constellation edge endpoints must reference existing nodes")
            if replace:
                db.execute("DELETE FROM constellation_edges")
                db.execute("DELETE FROM constellation_node_meta")
                db.execute("DELETE FROM constellation_nodes")
            for node in nodes:
                db.execute(
                    """INSERT INTO constellation_nodes(node_id, summary, community, importance)
                    VALUES (?, ?, ?, ?) ON CONFLICT(node_id) DO UPDATE SET
                    summary=excluded.summary, community=excluded.community, importance=excluded.importance""",
                    (node["node_id"], node["summary"], node.get("community"), float(node.get("importance", 0.5))),
                )
                db.execute(
                    """INSERT INTO constellation_node_meta(
                        node_id, source_session, source_tick, repetition, access_count,
                        created_at, updated_at, stale_cycles
                    ) VALUES (?, 'admin_import', 0, 1, 0, ?, ?, 0)
                    ON CONFLICT(node_id) DO UPDATE SET updated_at=excluded.updated_at""",
                    (node["node_id"], _now(), _now()),
                )
            for edge in edges:
                db.execute(
                    """INSERT INTO constellation_edges(source, target, edge_type, strength, rationale)
                    VALUES (?, ?, ?, ?, ?) ON CONFLICT(source, target,edge_type) DO UPDATE SET
                    strength=excluded.strength, rationale=excluded.rationale""",
                    (edge["source"], edge["target"], edge["edge_type"], float(edge["strength"]), edge.get("rationale", "")),
                )
        return {"nodes": len(nodes), "edges": len(edges)}
