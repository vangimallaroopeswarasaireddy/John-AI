"""SQLite-backed secret-redacting audit logger."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings
from app.database.sqlite import connect_db, init_schema

_REDACT = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"),
    re.compile(r"(?i)(password|api[_\s-]?key|token|secret)\s*[:=]\s*\S+"),
]


def redact_secrets(text: str) -> str:
    out = text
    for pat in _REDACT:
        out = pat.sub("[REDACTED]", out)
    return out


def log_audit(event_type: str, action: str, status: str, details: str = "") -> dict[str, Any]:
    event_id = uuid.uuid4().hex[:16]
    now = datetime.now(timezone.utc).isoformat()
    safe_details = redact_secrets(details[:600])
    conn = connect_db(get_settings().sqlite_path)
    try:
        init_schema(conn)
        conn.execute(
            "INSERT INTO audit_logs (id, event_type, action, status, details, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (event_id, event_type[:40], action[:60], status[:24], safe_details, now),
        )
        conn.commit()
    finally:
        conn.close()
    return {"id": event_id, "event_type": event_type, "action": action, "status": status, "details": safe_details, "created_at": now}


def list_audit_logs(limit: int = 50) -> list[dict[str, Any]]:
    conn = connect_db(get_settings().sqlite_path)
    try:
        init_schema(conn)
        rows = conn.execute(
            "SELECT id, event_type, action, status, details, created_at FROM audit_logs ORDER BY created_at DESC LIMIT ?",
            (max(1, min(limit, 200)),),
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]
