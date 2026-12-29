"""Voice engine interfaces (Whisper/faster-whisper STT and Piper TTS hooks)."""

from __future__ import annotations

from app.config import get_settings


def voice_capabilities() -> dict:
    settings = get_settings()
    whisper_available = False
    piper_available = bool(settings.piper_voice_path)
    try:
        import faster_whisper  # type: ignore[import-not-found]  # noqa: F401

        whisper_available = True
    except ImportError:
        whisper_available = False

    return {
        "stt": {
            "browser_web_speech": True,
            "faster_whisper_installed": whisper_available,
            "configured_model": settings.whisper_model,
        },
        "tts": {
            "browser_speech_synthesis": True,
            "piper_configured": piper_available,
        },
    }
