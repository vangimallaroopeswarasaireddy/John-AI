"""Phase 9 integration tests: SQLite persistence, search, deletion, and secret blocking."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app.api.routes as routes_mod  # noqa: E402
from app.main import app  # noqa: E402
from app.memory.repository import MemoryRepository  # noqa: E402


def test_sqlite_memory_persists_across_instances(tmp_path: Path):
    db_file = tmp_path / "memory_test.db"

    repo1 = MemoryRepository(db_file)
    item = repo1.create_memory("project", "IPL Auction", "Keep builds local-first on RTX 3050.")
    repo1.close()

    # Re-open fresh connection -> data must persist
    repo2 = MemoryRepository(db_file)
    found = repo2.list_memories(query="IPL")
    assert len(found) == 1
    assert found[0]["title"] == "IPL Auction"

    assert repo2.delete_memory(item["id"]) is True
    assert repo2.list_memories() == []
    repo2.close()


def test_memory_blocks_secrets(tmp_path: Path):
    repo = MemoryRepository(tmp_path / "secrets_test.db")
    with pytest.raises(ValueError, match="secret"):
        repo.create_memory("fact", "Key", "api_key=sk-1234567890abcdef")
    repo.close()


def test_memory_api_crud(tmp_path: Path, monkeypatch):
    repo = MemoryRepository(tmp_path / "api_mem.db")
    monkeypatch.setattr(routes_mod, "get_memory_repository", lambda: repo)

    with TestClient(app) as client:
        create = client.post(
            "/api/v1/memory",
            json={
                "category": "preference",
                "title": "Editor",
                "content": "Use VS Code for Python projects.",
            },
        )
        assert create.status_code == 201
        mem_id = create.json()["id"]

        listed = client.get("/api/v1/memory?q=VS+Code")
        assert listed.status_code == 200
        assert len(listed.json()["memories"]) == 1

        bad = client.post(
            "/api/v1/memory",
            json={"category": "fact", "title": "Pass", "content": "password=mySecretPassword"},
        )
        assert bad.status_code == 400

        deleted = client.delete(f"/api/v1/memory/{mem_id}")
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True

    repo.close()
