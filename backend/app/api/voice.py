"""Voice engine routes (capabilities + Whisper/Piper integration hooks)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from app.api.schemas import VoiceSpeakRequest
from app.auth.dependencies import get_current_user
from app.database.models import User
from app.voice import voice_capabilities

router = APIRouter(prefix="/voice", tags=["voice"])


@router.get("/capabilities")
def get_capabilities() -> dict:
    return voice_capabilities()


@router.post("/transcribe")
async def transcribe_audio(
    audio: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> dict:
    _ = current_user
    caps = voice_capabilities()
    if not caps["stt"]["faster_whisper_installed"]:
        return {
            "status": "browser_fallback",
            "message": (
                "Server-side faster-whisper is not installed. The desktop client uses browser "
                "Web Speech API for live microphone transcription."
            ),
            "filename": audio.filename,
        }
    return {
        "status": "not_yet_wired",
        "message": "faster-whisper detected; local audio pipeline will be enabled in Phase 5.",
        "filename": audio.filename,
    }


@router.post("/speak")
async def speak_text(
    payload: VoiceSpeakRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    _ = current_user
    caps = voice_capabilities()
    return {
        "status": "browser_fallback" if not caps["tts"]["piper_configured"] else "ready",
        "message": (
            "Client should render speech using Web Speech Synthesis. Configure PIPER_VOICE_PATH "
            "for local neural Piper TTS."
        ),
        "characters": len(payload.text),
        "voice": payload.voice,
    }
