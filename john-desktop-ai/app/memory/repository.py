"""SQLite repository with parameterized queries and secret-storage guard."""

from __future__ import annotations

import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.memory.database import connect_sqlite, init_schema

_SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"),
    re.compile(r"(?i)\b(?:password|passwd|api[_\s-]?key|access[_\s-]?token|secret)\s*[:=]\s*\S+"),
]


def _reject_secrets(text: str) -> None:
    for pat in _SECRET_PATTERNS:
        if pat.search(text):
            raise ValueError(
                "Memory rejected: possible password, API key, or token detected. "
                "Never store secrets in SQLite memory."
            )


class MemoryRepository:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = Path(db_path or get_settings().sqlite_path)
        self._lock = threading.Lock()
        self._conn = connect_sqlite(self._db_path)
        init_schema(self._conn)

    def create_memory(self, category: str, title: str, content: str) -> dict[str, Any]:
        _reject_secrets(title)
        _reject_secrets(content)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO memories (category, title, content, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (category.strip(), title.strip(), content.strip(), now, now),
            )
            self._conn.commit()
            mem_id = cur.lastrowid
        return {
            "id": mem_id,
            "category": category.strip(),
            "title": title.strip(),
            "content": content.strip(),
            "created_at": now,
            "updated_at": now,
        }

    def list_memories(self, query: str | None = None, category: str | None = None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if category and category != "all":
            clauses.append("category = ?")
            params.append(category.strip())
        if query and query.strip():
            like = f"%{query.strip()}%"
            clauses.append("(title LIKE ? OR content LIKE ?)")
            params.extend([like, like])

        sql = "SELECT id, category, title, content, created_at, updated_at FROM memories"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id DESC"

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def delete_memory(self, memory_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def close(self) -> None:
        with self._lock:
            self._conn.close()


_default_repo: MemoryRepository | None = None


def get_memory_repository() -> MemoryRepository:
    global _default_repo
    if _default_repo is None:
        _default_repo = MemoryRepository()
    return _default_repo
