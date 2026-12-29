"""Consent-safe local Voice Engine (faster-whisper STT, Piper TTS, wake-word checks)."""

from __future__ import annotations

import shutil
from typing import Any


def _has_module(name: str) -> bool:
    try:
        __import__(name)
        return True
    except ImportError:
        return False


class VoiceEngine:
    def __init__(self) -> None:
        self.listening_enabled: bool = False
        self.muted: bool = False
        self.speaking: bool = False

    def status(self) -> dict[str, Any]:
        return {
            "stt": {
                "faster_whisper_installed": _has_module("faster_whisper"),
                "silero_vad_installed": _has_module("silero_vad"),
                "openwakeword_installed": _has_module("openwakeword"),
                "listening_enabled": self.listening_enabled,
                "muted": self.muted,
            },
            "tts": {
                "piper_installed": shutil.which("piper") is not None,
                "speaking": self.speaking,
            },
        }

    def set_mute(self, muted: bool) -> dict[str, bool]:
        self.muted = bool(muted)
        if self.muted:
            self.listening_enabled = False
        return {"muted": self.muted, "listening_enabled": self.listening_enabled}

    def set_listening(self, enabled: bool) -> dict[str, Any]:
        if enabled and self.muted:
            return {"listening_enabled": False, "muted": True, "note": "Unmute microphone first."}
        self.listening_enabled = bool(enabled)
        return {"listening_enabled": self.listening_enabled, "muted": self.muted}

    def interrupt(self) -> dict[str, bool]:
        was = self.speaking
        self.speaking = False
        return {"interrupted": was, "speaking": False}


voice_engine = VoiceEngine()
