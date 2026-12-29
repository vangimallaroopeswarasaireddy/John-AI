"""SQLite-backed approval queue with short-lived, single-use SHA-256 plan_hash tokens."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import get_settings
from app.database.sqlite import connect_db, init_schema


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_approval_request(task_id: str, plan_hash: str, *, ttl_seconds: int = 300) -> dict[str, Any]:
    approval_id = uuid.uuid4().hex[:16]
    now = datetime.now(timezone.utc)
    expires = now + timedelta(seconds=max(10, min(ttl_seconds, 900)))
    conn = connect_db(get_settings().sqlite_path)
    try:
        init_schema(conn)
        conn.execute(
            "INSERT INTO approvals (id, task_id, plan_hash, token_hash, status, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (approval_id, task_id, plan_hash.lower(), "", "pending", expires.isoformat(), now.isoformat()),
        )
        conn.commit()
    finally:
        conn.close()
    return {"id": approval_id, "task_id": task_id, "plan_hash": plan_hash.lower(), "status": "pending", "expires_at": expires.isoformat()}


def list_pending_approvals() -> list[dict[str, Any]]:
    conn = connect_db(get_settings().sqlite_path)
    try:
        init_schema(conn)
        rows = conn.execute(
            "SELECT id, task_id, plan_hash, status, expires_at, created_at FROM approvals WHERE status = 'pending' ORDER BY created_at DESC"
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


def approve_request(approval_id: str) -> tuple[bool, str, str | None]:
    conn = connect_db(get_settings().sqlite_path)
    try:
        init_schema(conn)
        row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        if row is None:
            return False, "Approval request not found.", None
        if row["status"] != "pending":
            return False, f"Approval is already {row['status']}.", None
        raw_token = secrets.token_urlsafe(32)
        conn.execute(
            "UPDATE approvals SET status = 'approved', token_hash = ? WHERE id = ?",
            (_hash_token(raw_token), approval_id),
        )
        conn.commit()
        return True, "Approved.", raw_token
    finally:
        conn.close()


def reject_request(approval_id: str) -> tuple[bool, str]:
    conn = connect_db(get_settings().sqlite_path)
    try:
        init_schema(conn)
        cur = conn.execute(
            "UPDATE approvals SET status = 'rejected' WHERE id = ? AND status = 'pending'",
            (approval_id,),
        )
        conn.commit()
        if cur.rowcount == 0:
            return False, "Pending approval not found."
        return True, "Rejected."
    finally:
        conn.close()


def consume_approval_token(raw_token: str, expected_plan_hash: str) -> tuple[bool, str]:
    if not raw_token or not expected_plan_hash:
        return False, "Missing token or plan_hash."
    th = _hash_token(raw_token)
    now = datetime.now(timezone.utc)
    conn = connect_db(get_settings().sqlite_path)
    try:
        init_schema(conn)
        row = conn.execute("SELECT * FROM approvals WHERE token_hash = ?", (th,)).fetchone()
        if row is None:
            return False, "Approval token not found."
        if row["status"] != "approved":
            return False, f"Token cannot be used (status={row['status']})."
        exp = datetime.fromisoformat(row["expires_at"])
        if exp < now:
            conn.execute("UPDATE approvals SET status = 'expired' WHERE id = ?", (row["id"],))
            conn.commit()
            return False, "Approval token expired."
        if row["plan_hash"] != expected_plan_hash.strip().lower():
            return False, "Plan hash mismatch (tamper detected)."
        conn.execute("UPDATE approvals SET status = 'consumed' WHERE id = ?", (row["id"],))
        conn.commit()
        return True, "Approval token verified and consumed."
    finally:
        conn.close()
