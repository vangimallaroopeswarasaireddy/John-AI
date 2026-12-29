"""Phase 7 tests for john AI Brain voice engine."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app  # noqa: E402
from app.voice.engine import VoiceEngine  # noqa: E402


def test_voice_defaults_off_and_mute_blocks_listening():
    ve = VoiceEngine()
    assert ve.status()["stt"]["listening_enabled"] is False
    assert ve.set_listening(True)["listening_enabled"] is True
    assert ve.set_mute(True)["listening_enabled"] is False
    assert ve.set_listening(True)["listening_enabled"] is False


def test_voice_endpoints():
    with TestClient(app) as client:
        st = client.get("/api/v1/voice/status")
        assert st.status_code == 200
        assert "stt" in st.json() and "tts" in st.json()
        assert client.post("/api/v1/voice/mute?muted=true").status_code == 200
        assert client.post("/api/v1/voice/interrupt").json()["speaking"] is False
