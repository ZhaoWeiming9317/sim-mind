from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


PROTOCOL_VERSION = 3


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _matches_type(value: Any, expected: str) -> bool:
    return {
        "object": lambda: isinstance(value, dict),
        "array": lambda: isinstance(value, list),
        "string": lambda: isinstance(value, str),
        "integer": lambda: isinstance(value, int) and not isinstance(value, bool),
        "number": lambda: isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": lambda: isinstance(value, bool),
        "null": lambda: value is None,
    }.get(expected, lambda: False)()


def validate_json_schema(value: Any, schema: dict[str, Any], path: str = "$") -> None:
    """Validate the JSON Schema subset emitted by this repository's role contracts."""
    if "anyOf" in schema:
        errors = []
        for branch in schema["anyOf"]:
            try:
                validate_json_schema(value, branch, path)
                break
            except ValueError as exc:
                errors.append(str(exc))
        else:
            raise ValueError(f"{path}: no anyOf branch matched ({'; '.join(errors)})")
        return

    expected = schema.get("type")
    if expected is not None:
        accepted = expected if isinstance(expected, list) else [expected]
        if not any(_matches_type(value, item) for item in accepted):
            raise ValueError(f"{path}: expected {'|'.join(accepted)}, got {type(value).__name__}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path}: value {value!r} is not in enum")

    if isinstance(value, dict):
        properties = schema.get("properties", {})
        missing = set(schema.get("required", [])) - set(value)
        if missing:
            raise ValueError(f"{path}: missing required fields {sorted(missing)}")
        if schema.get("additionalProperties") is False:
            unknown = set(value) - set(properties)
            if unknown:
                raise ValueError(f"{path}: unknown fields {sorted(unknown)}")
        for key, item in value.items():
            if key in properties:
                validate_json_schema(item, properties[key], f"{path}.{key}")
    elif isinstance(value, list):
        if len(value) < int(schema.get("minItems", 0)):
            raise ValueError(f"{path}: too few items")
        if "maxItems" in schema and len(value) > int(schema["maxItems"]):
            raise ValueError(f"{path}: too many items")
        if "items" in schema:
            for index, item in enumerate(value):
                validate_json_schema(item, schema["items"], f"{path}[{index}]")
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            raise ValueError(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            raise ValueError(f"{path}: above maximum {schema['maximum']}")


class PendingModelJob(RuntimeError):
    def __init__(self, job: dict[str, Any]) -> None:
        super().__init__(f"pending host model job: {job['job_id']}")
        self.job = job


class HostProtocol:
    """Shared model-neutral run/job persistence for every skill in this suite."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS model_host_runs (
                    run_id TEXT PRIMARY KEY, owner TEXT NOT NULL, request_json TEXT NOT NULL,
                    status TEXT NOT NULL, result_json TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    protocol_version INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS model_host_jobs (
                    job_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, seq INTEGER NOT NULL,
                    kind TEXT NOT NULL, system_text TEXT NOT NULL, payload_json TEXT NOT NULL,
                    schema_json TEXT NOT NULL, response_json TEXT, status TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE(run_id, seq)
                );
            """)
            run_columns = {row["name"] for row in db.execute("PRAGMA table_info(model_host_runs)")}
            if "protocol_version" not in run_columns:
                db.execute(
                    "ALTER TABLE model_host_runs ADD COLUMN protocol_version INTEGER NOT NULL DEFAULT 1"
                )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        return db

    def create(self, owner: str, request: dict[str, Any], prefix: str) -> str:
        run_id, now = f"{prefix}-{uuid.uuid4().hex[:12]}", _now()
        with self._connect() as db:
            db.execute(
                """INSERT INTO model_host_runs(
                    run_id, owner, request_json, status, result_json, created_at, updated_at, protocol_version
                ) VALUES (?, ?, ?, 'running', NULL, ?, ?, ?)""",
                (run_id, owner, json.dumps(request, ensure_ascii=False, sort_keys=True), now, now,
                 PROTOCOL_VERSION),
            )
        return run_id

    def load(self, run_id: str, owner: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM model_host_runs WHERE run_id=? AND owner=?", (run_id, owner)
            ).fetchone()
        if not row:
            raise KeyError(f"{owner} host run not found: {run_id}")
        return {
            "status": row["status"], "request": json.loads(row["request_json"]),
            "result": json.loads(row["result_json"]) if row["result_json"] else None,
            "protocol_version": int(row["protocol_version"]),
        }

    def resolve(
        self, run_id: str, seq: int, system: str, payload: dict[str, Any], schema: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        job_id, now = f"{run_id}:{seq}", _now()
        payload_json = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        schema_json = json.dumps(schema, ensure_ascii=False, sort_keys=True)
        with self._connect() as db:
            row = db.execute("SELECT * FROM model_host_jobs WHERE job_id=?", (job_id,)).fetchone()
            if not row:
                db.execute(
                    "INSERT INTO model_host_jobs VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 'pending', ?, ?)",
                    (job_id, run_id, seq, str(payload.get("kind", "model")), system,
                     payload_json, schema_json, now, now),
                )
                row = db.execute("SELECT * FROM model_host_jobs WHERE job_id=?", (job_id,)).fetchone()
            elif (row["system_text"], row["payload_json"], row["schema_json"]) != (system, payload_json, schema_json):
                raise RuntimeError(f"host job replay diverged at sequence {seq}")
        job = {
            "job_id": job_id, "run_id": run_id, "sequence": seq, "kind": row["kind"],
            "system": system, "payload": payload, "schema": schema,
            "dispatch": {
                "mode": "fresh_isolated_subagent_required",
                "protocol_version": PROTOCOL_VERSION,
                "required_capabilities": self._required_capabilities(row["kind"]),
                "instruction": (
                    "Main agent: do not perform this cognitive role yourself. Delegate system, payload, and "
                    "schema to a fresh isolated subagent with no prior role transcript. Ensure that subagent "
                    "has every capability listed in required_capabilities and pass those requirements along; "
                    "if a required capability is unavailable, do not fabricate its result. Submit only the subagent's "
                    "schema-valid JSON result. If isolated subagents are unavailable, report that full mode is "
                    "unsupported; never merge the role into the main context."
                ),
            },
        }
        return job, json.loads(row["response_json"]) if row["response_json"] else None

    @staticmethod
    def _required_capabilities(kind: str) -> list[str]:
        capabilities = ["fresh_isolated_context", "schema_constrained_json"]
        if kind == "retriever":
            capabilities.append("native_external_retrieval")
        return capabilities

    def submit(self, run_id: str, job_id: str, response: dict[str, Any]) -> None:
        if not isinstance(response, dict):
            raise ValueError("host job response must be a JSON object")
        with self._connect() as db:
            row = db.execute(
                "SELECT status, schema_json FROM model_host_jobs WHERE run_id=? AND job_id=?", (run_id, job_id)
            ).fetchone()
            if not row or row["status"] != "pending":
                raise ValueError(f"host job is missing or not pending: {job_id}")
            try:
                validate_json_schema(response, json.loads(row["schema_json"]))
            except ValueError as exc:
                raise ValueError(f"host job response schema validation failed: {exc}") from exc
            db.execute(
                "UPDATE model_host_jobs SET response_json=?, status='completed', updated_at=? WHERE job_id=?",
                (json.dumps(response, ensure_ascii=False, sort_keys=True), _now(), job_id),
            )
        self.save(run_id, "running", None)

    def save(self, run_id: str, status: str, result: dict[str, Any] | None) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE model_host_runs SET status=?, result_json=?, updated_at=? WHERE run_id=?",
                (status, json.dumps(result, ensure_ascii=False) if result is not None else None, _now(), run_id),
            )


class ReplayProvider:
    def __init__(self, protocol: HostProtocol, run_id: str, result_factory: Callable[..., Any]) -> None:
        self.protocol, self.run_id, self.result_factory, self.cursor = protocol, run_id, result_factory, 0

    def generate(self, system: str, payload: dict[str, Any], schema: dict[str, Any] | None = None) -> Any:
        self.cursor += 1
        job, response = self.protocol.resolve(self.run_id, self.cursor, system, payload, schema or {})
        if response is None:
            raise PendingModelJob(job)
        return self.result_factory(response, {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0})


def drive_run(
    protocol: HostProtocol, owner: str, run_id: str,
    execute: Callable[[dict[str, Any], ReplayProvider], dict[str, Any]],
    result_factory: Callable[..., Any],
) -> dict[str, Any]:
    record = protocol.load(run_id, owner)
    if record["status"] in {"completed", "failed"}:
        return {"status": record["status"], "run_id": run_id, "result": record["result"]}
    if record["protocol_version"] != PROTOCOL_VERSION:
        return {
            "status": "failed", "run_id": run_id,
            "result": {
                "status": "failed",
                "error": (
                    f"host protocol version mismatch: run={record['protocol_version']} "
                    f"runtime={PROTOCOL_VERSION}; start a new run"
                ),
            },
        }
    try:
        result = execute(record["request"], ReplayProvider(protocol, run_id, result_factory))
    except PendingModelJob as pending:
        protocol.save(run_id, "waiting", None)
        return {"status": "waiting", "run_id": run_id, "job": pending.job}
    status = "completed" if result.get("status") == "completed" else "failed"
    protocol.save(run_id, status, result)
    return {"status": status, "run_id": run_id, "result": result}
