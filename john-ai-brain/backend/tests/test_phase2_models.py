"""Phase 2 tests for john AI Brain: adapter, sequential VRAM manager, router, and Hello john acceptance."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_settings  # noqa: E402
from app.database.sqlite import connect_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.base import AdapterHealth, BaseModelAdapter, ModelResponse  # noqa: E402
from app.models.manager import ModelManager, model_manager  # noqa: E402
from app.models.router import ModelRouter  # noqa: E402


class FakeAdapter(BaseModelAdapter):
    provider_id = "ollama"

    def __init__(self, reply: str = "Hello! How can I help?") -> None:
        self.reply = reply
        self.unloaded: list[str] = []

    async def health(self) -> AdapterHealth:
        return AdapterHealth(
            reachable=True,
            provider="ollama",
            url="http://127.0.0.1:11434",
            version="0.6.0",
            installed_models=["qwen3.5:4b", "gemma3:4b"],
        )

    async def unload(self, model_name: str) -> bool:
        self.unloaded.append(model_name)
        return True

    async def chat(self, model: str, messages: list[dict], *, num_ctx: int = 4096) -> ModelResponse:
        return ModelResponse(model=model, provider="ollama", content=self.reply, latency_ms=42)


def test_sequential_vram_unloading():
    fake = FakeAdapter()
    mgr = ModelManager(adapter=fake)
    asyncio.run(mgr.chat("qwen3.5:4b", [{"role": "user", "content": "hi"}]))
    assert mgr.active_loaded_model == "qwen3.5:4b"
    assert fake.unloaded == []

    asyncio.run(mgr.chat("gemma3:4b", [{"role": "user", "content": "see"}]))
    assert fake.unloaded == ["qwen3.5:4b"]
    assert mgr.active_loaded_model == "gemma3:4b"


def test_router_respects_cloud_enabled_and_privacy(monkeypatch):
    router = ModelRouter()
    monkeypatch.setenv("CLOUD_ENABLED", "false")
    get_settings.cache_clear()
    try:
        dec = router.route(task_type="reasoning", privacy_level="cloud_allowed", prefer_cloud=True)
        assert dec.provider == "ollama"
        assert "cloud_enabled=false" in dec.reason

        monkeypatch.setenv("CLOUD_ENABLED", "true")
        get_settings.cache_clear()
        priv = router.route(task_type="reasoning", privacy_level="local_only", prefer_cloud=True)
        assert priv.provider == "ollama"
        assert "local_only" in priv.reason
    finally:
        get_settings.cache_clear()


def test_first_acceptance_hello_john_saves_to_sqlite(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "hello_john.db"
    monkeypatch.setenv("SQLITE_PATH", str(db_file))
    get_settings.cache_clear()

    async def _fake_chat(model: str, _messages: list[dict]):
        return ModelResponse(model=model, provider="ollama", content="Hello! Ready to assist.", latency_ms=15)

    monkeypatch.setattr(model_manager, "chat", _fake_chat)
    try:
        with TestClient(app) as client:
            res = client.post("/api/v1/chat", json={"message": "Hello john."})
        assert res.status_code == 200
        body = res.json()
        assert body["provider"] == "ollama"
        assert body["model"] == "qwen3.5:4b"
        assert "Ready to assist" in body["response"]

        conn = connect_db(db_file)
        msg_count = conn.execute("SELECT COUNT(*) FROM messages WHERE conversation_id = ?", (body["conversation_id"],)).fetchone()[0]
        conn.close()
        assert msg_count == 2
    finally:
        get_settings.cache_clear()
