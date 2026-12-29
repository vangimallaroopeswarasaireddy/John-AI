"""Local-first document chunking, SQLite indexing, freshness tracking, and hybrid cosine retrieval."""

from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import get_settings
from app.database.migrations import apply_v2_migrations
from app.database.sqlite import connect_db, init_schema

_WORD_RE = re.compile(r"[a-z0-9_\u0C00-\u0C7F]+")


def chunk_text(text: str, *, chunk_size: int = 500, overlap: int = 80) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    size = max(100, chunk_size)
    step = max(20, size - max(0, min(overlap, size // 2)))
    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        piece = cleaned[start : start + size].strip()
        if piece:
            chunks.append(piece)
        if start + size >= len(cleaned):
            break
        start += step
    return chunks


def _tokenize(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return round(dot / (norm_a * norm_b), 6)


def _compute_is_stale(fetched_at: str | None, stale_after_days: int) -> bool:
    if not fetched_at:
        return False
    try:
        ts = datetime.fromisoformat(fetched_at)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) > (ts + timedelta(days=max(1, stale_after_days)))
    except Exception:
        return False


class KnowledgeEngine:
    def __init__(self, db_path: str | None = None) -> None:
        self._db_path = db_path

    def _connect(self):
        conn = connect_db(self._db_path or get_settings().sqlite_path)
        init_schema(conn)
        apply_v2_migrations(conn)
        return conn

    def index_document(
        self,
        *,
        title: str,
        path: str,
        content: str,
        mime_type: str = "text/plain",
        chunk_size: int = 500,
        source_url: str | None = None,
        verified_source: bool = False,
        published_at: str | None = None,
        stale_after_days: int = 14,
    ) -> dict[str, Any]:
        chunks = chunk_text(content, chunk_size=chunk_size)
        if not chunks:
            raise ValueError("Document content cannot be empty.")

        doc_id = uuid.uuid4().hex[:16]
        now = datetime.now(timezone.utc).isoformat()
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO documents (
                    id, title, path, mime_type, created_at,
                    content_hash, source_url, verified_source, published_at, fetched_at, stale_after_days
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    title.strip()[:200],
                    path.strip()[:500],
                    mime_type[:80],
                    now,
                    content_hash,
                    source_url,
                    1 if verified_source else 0,
                    published_at,
                    now,
                    max(1, int(stale_after_days)),
                ),
            )
            chunk_ids: list[str] = []
            for idx, chunk in enumerate(chunks):
                cid = uuid.uuid4().hex[:16]
                chunk_ids.append(cid)
                conn.execute(
                    "INSERT INTO document_chunks (id, document_id, chunk_index, content, created_at) VALUES (?, ?, ?, ?, ?)",
                    (cid, doc_id, idx, chunk, now),
                )
            conn.commit()
        finally:
            conn.close()

        return {
            "document_id": doc_id,
            "title": title.strip(),
            "path": path.strip(),
            "source_url": source_url,
            "verified_source": verified_source,
            "content_hash": content_hash,
            "chunk_count": len(chunks),
            "chunk_ids": chunk_ids,
            "fetched_at": now,
            "stale_after_days": stale_after_days,
            "created_at": now,
        }

    def store_embedding(self, *, chunk_id: str, model: str, vector: list[float]) -> dict[str, Any]:
        if not vector:
            raise ValueError("Embedding vector cannot be empty.")
        emb_id = uuid.uuid4().hex[:16]
        now = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO embeddings (id, chunk_id, model, vector_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (emb_id, chunk_id, model[:120], json.dumps(vector), now),
            )
            conn.commit()
        finally:
            conn.close()
        return {"embedding_id": emb_id, "chunk_id": chunk_id, "model": model, "dimensions": len(vector)}

    def vector_search(self, query_vector: list[float], *, limit: int = 5) -> list[dict[str, Any]]:
        if not query_vector:
            return []
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT e.chunk_id, e.model, e.vector_json,
                       c.document_id, c.chunk_index, c.content,
                       d.title, d.path, d.source_url, d.verified_source, d.fetched_at, d.stale_after_days
                FROM embeddings e
                JOIN document_chunks c ON c.id = e.chunk_id
                JOIN documents d ON d.id = c.document_id
                """
            ).fetchall()
        finally:
            conn.close()

        scored: list[dict[str, Any]] = []
        for row in rows:
            vec = json.loads(row["vector_json"])
            sim = cosine_similarity(query_vector, vec)
            if sim <= 0:
                continue
            scored.append(
                {
                    "document_id": row["document_id"],
                    "chunk_id": row["chunk_id"],
                    "chunk_index": row["chunk_index"],
                    "title": row["title"],
                    "path": row["path"],
                    "source_url": row["source_url"],
                    "verified_source": bool(row["verified_source"]),
                    "is_stale": _compute_is_stale(row["fetched_at"], row["stale_after_days"] or 14),
                    "model": row["model"],
                    "score": sim,
                    "snippet": row["content"][:320],
                }
            )
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[: max(1, min(limit, 25))]

    def list_documents(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT d.*, COUNT(c.id) AS chunk_count
                FROM documents d
                LEFT JOIN document_chunks c ON c.document_id = d.id
                GROUP BY d.id
                ORDER BY d.created_at DESC
                """
            ).fetchall()
        finally:
            conn.close()
        out = []
        for r in rows:
            item = dict(r)
            item["verified_source"] = bool(item.get("verified_source"))
            item["is_stale"] = _compute_is_stale(item.get("fetched_at"), item.get("stale_after_days") or 14)
            out.append(item)
        return out

    def delete_document(self, document_id: str) -> bool:
        conn = self._connect()
        try:
            cur = conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def search(self, query: str, *, limit: int = 5) -> list[dict[str, Any]]:
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []

        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT c.id AS chunk_id, c.document_id, c.chunk_index, c.content,
                       d.title, d.path, d.source_url, d.verified_source, d.fetched_at, d.stale_after_days
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
                """
            ).fetchall()
        finally:
            conn.close()

        scored: list[dict[str, Any]] = []
        for row in rows:
            c_tokens = _tokenize(row["content"])
            overlap = q_tokens & c_tokens
            if not overlap:
                continue
            score = round(len(overlap) / len(q_tokens), 4)
            scored.append(
                {
                    "document_id": row["document_id"],
                    "chunk_id": row["chunk_id"],
                    "chunk_index": row["chunk_index"],
                    "title": row["title"],
                    "path": row["path"],
                    "source_url": row["source_url"],
                    "verified_source": bool(row["verified_source"]),
                    "is_stale": _compute_is_stale(row["fetched_at"], row["stale_after_days"] or 14),
                    "score": score,
                    "snippet": row["content"][:320],
                }
            )
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[: max(1, min(limit, 25))]

    def stats(self) -> dict[str, int]:
        conn = self._connect()
        try:
            docs = int(conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0])
            chunks = int(conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0])
            embs = int(conn.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0])
        finally:
            conn.close()
        return {"documents": docs, "chunks": chunks, "embeddings": embs}


knowledge_engine = KnowledgeEngine()
