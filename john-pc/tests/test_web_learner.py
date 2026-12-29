"""Unit tests for web_learner.py (allow-lists, dedup, pending isolation, atomic updates, RRF)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import web_learner as wl  # noqa: E402


def _fake_embed(texts: list[str]) -> list[list[float]]:
    vecs: list[list[float]] = []
    for t in texts:
        vec = [0.0] * wl.EMBED_DIM
        vec[0] = 1.0 if "ollama" in t.lower() else 0.0
        vec[1] = 1.0 if "python" in t.lower() else 0.0
        vec[2] = 0.1
        vecs.append(vec)
    return vecs


def test_domain_allowlist_and_parsers():
    assert wl.is_allowed_url("https://docs.python.org/3/")[0] is True
    assert wl.is_allowed_url("https://github.com/ollama/ollama")[0] is True
    assert wl.is_allowed_url("http://python.org")[0] is False
    assert wl.is_allowed_url("https://evilpython.org")[0] is False
    assert wl.is_allowed_url("https://example.com")[0] is False

    rss = b"<rss><channel><item><title>Py 3.12</title><link>https://www.python.org/downloads/release/python-3120/</link></item></channel></rss>"
    atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Ollama v0.40</title><link rel="alternate" href="https://github.com/ollama/ollama/releases/tag/v0.40.0"/></entry></feed>'
    assert wl.parse_feed_items(rss)[0]["title"] == "Py 3.12"
    assert wl.parse_feed_items(atom)[0]["title"] == "Ollama v0.40"


def test_chunk_text_overlap_and_fts_sanitize():
    chunks = wl.chunk_text("token " * 500, max_chars=1000, overlap=150)
    assert len(chunks) >= 3
    assert all(len(c) <= 1000 for c in chunks)
    san = wl._sanitize_fts_query('ollama "qwen3.5" -- DROP TABLE;')
    assert '"' not in san and ";" not in san and "OR" in san


@pytest.mark.skipif(
    importlib.util.find_spec("sqlite_vec") is None,
    reason="sqlite-vec not installed in this Python interpreter",
)
def test_pending_isolation_dedup_and_atomic_update(tmp_path: Path):
    db = tmp_path / "knowledge.db"
    url = "https://github.com/ollama/ollama/releases/tag/v0.40.99"
    body_v1 = "Ollama release v0.40.99 improves local tool calling reliability and Windows support. " * 4
    body_v2 = "Ollama release v0.40.99 updated notes adding Python 3.12 RAG vector improvements. " * 4

    assert wl.ingest_document(url=url, title="v0.40.99", text=body_v1, db_path=db, embed_fn=_fake_embed) == "added"
    # Unapproved pending item must NOT appear in search_knowledge()
    assert wl.search_knowledge("ollama release", db_path=db, embed_fn=_fake_embed) == []
    assert len(wl.list_pending(db_path=db)) == 1

    # Duplicate content hash skips re-embedding
    assert wl.ingest_document(url=url, title="v0.40.99", text=body_v1, db_path=db, embed_fn=_fake_embed) == "unchanged"

    # Approve and confirm RRF retrieval
    assert wl.approve_all_pending(db_path=db) == 1
    hits = wl.search_knowledge("ollama release", db_path=db, embed_fn=_fake_embed)
    assert len(hits) == 1
    assert hits[0]["url"] == url

    # Updated content replaces old chunks atomically and resets status to pending
    assert wl.ingest_document(url=url, title="v0.40.99", text=body_v2, db_path=db, embed_fn=_fake_embed) == "updated"
    assert wl.search_knowledge("ollama release", db_path=db, embed_fn=_fake_embed) == []
    wl.approve_all_pending(db_path=db)
    hits2 = wl.search_knowledge("Python RAG", db_path=db, embed_fn=_fake_embed)
    assert len(hits2) == 1 and "RAG vector" in hits2[0]["content"]
