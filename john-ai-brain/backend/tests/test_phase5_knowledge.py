"""Phase 5 tests for john AI Brain knowledge indexing and attributed search."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_settings  # noqa: E402
from app.knowledge.engine import chunk_text  # noqa: E402
from app.main import app  # noqa: E402


def test_chunk_text_splits_with_overlap():
    text = "alpha " * 120
    chunks = chunk_text(text, chunk_size=200, overlap=40)
    assert len(chunks) >= 3
    assert all(len(c) <= 200 for c in chunks)


def test_knowledge_index_and_search_returns_sources(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "phase5_kb.db"))
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            idx = client.post(
                "/api/v1/knowledge/index",
                json={
                    "title": "GPU Notes",
                    "path": "docs/gpu.md",
                    "content": "RTX 3050 6GB VRAM runs qwen3.5:4b sequentially with 4096 context window.",
                },
            )
            assert idx.status_code == 201
            assert idx.json()["chunk_count"] == 1

            res = client.post(
                "/api/v1/knowledge/search",
                json={"query": "RTX 3050 context window", "limit": 5},
            )
            assert res.status_code == 200
            body = res.json()
            assert body["count"] == 1
            assert body["results"][0]["title"] == "GPU Notes"
            assert body["results"][0]["path"] == "docs/gpu.md"
            assert body["results"][0]["score"] > 0.5
    finally:
        get_settings.cache_clear()
