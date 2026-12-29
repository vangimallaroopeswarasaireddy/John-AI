"""Local Speech-to-Text service (faster-whisper + explicit consent/mute state)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class VoiceCapabilities:
    faster_whisper_installed: bool
    openwakeword_installed: bool
    silero_vad_installed: bool
    listening_enabled: bool
    muted: bool


class SpeechService:
    def __init__(self) -> None:
        self.listening_enabled: bool = False  # Never record continuously without consent
        self.muted: bool = False

    def _has_module(self, name: str) -> bool:
        try:
            __import__(name)
            return True
        except ImportError:
            return False

    def capabilities(self) -> VoiceCapabilities:
        return VoiceCapabilities(
            faster_whisper_installed=self._has_module("faster_whisper"),
            openwakeword_installed=self._has_module("openwakeword"),
            silero_vad_installed=self._has_module("silero_vad"),
            listening_enabled=self.listening_enabled,
            muted=self.muted,
        )

    def set_mute(self, muted: bool) -> dict[str, bool]:
        self.muted = bool(muted)
        if self.muted:
            self.listening_enabled = False
        return {"muted": self.muted, "listening_enabled": self.listening_enabled}

    def set_listening(self, enabled: bool) -> dict[str, Any]:
        if enabled and self.muted:
            return {
                "listening_enabled": False,
                "muted": True,
                "note": "Unmute microphone before enabling listening.",
            }
        self.listening_enabled = bool(enabled)
        return {"listening_enabled": self.listening_enabled, "muted": self.muted}


speech_service = SpeechService()
