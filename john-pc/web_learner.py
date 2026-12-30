"""Phase 3 safe continual web knowledge learner for JOHN PC Assistant.

Pipeline: allow-listed RSS/Atom -> trafilatura body extraction -> SHA-256 dedup ->
chunk_text(1000, 150) -> Ollama nomic-embed-text (768d) -> atomic SQLite FTS5 + sqlite-vec RRF.

Unapproved sources stay status='pending' and are excluded from search_knowledge().
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import struct
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "knowledge.db"
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
EMBED_DIM = 768
MIN_SQLITE_VERSION = (3, 41, 0)

ALLOWED_DOMAINS: frozenset[str] = frozenset(
    {"python.org", "docs.python.org", "github.com", "ollama.com", "huggingface.co", "arxiv.org", "rss.arxiv.org"}
)
TRUSTED_FEEDS: list[str] = [
    "https://www.python.org/downloads/feed.rss",
    "https://github.com/ollama/ollama/releases.atom",
    "https://huggingface.co/blog/feed.xml",
    "https://rss.arxiv.org/rss/cs.AI",
]
AUTO_APPROVE_TRUSTED = False
MAX_FEED_BYTES = 2_000_000
MAX_PAGE_BYTES = 3_000_000
MAX_ITEMS_PER_FEED = 10
MIN_EXTRACTED_CHARS = 120
USER_AGENT = "JohnPC-WebLearner/0.1 (local-personal-rag)"
ATOM_NS = {"a": "http://www.w3.org/2005/Atom"}


def _check_sqlite_version() -> None:
    parts = tuple(int(x) for x in sqlite3.sqlite_version.split(".")[:3])
    if parts < MIN_SQLITE_VERSION:
        raise RuntimeError(
            f"SQLite {sqlite3.sqlite_version} is too old; requires >= 3.41.0 for FTS5 + sqlite-vec."
        )


def _pack_f32(vector: list[float]) -> bytes:
    return struct.pack(f"<{len(vector)}f", *vector)


def is_allowed_url(url: str) -> tuple[bool, str]:
    """Allow only HTTPS URLs matching ALLOWED_DOMAINS exactly or as a strict subdomain."""
    try:
        parsed = urllib.parse.urlparse(url.strip())
    except ValueError:
        return False, ""
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        return False, ""
    host = parsed.hostname.lower().rstrip(".")
    for allowed in ALLOWED_DOMAINS:
        if host == allowed or host.endswith("." + allowed):
            return True, host
    return False, host


def connect_knowledge_db(db_path: Path | None = None, *, load_vec: bool = True) -> sqlite3.Connection:
    """Open knowledge.db in WAL mode with foreign keys and optional sqlite-vec extension."""
    _check_sqlite_version()
    target = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    if load_vec:
        try:
            import sqlite_vec  # type: ignore[import-not-found]
        except ImportError as exc:
            conn.close()
            raise RuntimeError(
                "sqlite-vec is not installed. Run: pip install sqlite-vec"
            ) from exc
        conn.enable_load_extension(True)
        try:
            sqlite_vec.load(conn)
        finally:
            conn.enable_load_extension(False)
    return conn


def init_knowledge_db(db_path: Path | None = None, *, load_vec: bool = True) -> None:
    """Create sources, chunks, chunks_fts, and (if load_vec) chunk_vectors tables."""
    conn = connect_knowledge_db(db_path, load_vec=load_vec)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                domain TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                fetched_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                content,
                content='chunks',
                content_rowid='id',
                tokenize='porter unicode61'
            )
            """
        )
        if load_vec:
            conn.execute(
                f"""
                CREATE VIRTUAL TABLE IF NOT EXISTS chunk_vectors USING vec0(
                    embedding float[{EMBED_DIM}] distance_metric=cosine
                )
                """
            )
        conn.commit()
    finally:
        conn.close()


def chunk_text(text: str, max_chars: int = 1000, overlap: int = 150) -> list[str]:
    """Split text into overlapping chunks snapped to whitespace boundaries when possible."""
    cleaned = re.sub(r"\r\n?", "\n", text).strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    total = len(cleaned)
    step_floor = max(1, max_chars - overlap)

    while start < total:
        end = min(start + max_chars, total)
        if end < total:
            split_pos = cleaned.rfind(" ", start + overlap, end)
            if split_pos == -1:
                split_pos = cleaned.rfind("\n", start + overlap, end)
            if split_pos > start:
                end = split_pos
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= total:
            break
        next_start = max(start + 1, end - overlap)
        start = min(next_start, start + step_floor) if next_start <= start else next_start
    return chunks


def _fetch_bytes(url: str, max_bytes: int, timeout: float = 15.0) -> bytes:
    allowed, _ = is_allowed_url(url)
    if not allowed:
        raise ValueError(f"Blocked non-allow-listed URL: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        final_allowed, _ = is_allowed_url(resp.geturl())
        if not final_allowed:
            raise ValueError(f"Blocked redirect to non-allow-listed URL: {resp.geturl()}")
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"Response exceeded {max_bytes} byte safety limit: {url}")
    return data


def parse_feed_items(xml_bytes: bytes, max_items: int = MAX_ITEMS_PER_FEED) -> list[dict[str, str]]:
    """Parse RSS 2.0 or Atom XML bytes into a bounded list of {title, url} dicts."""
    root = ET.fromstring(xml_bytes)
    items: list[dict[str, str]] = []

    # RSS 2.0
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if link:
            items.append({"title": title or link, "url": link})
        if len(items) >= max_items:
            return items

    # Atom
    for entry in root.findall("a:entry", ATOM_NS):
        title = (entry.findtext("a:title", default="", namespaces=ATOM_NS) or "").strip()
        link = ""
        for link_el in entry.findall("a:link", ATOM_NS):
            href = (link_el.attrib.get("href") or "").strip()
            rel = (link_el.attrib.get("rel") or "alternate").strip()
            if href and rel == "alternate":
                link = href
                break
            if href and not link:
                link = href
        if link:
            items.append({"title": title or link, "url": link})
        if len(items) >= max_items:
            return items

    return items


def extract_article_text(html_text: str) -> str:
    """Extract clean article text via trafilatura (comments excluded, tables kept)."""
    try:
        import trafilatura  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "trafilatura is not installed. Run: pip install trafilatura"
        ) from exc
    extracted = trafilatura.extract(
        html_text,
        include_comments=False,
        include_tables=True,
    )
    return (extracted or "").strip()


def embed_texts(texts: list[str], *, is_query: bool = False, model: str = EMBED_MODEL) -> list[list[float]]:
    """Embed chunks or queries via local Ollama nomic-embed-text and enforce 768 dims."""
    if not texts:
        return []
    try:
        import ollama  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("ollama Python package is not installed. Run: pip install ollama") from exc

    prefix = "search_query: " if is_query else "search_document: "
    payload = [prefix + t for t in texts]
    res = ollama.embed(model=model, input=payload)
    vectors = res.embeddings if hasattr(res, "embeddings") else res["embeddings"]
    if len(vectors) != len(texts):
        raise RuntimeError(f"Expected {len(texts)} embedding(s), received {len(vectors)}.")
    validated: list[list[float]] = []
    for vec in vectors:
        fvec = [float(x) for x in vec]
        if len(fvec) != EMBED_DIM:
            raise RuntimeError(f"Expected {EMBED_DIM}-dim embedding, received {len(fvec)}.")
        validated.append(fvec)
    return validated


def ingest_document(
    *,
    url: str,
    title: str,
    text: str,
    db_path: Path | None = None,
    auto_approve: bool = AUTO_APPROVE_TRUSTED,
    embed_fn=None,
) -> str:
    """Atomically store or update a document and its FTS5 + vector rows.

    Returns 'added', 'updated', or 'unchanged'.
    """
    allowed, domain = is_allowed_url(url)
    if not allowed:
        raise ValueError(f"URL domain not allow-listed: {url}")

    cleaned = text.strip()
    if len(cleaned) < MIN_EXTRACTED_CHARS:
        raise ValueError(f"Extracted text shorter than {MIN_EXTRACTED_CHARS} chars.")

    content_hash = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
    now_utc = datetime.now(timezone.utc).isoformat()
    init_knowledge_db(db_path, load_vec=True)

    conn = connect_knowledge_db(db_path, load_vec=True)
    try:
        existing = conn.execute(
            "SELECT id, content_hash FROM sources WHERE url = ?",
            (url,),
        ).fetchone()
        if existing and existing["content_hash"] == content_hash:
            return "unchanged"

        chunks = chunk_text(cleaned, max_chars=1000, overlap=150)
        if not chunks:
            raise ValueError("Document yielded zero chunks after splitting.")

        embedder = embed_fn or (lambda items: embed_texts(items, is_query=False))
        vectors = embedder(chunks)
        if len(vectors) != len(chunks):
            raise RuntimeError("Embedding count mismatch.")
        for vec in vectors:
            if len(vec) != EMBED_DIM:
                raise RuntimeError(f"Embedding dimension must be {EMBED_DIM}.")

        status = "approved" if auto_approve else "pending"
        with conn:
            if existing:
                source_id = int(existing["id"])
                old_rows = conn.execute(
                    "SELECT id, content FROM chunks WHERE source_id = ?",
                    (source_id,),
                ).fetchall()
                for row in old_rows:
                    conn.execute(
                        "INSERT INTO chunks_fts(chunks_fts, rowid, content) VALUES ('delete', ?, ?)",
                        (int(row["id"]), row["content"]),
                    )
                    conn.execute("DELETE FROM chunk_vectors WHERE rowid = ?", (int(row["id"]),))
                conn.execute("DELETE FROM chunks WHERE source_id = ?", (source_id,))
                conn.execute(
                    """
                    UPDATE sources
                    SET title = ?, domain = ?, content_hash = ?, status = ?, fetched_at = ?
                    WHERE id = ?
                    """,
                    (title.strip()[:300], domain, content_hash, status, now_utc, source_id),
                )
                outcome = "updated"
            else:
                cur = conn.execute(
                    """
                    INSERT INTO sources (url, title, domain, content_hash, status, fetched_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (url, title.strip()[:300], domain, content_hash, status, now_utc),
                )
                source_id = int(cur.lastrowid or 0)
                outcome = "added"

            for idx, (chunk_str, vec) in enumerate(zip(chunks, vectors)):
                cur = conn.execute(
                    "INSERT INTO chunks (source_id, chunk_index, content) VALUES (?, ?, ?)",
                    (source_id, idx, chunk_str),
                )
                chunk_id = int(cur.lastrowid or 0)
                conn.execute(
                    "INSERT INTO chunks_fts(rowid, content) VALUES (?, ?)",
                    (chunk_id, chunk_str),
                )
                conn.execute(
                    "INSERT INTO chunk_vectors(rowid, embedding) VALUES (?, ?)",
                    (chunk_id, _pack_f32(vec)),
                )
        return outcome
    finally:
        conn.close()


def _sanitize_fts_query(query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9_]+", query)[:12]
    return " OR ".join(tokens)


def search_knowledge(
    query: str,
    *,
    top_k: int = 4,
    rrf_k: int = 60,
    db_path: Path | None = None,
    embed_fn=None,
) -> list[dict[str, Any]]:
    """Hybrid search over status='approved' sources fusing sqlite-vec KNN + FTS5 BM25 via RRF."""
    cleaned = query.strip()
    if not cleaned:
        return []
    init_knowledge_db(db_path, load_vec=True)

    embedder = embed_fn or (lambda items: embed_texts(items, is_query=True))
    query_vec = embedder([cleaned])[0]
    knn_k = max(top_k * 5, 10)

    conn = connect_knowledge_db(db_path, load_vec=True)
    try:
        scores: dict[int, float] = {}
        rows_by_id: dict[int, dict[str, Any]] = {}

        # Vector KNN (approved sources only)
        vec_rows = conn.execute(
            """
            SELECT c.id, c.content, s.title, s.url, s.fetched_at, v.distance
            FROM chunk_vectors v
            JOIN chunks c ON c.id = v.rowid
            JOIN sources s ON s.id = c.source_id
            WHERE v.embedding MATCH ? AND k = ? AND s.status = 'approved'
            ORDER BY v.distance ASC
            """,
            (_pack_f32(query_vec), knn_k),
        ).fetchall()
        for rank, row in enumerate(vec_rows, start=1):
            cid = int(row["id"])
            scores[cid] = scores.get(cid, 0.0) + (1.0 / (rrf_k + rank))
            rows_by_id[cid] = {
                "id": cid,
                "content": row["content"],
                "title": row["title"],
                "url": row["url"],
                "fetched_at": row["fetched_at"],
            }

        # FTS5 BM25 (approved sources only)
        fts_query = _sanitize_fts_query(cleaned)
        if fts_query:
            fts_rows = conn.execute(
                """
                SELECT c.id, c.content, s.title, s.url, s.fetched_at
                FROM chunks_fts
                JOIN chunks c ON c.id = chunks_fts.rowid
                JOIN sources s ON s.id = c.source_id
                WHERE chunks_fts MATCH ? AND s.status = 'approved'
                ORDER BY bm25(chunks_fts) ASC
                LIMIT ?
                """,
                (fts_query, knn_k),
            ).fetchall()
            for rank, row in enumerate(fts_rows, start=1):
                cid = int(row["id"])
                scores[cid] = scores.get(cid, 0.0) + (1.0 / (rrf_k + rank))
                rows_by_id.setdefault(
                    cid,
                    {
                        "id": cid,
                        "content": row["content"],
                        "title": row["title"],
                        "url": row["url"],
                        "fetched_at": row["fetched_at"],
                    },
                )

        ranked_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)[:top_k]
        return [{**rows_by_id[cid], "score": round(scores[cid], 6)} for cid in ranked_ids]
    finally:
        conn.close()


def list_pending(db_path: Path | None = None) -> list[dict[str, Any]]:
    """List pending sources awaiting user review."""
    init_knowledge_db(db_path, load_vec=False)
    conn = connect_knowledge_db(db_path, load_vec=False)
    try:
        rows = conn.execute(
            """
            SELECT id, title, url, domain, fetched_at
            FROM sources
            WHERE status = 'pending'
            ORDER BY id DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def approve_all_pending(db_path: Path | None = None) -> int:
    """Approve all pending sources so search_knowledge() can retrieve them."""
    init_knowledge_db(db_path, load_vec=False)
    conn = connect_knowledge_db(db_path, load_vec=False)
    try:
        cur = conn.execute("UPDATE sources SET status = 'approved' WHERE status = 'pending'")
        conn.commit()
        return int(cur.rowcount or 0)
    finally:
        conn.close()


def run_learning_cycle(
    *,
    feeds: list[str] | None = None,
    db_path: Path | None = None,
    auto_approve: bool = AUTO_APPROVE_TRUSTED,
) -> dict[str, int]:
    """Fetch allow-listed feeds, extract article bodies, dedup by SHA-256, and embed."""
    summary = {"added": 0, "updated": 0, "unchanged": 0, "skipped_or_failed": 0}
    target_feeds = feeds if feeds is not None else TRUSTED_FEEDS

    for feed_url in target_feeds:
        try:
            feed_xml = _fetch_bytes(feed_url, MAX_FEED_BYTES)
            entries = parse_feed_items(feed_xml, max_items=MAX_ITEMS_PER_FEED)
            print(f"Feed {feed_url}: {len(entries)} item(s)")
        except (urllib.error.URLError, ValueError, ET.ParseError, OSError) as exc:
            print(f"Skipped feed {feed_url}: {exc}")
            summary["skipped_or_failed"] += 1
            continue

        for entry in entries:
            art_url = entry["url"]
            art_title = entry["title"]
            allowed, _ = is_allowed_url(art_url)
            if not allowed:
                print(f"Blocked non-allow-listed item URL: {art_url}")
                summary["skipped_or_failed"] += 1
                continue
            try:
                html_bytes = _fetch_bytes(art_url, MAX_PAGE_BYTES)
                html_text = html_bytes.decode("utf-8", errors="replace")
                article_text = extract_article_text(html_text)
                if len(article_text) < MIN_EXTRACTED_CHARS:
                    print(f"Skipped short extraction ({len(article_text)} chars): {art_url}")
                    summary["skipped_or_failed"] += 1
                    continue
                outcome = ingest_document(
                    url=art_url,
                    title=art_title,
                    text=article_text,
                    db_path=db_path,
                    auto_approve=auto_approve,
                )
                print(f"{outcome}: {art_title} ({art_url})")
                summary[outcome] += 1
            except Exception as exc:
                print(f"Skipped item {art_url}: {exc}")
                summary["skipped_or_failed"] += 1

    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="JOHN Phase 3 hybrid RAG web learner.")
    parser.add_argument("--list-pending", action="store_true", help="List pending sources.")
    parser.add_argument("--approve-all", action="store_true", help="Approve all pending sources.")
    parser.add_argument("--query", type=str, default="", help="Run hybrid RRF search.")
    args = parser.parse_args()

    if args.list_pending:
        print(json.dumps(list_pending(), indent=2, ensure_ascii=False))
        return 0
    if args.approve_all:
        count = approve_all_pending()
        print(f"Approved {count} pending source(s).")
        return 0
    if args.query:
        hits = search_knowledge(args.query, top_k=4)
        print(json.dumps(hits, indent=2, ensure_ascii=False))
        return 0

    summary = run_learning_cycle()
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
