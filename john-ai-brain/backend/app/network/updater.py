"""Brain Update Manager: safe HTTPS knowledge refresh, pause/resume, history, and real summaries."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import get_settings
from app.database.migrations import apply_v2_migrations
from app.database.sqlite import connect_db, init_schema
from app.knowledge.engine import knowledge_engine
from app.network.agent_hub import ALLOWED_UPDATE_DOMAINS, _validate_url

_SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.I | re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


def sanitize_untrusted_html(raw: str) -> str:
    """Strip scripts/styles/tags so retrieved web content is indexed strictly as inert text."""
    stripped = _SCRIPT_STYLE_RE.sub(" ", raw)
    stripped = _TAG_RE.sub(" ", stripped)
    return _SPACE_RE.sub(" ", stripped).strip()


class BrainUpdateManager:
    def _connect(self):
        conn = connect_db(get_settings().sqlite_path)
        init_schema(conn)
        apply_v2_migrations(conn)
        return conn

    def is_paused(self) -> bool:
        conn = self._connect()
        try:
            row = conn.execute("SELECT value_json FROM settings WHERE key = 'updates_paused'").fetchone()
        finally:
            conn.close()
        if row:
            try:
                return bool(json.loads(row["value_json"]))
            except Exception:
                return False
        return False

    def set_paused(self, paused: bool) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO settings (key, value_json, updated_at)
                VALUES ('updates_paused', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (json.dumps(bool(paused)), now),
            )
            conn.commit()
        finally:
            conn.close()
        return {"paused": bool(paused), "updated_at": now}

    def status(self) -> dict[str, Any]:
        settings = get_settings()
        docs = knowledge_engine.list_documents()
        stale_count = sum(1 for d in docs if d.get("is_stale"))
        history = self.history(limit=10)
        return {
            "internet_updates_enabled": settings.internet_updates_enabled,
            "paused": self.is_paused(),
            "allowed_domains": sorted(ALLOWED_UPDATE_DOMAINS),
            "total_documents": len(docs),
            "stale_documents": stale_count,
            "last_update_at": history[0]["created_at"] if history else None,
        }

    def _record_update(
        self,
        *,
        url: str,
        domain: str,
        status: str,
        summary: str,
        document_id: str | None = None,
        content_hash: str | None = None,
        chunk_count: int = 0,
        error: str | None = None,
    ) -> dict[str, Any]:
        upd_id = uuid.uuid4().hex[:16]
        now = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO knowledge_updates (
                    id, url, domain, document_id, content_hash, status, chunk_count, summary, error, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (upd_id, url[:500], domain[:120], document_id, content_hash, status, chunk_count, summary[:400], error, now),
            )
            conn.commit()
        finally:
            conn.close()
        return {
            "id": upd_id,
            "url": url,
            "domain": domain,
            "document_id": document_id,
            "content_hash": content_hash,
            "status": status,
            "chunk_count": chunk_count,
            "summary": summary,
            "error": error,
            "created_at": now,
        }

    async def refresh_source(
        self,
        url: str,
        *,
        title: str | None = None,
        stale_after_days: int = 14,
    ) -> dict[str, Any]:
        settings = get_settings()
        if not settings.internet_updates_enabled:
            raise PermissionError(
                "Internet updates are disabled (internet_updates_enabled=false). Enable explicitly in .env."
            )
        if self.is_paused():
            raise PermissionError("Brain Update Manager is currently paused. Resume before refreshing.")

        safe_url = _validate_url(url)
        domain = (urlparse(safe_url).hostname or "").lower()
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                res = await client.get(safe_url)
            if res.status_code >= 400:
                msg = f"HTTP {res.status_code} from {domain}"
                self._record_update(url=safe_url, domain=domain, status="error", summary="Fetch failed.", error=msg)
                raise RuntimeError(msg)

            cleaned_text = sanitize_untrusted_html(res.text)[:40_000]
            digest = hashlib.sha256(cleaned_text.encode("utf-8")).hexdigest()
            indexed = knowledge_engine.index_document(
                title=title or f"Verified Source: {domain}",
                path=safe_url,
                content=cleaned_text,
                source_url=safe_url,
                verified_source=True,
                stale_after_days=stale_after_days,
            )
            rec = self._record_update(
                url=safe_url,
                domain=domain,
                status="indexed",
                summary=f"Indexed {indexed['chunk_count']} chunk(s) from allow-listed domain {domain}.",
                document_id=indexed["document_id"],
                content_hash=digest,
                chunk_count=indexed["chunk_count"],
            )
            return {**rec, "untrusted_external_content": True, "document": indexed}
        except (PermissionError, RuntimeError):
            raise
        except Exception as exc:
            self._record_update(url=safe_url, domain=domain, status="error", summary="Refresh error.", error=str(exc)[:300])
            raise

    def history(self, limit: int = 30) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM knowledge_updates ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def summary(self, window: str = "daily") -> dict[str, Any]:
        days = 7 if window == "weekly" else 1
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM knowledge_updates WHERE created_at >= ? ORDER BY created_at DESC",
                (cutoff,),
            ).fetchall()
        finally:
            conn.close()
        items = [dict(r) for r in rows]
        indexed_count = sum(1 for r in items if r["status"] == "indexed")
        error_count = sum(1 for r in items if r["status"] == "error")
        total_chunks = sum(int(r["chunk_count"] or 0) for r in items)
        return {
            "window": "weekly" if days == 7 else "daily",
            "since": cutoff,
            "total_updates": len(items),
            "indexed_count": indexed_count,
            "error_count": error_count,
            "chunks_added": total_chunks,
            "sources": list({r["url"] for r in items}),
        }


update_manager = BrainUpdateManager()
