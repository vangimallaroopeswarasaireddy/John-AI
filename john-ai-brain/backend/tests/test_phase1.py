"""Phase 1 tests for john AI Brain backend foundation."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_settings  # noqa: E402
from app.database.sqlite import REQUIRED_TABLES, connect_db, init_schema, list_tables  # noqa: E402
from app.main import app  # noqa: E402


def test_defaults_are_local_and_read_only():
    settings = get_settings()
    assert settings.api_host == "127.0.0.1"
    assert settings.read_only_mode is True
    assert settings.cloud_enabled is False
    assert settings.reasoning_model == "qwen3.5:4b"
    assert settings.vision_model == "gemma3:4b"
    assert settings.embed_model == "nomic-embed-text"


def test_sqlite_initializes_all_17_tables(tmp_path: Path):
    conn = connect_db(tmp_path / "brain_test.db")
    init_schema(conn)
    tables = set(list_tables(conn))
    conn.close()
    assert set(REQUIRED_TABLES).issubset(tables)
    assert len(REQUIRED_TABLES) == 17


def test_health_and_database_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "api_brain.db"))
    get_settings.cache_clear()
    with TestClient(app) as client:
        h = client.get("/api/v1/health")
        assert h.status_code == 200
        assert h.json()["cloud_enabled"] is False
        assert h.json()["read_only_mode"] is True

        db = client.get("/api/v1/database/tables")
        assert db.status_code == 200
        assert db.json()["schema_version"] == 2
        assert db.json()["actual_count"] >= 17
        assert set(REQUIRED_TABLES).issubset(set(db.json()["tables"]))
    get_settings.cache_clear()


def test_local_session_token_enforced_when_configured(monkeypatch):
    monkeypatch.setenv("BRAIN_API_TOKEN", "local-test-session-token-123")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/system").status_code == 401
            ok = client.get(
                "/api/v1/system",
                headers={"X-Brain-Token": "local-test-session-token-123"},
            )
            assert ok.status_code == 200
    finally:
        os.environ.pop("BRAIN_API_TOKEN", None)
        get_settings.cache_clear()
