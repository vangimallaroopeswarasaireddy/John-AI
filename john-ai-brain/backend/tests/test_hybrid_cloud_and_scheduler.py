"""Tests for Hybrid Cloud Adapters (Gemini/OpenAI/OpenRouter) and Background Update Scheduler."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.models.base import ModelResponse  # noqa: E402
from app.models.cloud_adapters import get_cloud_adapter  # noqa: E402
from app.models.router import ModelRouter  # noqa: E402
from app.network.scheduler import UpdateScheduler  # noqa: E402


def test_cloud_router_selects_configured_provider_only_when_opted_in(monkeypatch):
    router = ModelRouter()
    monkeypatch.setenv("CLOUD_ENABLED", "false")
    get_settings.cache_clear()
    try:
        d_off = router.route("reasoning", "cloud_allowed", prefer_cloud=True)
        assert d_off.provider == "ollama"

        monkeypatch.setenv("CLOUD_ENABLED", "true")
        monkeypatch.setenv("CLOUD_PROVIDER", "gemini")
        get_settings.cache_clear()
        d_priv = router.route("reasoning", "local_only", prefer_cloud=True)
        assert d_priv.provider == "ollama"

        d_on = router.route("reasoning", "cloud_allowed", prefer_cloud=True)
        assert d_on.provider == "gemini"
        assert d_on.model == "gemini-2.5-flash"
    finally:
        get_settings.cache_clear()


def test_cloud_status_endpoint_never_leaks_keys():
    with TestClient(app) as client:
        res = client.get("/api/v1/models/cloud")
    assert res.status_code == 200
    body = res.json()
    ids = {p["id"] for p in body["providers"]}
    assert ids == {"gemini", "openai", "openrouter"}
    for p in body["providers"]:
        assert "api_key" not in p
        assert "key" not in p


def test_master_brain_uses_cloud_when_enabled(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "cloud_brain.db"))
    monkeypatch.setenv("CLOUD_ENABLED", "true")
    monkeypatch.setenv("CLOUD_PROVIDER", "gemini")
    get_settings.cache_clear()

    gem = get_cloud_adapter("gemini")
    assert gem is not None

    async def _fake_chat(model: str, _messages: list[dict], *, num_ctx: int = 4096):
        _ = num_ctx
        return ModelResponse(model=model, provider="gemini", content="నమస్కారం! ఎలా సహాయం చేయగలను?", latency_ms=120)

    monkeypatch.setattr(gem, "chat", _fake_chat)
    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/v1/brain/orchestrate",
                json={"message": "namaskaram ela unnaru", "privacy_level": "cloud_allowed", "invoke_model": True},
            )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["model_used"] == "gemini:gemini-2.5-flash"
        assert "నమస్కారం" in body["response"]
    finally:
        get_settings.cache_clear()


def test_update_scheduler_respects_disabled_flag(monkeypatch):
    monkeypatch.setenv("INTERNET_UPDATES_ENABLED", "false")
    get_settings.cache_clear()
    try:
        sched = UpdateScheduler(interval_seconds=600)
        sched.configure_sources(["https://docs.python.org/3/"])
        assert asyncio.run(sched.run_once()) == []
    finally:
        get_settings.cache_clear()


def test_scheduler_sources_endpoint_enforces_allowlist():
    with TestClient(app) as client:
        bad = client.put("/api/v1/updates/sources", json={"urls": ["https://evil.example/data"]})
        assert bad.status_code == 403

        ok = client.put("/api/v1/updates/sources", json={"urls": ["https://docs.python.org/3/"]})
        assert ok.status_code == 200
        assert ok.json()["scheduled_sources"] == ["https://docs.python.org/3/"]

        st = client.get("/api/v1/updates/status")
        assert st.status_code == 200
        assert st.json()["scheduled_sources"] == ["https://docs.python.org/3/"]


def test_qlora_script_dry_run_validation(tmp_path: Path):
    import json
    import subprocess

    ds_file = tmp_path / "te_en.jsonl"
    ds_file.write_text(
        json.dumps(
            {
                "language": "te-en",
                "messages": [
                    {"role": "user", "content": "namaskaram"},
                    {"role": "assistant", "content": "నమస్కారం! ఎలా సహాయం చేయగలను?"},
                ],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    script = BACKEND_ROOT.parent / "scripts" / "train_qlora.py"
    proc = subprocess.run(
        [sys.executable, str(script), "--dataset", str(ds_file), "--dry-run"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "Dry-run validation succeeded" in proc.stdout


def test_embedder_offline_fallback(monkeypatch):
    import httpx
    from app.knowledge.embedder import auto_embed_chunk, generate_ollama_embedding

    async def _fail_post(self, *_args, **_kwargs):
        raise httpx.RequestError("Ollama offline")

    monkeypatch.setattr(httpx.AsyncClient, "post", _fail_post)
    assert asyncio.run(generate_ollama_embedding("test text")) is None
    assert asyncio.run(auto_embed_chunk("chunk-1", "test text")) is False
