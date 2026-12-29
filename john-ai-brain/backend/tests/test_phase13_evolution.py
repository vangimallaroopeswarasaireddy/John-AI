"""Tests for Telugu/English bilingual engine, honest self-evaluation, and opt-in agent network."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402


def test_telugu_english_detection_and_glossary(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "lang_test.db"))
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            te = client.post("/api/v1/language/detect", json={"text": "నమస్కారం, ఎలా ఉన్నారు?"})
            assert te.status_code == 200
            assert te.json()["language"] == "te"

            mixed = client.post("/api/v1/language/detect", json={"text": "నమస్కారం john, open Notepad"})
            assert mixed.json()["language"] == "te-en"

            en = client.post("/api/v1/language/detect", json={"text": "Hello john"})
            assert en.json()["language"] == "en"

            learned = client.post(
                "/api/v1/language/learn",
                json={
                    "term": "assistant",
                    "translation": "సహాయకుడు",
                    "source_lang": "en",
                    "target_lang": "te",
                    "notes": "Common Telugu translation",
                },
            )
            assert learned.status_code == 201

            terms = client.get("/api/v1/language/terms?q=assistant")
            assert terms.status_code == 200
            assert terms.json()["terms"][0]["translation"] == "సహాయకుడు"
    finally:
        get_settings.cache_clear()


def test_learning_feedback_metrics_and_dataset_export(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "learn_test.db"))
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            fb1 = client.post(
                "/api/v1/learning/feedback",
                json={"target_type": "chat", "target_id": "msg1", "rating": 5, "comment": "Great Telugu reply"},
            )
            assert fb1.status_code == 201
            client.post(
                "/api/v1/learning/feedback",
                json={"target_type": "chat", "target_id": "msg2", "rating": 3, "comment": "Could be shorter"},
            )

            m = client.get("/api/v1/learning/metrics")
            assert m.status_code == 200
            body = m.json()
            assert body["total_feedback"] == 2
            assert body["average_rating"] == 4.0
            assert body["weight_training_active"] is False

            exp = client.get("/api/v1/learning/export-dataset")
            assert exp.status_code == 200
            assert exp.json()["format"] == "jsonl"
    finally:
        get_settings.cache_clear()


def test_network_updates_blocked_by_default_and_agents_require_https(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "net_test.db"))
    monkeypatch.setenv("INTERNET_UPDATES_ENABLED", "false")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            upd = client.post("/api/v1/network/update", json={"url": "https://docs.python.org/3/"})
            assert upd.status_code == 403
            assert "disabled" in upd.json()["detail"].lower()

            bad_agent = client.post(
                "/api/v1/network/agents/register",
                json={"name": "Insecure", "endpoint_url": "http://example.com/agent"},
            )
            assert bad_agent.status_code == 403

            good_agent = client.post(
                "/api/v1/network/agents/register",
                json={"name": "Docs Agent", "endpoint_url": "https://example.com/agent"},
            )
            assert good_agent.status_code == 201
            assert good_agent.json()["enabled"] is False
            assert good_agent.json()["local_tool_access"] is False
    finally:
        get_settings.cache_clear()
