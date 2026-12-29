"""Phase 4 tests for john AI Brain: advanced typed memory, provenance, consent, expiry, secret guard."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402


def test_advanced_memory_lifecycle_and_safety(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "phase4_mem.db"))
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            # Unconsented memory rejected
            denied = client.post(
                "/api/v1/memory",
                json={"memory_type": "preference", "content": "Dark mode", "consented": False},
            )
            assert denied.status_code == 403

            # Secret rejected
            sec = client.post(
                "/api/v1/memory",
                json={"memory_type": "semantic", "content": "api_key=sk-1234567890abcdef"},
            )
            assert sec.status_code == 400

            # Valid typed memory with source provenance saved
            saved = client.post(
                "/api/v1/memory",
                json={
                    "memory_type": "procedural",
                    "content": "Always run pytest before merging changes.",
                    "source_type": "user",
                    "source_ref": "chat:session1",
                    "confidence": 0.95,
                },
            )
            assert saved.status_code == 201
            mem_id = saved.json()["id"]

            # Expired memory hidden by default
            client.post(
                "/api/v1/memory",
                json={
                    "memory_type": "working",
                    "content": "Temporary expired note",
                    "expires_at": "2020-01-01T00:00:00+00:00",
                },
            )

            listed = client.get("/api/v1/memory?memory_type=procedural&q=pytest")
            assert listed.status_code == 200
            assert len(listed.json()["memories"]) == 1
            assert listed.json()["memories"][0]["source_ref"] == "chat:session1"

            no_exp = client.get("/api/v1/memory?memory_type=working")
            assert len(no_exp.json()["memories"]) == 0
            with_exp = client.get("/api/v1/memory?memory_type=working&include_expired=true")
            assert len(with_exp.json()["memories"]) == 1

            # Edit and delete
            edited = client.patch(
                f"/api/v1/memory/{mem_id}",
                json={"content": "Always run pytest and npm build before merging."},
            )
            assert edited.status_code == 200
            assert "npm build" in edited.json()["content"]

            deleted = client.delete(f"/api/v1/memory/{mem_id}")
            assert deleted.status_code == 200
            assert deleted.json()["deleted"] is True
    finally:
        get_settings.cache_clear()
