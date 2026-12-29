"""Phase 7 unit tests: voice capabilities, mute/consent safety, and TTS interrupt."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402
from app.services.speech import SpeechService  # noqa: E402
from app.services.tts import TTSService  # noqa: E402


def test_speech_defaults_off_and_mute_stops_listening():
    svc = SpeechService()
    caps = svc.capabilities()
    assert caps.listening_enabled is False
    assert caps.muted is False

    assert svc.set_listening(True)["listening_enabled"] is True
    assert svc.set_mute(True) == {"muted": True, "listening_enabled": False}
    assert svc.set_listening(True)["listening_enabled"] is False


def test_tts_interrupt_resets_speaking():
    svc = TTSService()
    svc._speaking = True
    assert svc.interrupt() == {"interrupted": True, "speaking": False}
    assert svc.status().speaking is False


def test_voice_api_endpoints():
    with TestClient(app) as client:
        st = client.get("/api/v1/voice/status")
        assert st.status_code == 200
        assert "stt" in st.json() and "tts" in st.json()

        mute = client.post("/api/v1/voice/mute?muted=true")
        assert mute.status_code == 200
        assert mute.json()["muted"] is True

        intr = client.post("/api/v1/voice/interrupt")
        assert intr.status_code == 200
        assert intr.json()["speaking"] is False
