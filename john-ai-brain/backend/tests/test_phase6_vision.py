"""Phase 6 tests for john AI Brain vision analysis and OCR."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app  # noqa: E402
from app.models.base import ModelResponse  # noqa: E402
from app.models.manager import model_manager  # noqa: E402


def test_vision_status_and_ocr_invalid_base64():
    with TestClient(app) as client:
        st = client.get("/api/v1/vision/status")
        assert st.status_code == 200
        assert "pytesseract_installed" in st.json()["capabilities"]

        bad = client.post("/api/v1/vision/ocr", json={"image_base64": "!!!not-base64!!!"})
        assert bad.status_code == 200
        assert bad.json()["ok"] is False


def test_vision_analyze_routes_to_gemma(monkeypatch):
    captured = {}

    async def _fake_chat(model: str, messages: list[dict]):
        captured["model"] = model
        captured["images"] = messages[0]["images"]
        return ModelResponse(model=model, provider="ollama", content="Notepad is open.", latency_ms=55)

    monkeypatch.setattr(model_manager, "chat", _fake_chat)
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/vision/analyze",
            json={"image_base64": "data:image/png;base64,ZmFrZQ==", "prompt": "What is open?"},
        )
    assert res.status_code == 200
    assert captured["model"] == "gemma3:4b"
    assert captured["images"] == ["ZmFrZQ=="]
    assert "Notepad" in res.json()["description"]
