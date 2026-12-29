"""Phase 1 unit tests for john Desktop AI."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.core.ollama_client import OllamaClient, OllamaStatus  # noqa: E402
from app.main import app  # noqa: E402


def test_default_settings_are_safe_and_local():
    settings = get_settings()
    assert settings.api_host == "127.0.0.1"
    assert settings.read_only_mode is True
    assert settings.ollama_context_length == 4096
    assert settings.vision_model == "gemma3:4b"
    assert settings.reasoning_model == "qwen3:4b"


def test_health_reports_honest_ollama_status(monkeypatch):
    async def _fake_unreachable(self):
        return OllamaStatus(
            reachable=False,
            url="http://127.0.0.1:11434",
            version=None,
            installed_models=[],
            error="Connection refused",
        )

    monkeypatch.setattr(OllamaClient, "get_status", _fake_unreachable)
    with TestClient(app) as client:
        res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "online"
    assert body["read_only_mode"] is True
    assert body["ollama_reachable"] is False
    assert body["context_length"] == 4096


def test_system_endpoint_returns_real_snapshot():
    with TestClient(app) as client:
        res = client.get("/api/v1/system")
    assert res.status_code == 200
    body = res.json()
    assert body["read_only_mode"] is True
    assert body["system"]["cpu_count"] >= 1
    assert "gpu" in body["system"]


def test_models_list_and_select(monkeypatch):
    async def _fake_online(self):
        return OllamaStatus(
            reachable=True,
            url="http://127.0.0.1:11434",
            version="0.6.0",
            installed_models=["gemma3:4b", "qwen3:4b"],
        )

    monkeypatch.setattr(OllamaClient, "get_status", _fake_online)
    with TestClient(app) as client:
        list_res = client.get("/api/v1/models")
        assert list_res.status_code == 200
        assert list_res.json()["installed_models"] == ["gemma3:4b", "qwen3:4b"]

        sel_res = client.post(
            "/api/v1/models/select",
            json={"role": "reasoning", "model": "qwen3:4b"},
        )
        assert sel_res.status_code == 200
        assert sel_res.json()["selected_model"] == "qwen3:4b"
        assert sel_res.json()["sequential_loading_only"] is True
