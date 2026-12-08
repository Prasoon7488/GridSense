import os
import uuid
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from dotenv import load_dotenv


AGENT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(AGENT_ROOT / ".env")
load_dotenv(AGENT_ROOT.parents[1] / ".env")


def get_connection():
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return psycopg.connect(database_url, row_factory=dict_row)

    password = os.getenv("DB_AGENT_PASSWORD")
    if not password:
        raise RuntimeError(
            "Set DATABASE_URL or DB_AGENT_PASSWORD for PostgreSQL access"
        )
    return psycopg.connect(
        dbname=os.getenv("PGDATABASE", "gridsense"),
        user=os.getenv("PGUSER", "gs_agent"),
        password=password,
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=os.getenv("PGPORT", "5432"),
        row_factory=dict_row,
    )


def initialize_database():
    """Check PostgreSQL connectivity; schema is managed by infra migrations."""
    with get_connection() as connection:
        connection.execute("SELECT 1").fetchone()


def _append_audit(connection, run_id, event_type, actor, details):
    row = connection.execute(
        """
        SELECT COALESCE(MAX(step_no), 0) + 1 AS step_no
        FROM agent_steps
        WHERE run_id = %s
        """,
        (run_id,),
    ).fetchone()
    connection.execute(
        """
        INSERT INTO agent_steps (run_id, step_no, tool, args, result)
        VALUES (%s, %s, %s, %s::jsonb, %s::jsonb)
        """,
        (run_id, row["step_no"], event_type,
         Jsonb({"actor": actor}), Jsonb(details)),
    )


def _run_from_row(row, audit_rows):
    stored_plan = row["plan"] or {}
    if isinstance(stored_plan, dict) and "_agent_complaint" in stored_plan:
        complaint = stored_plan["_agent_complaint"]
        plan = {key: value for key, value in stored_plan.items()
                if key != "_agent_complaint"}
    else:
        complaint = {"complaint_id": row["complaint_id"]}
        plan = stored_plan

    return {
        "run_id": row["run_id"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "complaint": complaint,
        "plan": plan,
        "audit": [
            {
                "audit_id": item["step_no"],
                "event_type": item["tool"],
                "actor": (item["args"] or {}).get("actor"),
                "details": item["result"] or {},
                "created_at": item["ts"],
            }
            for item in audit_rows
        ],
    }


def create_run(complaint: dict, plan: dict) -> dict:
    run_id = str(uuid.uuid4())
    stored_plan = {**plan, "_agent_complaint": complaint}

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO agent_runs (run_id, complaint_id, status, plan)
            VALUES (%s, %s, %s, %s::jsonb)
            """,
            (run_id, complaint.get("complaint_id"), plan["status"],
             Jsonb(stored_plan)),
        )
        _append_audit(connection, run_id, "run_created", "agent",
                      {"status": plan["status"]})

    return get_run(run_id)


def get_run(run_id: str) -> dict | None:
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT run_id, complaint_id, status, plan, created_at,
                   COALESCE((SELECT MAX(ts) FROM agent_steps s
                             WHERE s.run_id = r.run_id), created_at) AS updated_at
            FROM agent_runs r
            WHERE run_id = %s
            """,
            (run_id,),
        ).fetchone()
        if row is None:
            return None

        audits = connection.execute(
            """
            SELECT step_no, tool, args, result, ts
            FROM agent_steps
            WHERE run_id = %s
            ORDER BY step_no
            """,
            (run_id,),
        ).fetchall()

    return _run_from_row(row, audits)


def list_runs(
    limit: int = 50,
    offset: int = 0,
    status: str | None = None,
) -> list[dict]:
    with get_connection() as connection:
        query = """
            SELECT r.run_id, r.status, r.created_at,
                   COALESCE(MAX(s.ts), r.created_at) AS updated_at
            FROM agent_runs r
            LEFT JOIN agent_steps s ON s.run_id = r.run_id
        """
        params = []
        if status:
            query += " WHERE r.status = %s"
            params.append(status)
        query += " GROUP BY r.run_id ORDER BY r.created_at DESC LIMIT %s OFFSET %s"
        params.extend((limit, offset))
        rows = connection.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def update_run_decision(
    run_id: str,
    new_status: str,
    updated_plan: dict,
    actor: str,
    event_type: str,
    details: dict,
) -> dict | None:
    """Atomically update a pending run and append its audit step."""
    with get_connection() as connection:
        row = connection.execute(
            "SELECT status, plan FROM agent_runs WHERE run_id = %s FOR UPDATE",
            (run_id,),
        ).fetchone()
        if row is None:
            return None
        if row["status"] != "pending_approval":
            raise ValueError("This run is no longer pending approval.")

        old_plan = row["plan"] or {}
        complaint = old_plan.get("_agent_complaint", {})
        stored_plan = {**updated_plan, "_agent_complaint": complaint}
        connection.execute(
            """
            UPDATE agent_runs
            SET plan = %s::jsonb, status = %s
            WHERE run_id = %s
            """,
            (Jsonb(stored_plan), new_status, run_id),
        )
        _append_audit(connection, run_id, event_type, actor, details)

    return get_run(run_id)
