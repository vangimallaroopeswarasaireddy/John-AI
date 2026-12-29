"""Local Text-to-Speech service (Piper TTS detection + interrupt/stop control)."""

from __future__ import annotations

import shutil
import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class TTSStatus:
    piper_installed: bool
    pyttsx3_installed: bool
    speaking: bool


class TTSService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._speaking: bool = False

    def status(self) -> TTSStatus:
        pyttsx3_ok = False
        try:
            __import__("pyttsx3")
            pyttsx3_ok = True
        except ImportError:
            pyttsx3_ok = False
        with self._lock:
            speaking = self._speaking
        return TTSStatus(
            piper_installed=shutil.which("piper") is not None,
            pyttsx3_installed=pyttsx3_ok,
            speaking=speaking,
        )

    def interrupt(self) -> dict[str, bool]:
        with self._lock:
            was_speaking = self._speaking
            self._speaking = False
        return {"interrupted": was_speaking, "speaking": False}


tts_service = TTSService()
