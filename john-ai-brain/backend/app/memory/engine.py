"""Advanced SQLite memory engine with typed memories, provenance, consent, expiry, and secret blocking."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from app.config import get_settings
from app.database.sqlite import connect_db, init_schema

MemoryType = Literal["working", "episodic", "semantic", "preference", "procedural", "knowledge"]

_SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"),
    re.compile(r"(?i)\b(?:password|passwd|api[_\s-]?key|access[_\s-]?token|secret)\s*[:=]\s*\S+"),
]


def _reject_if_secret(text: str) -> None:
    for pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            raise ValueError(
                "Memory rejected: detected possible password, API key, or token. "
                "Credentials must never be stored in memory."
            )


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryEngine:
    def __init__(self, db_path: str | None = None) -> None:
        self._db_path = db_path

    def _connect(self):
        path = self._db_path or get_settings().sqlite_path
        conn = connect_db(path)
        init_schema(conn)
        return conn

    def save(
        self,
        *,
        memory_type: MemoryType,
        content: str,
        source_type: str = "user",
        source_ref: str = "manual",
        confidence: float = 1.0,
        consented: bool = True,
        expires_at: str | None = None,
    ) -> dict[str, Any]:
        cleaned = content.strip()
        if not cleaned:
            raise ValueError("Memory content cannot be empty.")
        _reject_if_secret(cleaned)
        if not consented:
            raise PermissionError("Memory requires explicit user consent before saving.")

        mem_id = uuid.uuid4().hex[:16]
        src_id = uuid.uuid4().hex[:16]
        now = _utcnow_iso()
        conf = max(0.0, min(float(confidence), 1.0))

        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO memories (id, memory_type, content, confidence, consented, expires_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (mem_id, memory_type, cleaned, conf, 1, expires_at, now, now),
            )
            conn.execute(
                """
                INSERT INTO memory_sources (id, memory_id, source_type, source_ref, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (src_id, mem_id, source_type[:40], source_ref[:200], now),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "id": mem_id,
            "memory_type": memory_type,
            "content": cleaned,
            "confidence": conf,
            "consented": True,
            "expires_at": expires_at,
            "source": {"source_type": source_type, "source_ref": source_ref},
            "created_at": now,
            "updated_at": now,
        }

    def list_memories(
        self,
        *,
        query: str | None = None,
        memory_type: str | None = None,
        include_expired: bool = False,
    ) -> list[dict[str, Any]]:
        now = _utcnow_iso()
        clauses: list[str] = ["m.consented = 1"]
        params: list[Any] = []

        if memory_type and memory_type != "all":
            clauses.append("m.memory_type = ?")
            params.append(memory_type)
        if query and query.strip():
            clauses.append("m.content LIKE ?")
            params.append(f"%{query.strip()}%")
        if not include_expired:
            clauses.append("(m.expires_at IS NULL OR m.expires_at > ?)")
            params.append(now)

        sql = f"""
            SELECT m.id, m.memory_type, m.content, m.confidence, m.consented,
                   m.expires_at, m.created_at, m.updated_at,
                   s.source_type, s.source_ref
            FROM memories m
            LEFT JOIN memory_sources s ON s.memory_id = m.id
            WHERE {' AND '.join(clauses)}
            ORDER BY m.updated_at DESC
        """
        conn = self._connect()
        try:
            rows = conn.execute(sql, params).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def update(self, memory_id: str, *, content: str | None = None, expires_at: str | None = None) -> dict[str, Any] | None:
        if content is not None:
            _reject_if_secret(content)
        now = _utcnow_iso()
        conn = self._connect()
        try:
            existing = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
            if existing is None:
                return None
            new_content = content.strip() if content is not None else existing["content"]
            new_exp = expires_at if expires_at is not None else existing["expires_at"]
            conn.execute(
                "UPDATE memories SET content = ?, expires_at = ?, updated_at = ? WHERE id = ?",
                (new_content, new_exp, now, memory_id),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
        finally:
            conn.close()
        return dict(updated) if updated else None

    def delete(self, memory_id: str) -> bool:
        conn = self._connect()
        try:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


memory_engine = MemoryEngine()
