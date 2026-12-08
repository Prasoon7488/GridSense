
import json
import sqlite3
import uuid

from datetime import datetime, timezone
from pathlib import Path


AGENT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = AGENT_ROOT / "agent_runs.db"


def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def initialize_database():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS agent_runs (
                run_id TEXT PRIMARY KEY,
                complaint_json TEXT NOT NULL,
                plan_json TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS agent_audit (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                actor TEXT,
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (run_id) REFERENCES agent_runs(run_id)
            )
        """)


def create_run(complaint: dict, plan: dict) -> dict:
    initialize_database()

    run_id = str(uuid.uuid4())
    timestamp = now_utc()
    status = plan["status"]

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO agent_runs (
                run_id, complaint_json, plan_json,
                status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                json.dumps(complaint),
                json.dumps(plan),
                status,
                timestamp,
                timestamp,
            ),
        )

        connection.execute(
            """
            INSERT INTO agent_audit (
                run_id, event_type, actor, details_json, created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                run_id,
                "run_created",
                "agent",
                json.dumps({"status": status}),
                timestamp,
            ),
        )

    return get_run(run_id)


def get_run(run_id: str) -> dict | None:
    initialize_database()

    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM agent_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()

        if row is None:
            return None

        audits = connection.execute(
            """
            SELECT audit_id, event_type, actor,
                   details_json, created_at
            FROM agent_audit
            WHERE run_id = ?
            ORDER BY audit_id
            """,
            (run_id,),
        ).fetchall()

    result = dict(row)
    result["complaint"] = json.loads(result.pop("complaint_json"))
    result["plan"] = json.loads(result.pop("plan_json"))

    result["audit"] = [
        {
            "audit_id": item["audit_id"],
            "event_type": item["event_type"],
            "actor": item["actor"],
            "details": json.loads(item["details_json"]),
            "created_at": item["created_at"],
        }
        for item in audits
    ]

    return result


def list_runs(limit: int = 50, offset: int = 0) -> list[dict]:
    initialize_database()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT run_id, status, created_at, updated_at
            FROM agent_runs
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()

    return [dict(row) for row in rows]


def update_run_decision(
    run_id: str,
    new_status: str,
    updated_plan: dict,
    actor: str,
    event_type: str,
    details: dict,
) -> dict | None:
    """
    Atomically update a run and append its audit event.

    The pending status check prevents two simultaneous decisions
    from both succeeding.
    """

    timestamp = now_utc()

    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")

        row = connection.execute(
            "SELECT status FROM agent_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()

        if row is None:
            connection.rollback()
            return None

        if row["status"] != "pending_approval":
            connection.rollback()
            raise ValueError(
                "This run is no longer pending approval."
            )

        connection.execute(
            """
            UPDATE agent_runs
            SET plan_json = ?, status = ?, updated_at = ?
            WHERE run_id = ? AND status = 'pending_approval'
            """,
            (
                json.dumps(updated_plan),
                new_status,
                timestamp,
                run_id,
            ),
        )

        connection.execute(
            """
            INSERT INTO agent_audit (
                run_id, event_type, actor, details_json, created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                run_id,
                event_type,
                actor,
                json.dumps(details),
                timestamp,
            ),
        )

        connection.commit()

    return get_run(run_id)
