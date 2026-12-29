"""Phase 3 unit tests: monitors, capture preprocessing, OCR, and vision routes."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402
from app.vision.capture import CaptureError, CaptureResult  # noqa: E402
from app.vision.monitor import validate_coordinates  # noqa: E402


def test_coordinate_boundary_validation():
    assert validate_coordinates(0, 0, 1920, 1080) is True
    assert validate_coordinates(1919, 1079, 1920, 1080) is True
    assert validate_coordinates(-1, 10, 1920, 1080) is False
    assert validate_coordinates(1920, 1080, 1920, 1080) is False


def test_vision_monitors_endpoint_reports_honest_capabilities():
    with TestClient(app) as client:
        res = client.get("/api/v1/vision/monitors")
    assert res.status_code == 200
    body = res.json()
    assert "capabilities" in body
    assert "mss_installed" in body["capabilities"]
    assert isinstance(body["monitors"], list)


def test_screen_endpoint_handles_capture_result_and_error(monkeypatch):
    import app.api.routes as routes_mod

    def _fake_shot(**_kwargs):
        return CaptureResult(
            monitor_index=1,
            width=1280,
            height=720,
            format="jpeg",
            size_bytes=1234,
            image_base64="ZmFrZQ==",
            captured_at="2026-12-25T04:30:00+00:00",
        )

    monkeypatch.setattr(routes_mod, "capture_screenshot", _fake_shot)
    with TestClient(app) as client:
        ok = client.get("/api/v1/screen?monitor=1&max_width=1280")
    assert ok.status_code == 200
    assert ok.json()["width"] == 1280
    assert ok.json()["format"] == "jpeg"

    def _fail_shot(**_kwargs):
        raise CaptureError("mss missing")

    monkeypatch.setattr(routes_mod, "capture_screenshot", _fail_shot)
    with TestClient(app) as client:
        err = client.get("/api/v1/screen")
    assert err.status_code == 503


def test_ocr_endpoint_handles_missing_engine_or_bad_base64():
    with TestClient(app) as client:
        bad = client.post("/api/v1/vision/ocr", json={"image_base64": "not-valid-base64!!!"})
        assert bad.status_code == 200
        assert bad.json()["ok"] is False
