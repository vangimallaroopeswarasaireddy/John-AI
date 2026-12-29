"""Phase 2 unit tests: ModelManager sequential VRAM switching, Planner, and Vision."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.model_manager import ModelManager, model_manager  # noqa: E402
from app.core.ollama_client import OllamaError  # noqa: E402
from app.core.planner import compute_plan_hash, generate_task_plan  # noqa: E402
from app.main import app  # noqa: E402
from app.vision.perception import analyze_image_base64  # noqa: E402


class FakeOllamaClient:
    def __init__(self, reply_text: str = "OK") -> None:
        self.base_url = "http://127.0.0.1:11434"
        self.reply_text = reply_text
        self.unloaded: list[str] = []
        self.calls: list[tuple[str, list[dict]]] = []

    async def unload_model(self, model_name: str) -> bool:
        self.unloaded.append(model_name)
        return True

    async def chat(self, model: str, messages: list[dict], *, num_ctx=None) -> str:
        self.calls.append((model, messages))
        return self.reply_text


def test_sequential_model_unloading():
    fake = FakeOllamaClient(reply_text="ready")
    mgr = ModelManager(client=fake)  # type: ignore[arg-type]

    # First load reasoning model -> nothing unloaded yet
    asyncio.run(mgr.chat_with_role("reasoning", [{"role": "user", "content": "hi"}]))
    assert mgr.active_loaded_model == "qwen3:4b"
    assert fake.unloaded == []

    # Switching to vision model MUST unload qwen3:4b first
    asyncio.run(mgr.chat_with_role("vision", [{"role": "user", "content": "look"}]))
    assert fake.unloaded == ["qwen3:4b"]
    assert mgr.active_loaded_model == "gemma3:4b"

    # Manual unload clears active model
    res = asyncio.run(mgr.unload_active())
    assert res["unloaded"] is True
    assert res["model"] == "gemma3:4b"
    assert mgr.active_loaded_model is None


def test_planner_returns_validated_plan_and_hash():
    plan_payload = {
        "objective": "Open Notepad and type Hello john",
        "summary": "Launch Notepad, enter greeting, and verify text.",
        "actions": [
            {
                "step": 1,
                "action_type": "open_app",
                "description": "Launch Notepad",
                "params": {"app": "notepad"},
                "risk_level": "low",
                "requires_approval": True,
            },
            {
                "step": 2,
                "action_type": "type_text",
                "description": "Type Hello john",
                "params": {"text": "Hello john"},
                "risk_level": "medium",
                "requires_approval": True,
            },
        ],
        "verification": "Capture screenshot and verify Hello john is visible.",
    }
    fake = FakeOllamaClient(reply_text=f"```json\n{json.dumps(plan_payload)}\n```")
    mgr = ModelManager(client=fake)  # type: ignore[arg-type]

    plan = asyncio.run(
        generate_task_plan("Open Notepad, type Hello john and verify the text.", manager=mgr)
    )
    assert plan.model_used == "qwen3:4b"
    assert len(plan.actions) == 2
    assert len(plan.plan_hash) == 64
    assert plan.plan_hash == compute_plan_hash(plan)


def test_planner_rejects_malformed_json():
    fake = FakeOllamaClient(reply_text="Sure! Just run rm -rf / on your PC.")
    mgr = ModelManager(client=fake)  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="invalid TaskPlan"):
        asyncio.run(generate_task_plan("Do something", manager=mgr))


def test_vision_strips_data_url_prefix():
    fake = FakeOllamaClient(reply_text="Desktop shows Notepad window.")
    mgr = ModelManager(client=fake)  # type: ignore[arg-type]

    res = asyncio.run(
        analyze_image_base64("data:image/png;base64,iVBORw0KGgo=", "What is open?", manager=mgr)
    )
    assert res["model"] == "gemma3:4b"
    assert "Notepad" in res["description"]
    sent_images = fake.calls[0][1][0]["images"]
    assert sent_images == ["iVBORw0KGgo="]


def test_api_returns_503_when_ollama_unreachable(monkeypatch):
    async def _fail(*_args, **_kwargs):
        raise OllamaError("Ollama is offline")

    monkeypatch.setattr(model_manager, "chat_with_role", _fail)
    with TestClient(app) as client:
        chat_res = client.post("/api/v1/chat", json={"message": "hello"})
        assert chat_res.status_code == 503

        plan_res = client.post("/api/v1/plan", json={"instruction": "Open Notepad"})
        assert plan_res.status_code == 503

        vis_res = client.post(
            "/api/v1/vision/analyze",
            json={"image_base64": "iVBORw0KGgo="},
        )
        assert vis_res.status_code == 503
