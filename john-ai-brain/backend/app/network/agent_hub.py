"""Opt-in Internet Knowledge Updater & External AI Agent Hub.

Disabled by default (internet_updates_enabled=false). Remote agents never receive
access to local tools, files, or credentials.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import get_settings
from app.database.sqlite import connect_db, init_schema
from app.knowledge.engine import knowledge_engine

ALLOWED_UPDATE_DOMAINS = frozenset(
    {
        "docs.python.org",
        "fastapi.tiangolo.com",
        "github.com",
        "raw.githubusercontent.com",
        "en.wikipedia.org",
        "te.wikipedia.org",
    }
)


def _validate_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        raise PermissionError("Only HTTPS URLs are permitted for knowledge updates.")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_UPDATE_DOMAINS:
        raise PermissionError(
            f"Domain '{host}' is not in ALLOWED_UPDATE_DOMAINS: {sorted(ALLOWED_UPDATE_DOMAINS)}"
        )
    return url.strip()


class AgentNetworkHub:
    def _connect(self):
        conn = connect_db(get_settings().sqlite_path)
        init_schema(conn)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS external_agents (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                endpoint_url TEXT NOT NULL,
                capabilities TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.commit()
        return conn

    def register_agent(self, *, name: str, endpoint_url: str, capabilities: str = "read_only_qa") -> dict[str, Any]:
        parsed = urlparse(endpoint_url.strip())
        if parsed.scheme != "https":
            raise PermissionError("External agents must use HTTPS endpoints.")
        agent_id = uuid.uuid4().hex[:16]
        now = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO external_agents (id, name, endpoint_url, capabilities, enabled, created_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (agent_id, name.strip()[:120], endpoint_url.strip()[:300], capabilities.strip()[:200], now),
            )
            conn.commit()
        finally:
            conn.close()
        return {
            "id": agent_id,
            "name": name.strip(),
            "endpoint_url": endpoint_url.strip(),
            "capabilities": capabilities.strip(),
            "enabled": False,
            "local_tool_access": False,
            "created_at": now,
        }

    def list_agents(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM external_agents ORDER BY created_at DESC").fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    async def fetch_and_index_update(self, url: str, *, title: str | None = None) -> dict[str, Any]:
        settings = get_settings()
        if not settings.internet_updates_enabled:
            raise PermissionError(
                "Internet knowledge updates are disabled (internet_updates_enabled=false). "
                "Enable explicitly in .env to fetch allow-listed public docs."
            )
        safe_url = _validate_url(url)
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.get(safe_url)
        if res.status_code >= 400:
            raise RuntimeError(f"Update fetch failed ({res.status_code}) from {safe_url}")

        text = res.text[:40_000]
        indexed = knowledge_engine.index_document(
            title=title or f"Update: {urlparse(safe_url).hostname}",
            path=safe_url,
            content=text,
            mime_type="text/plain",
        )
        return {
            "status": "indexed",
            "untrusted_external_content": True,
            **indexed,
        }


agent_hub = AgentNetworkHub()
