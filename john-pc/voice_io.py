"""Phase 6 offline local voice pipeline for JOHN PC Assistant (Dell G15 5530 Edition).

Default daily mode runs faster-whisper on the 6 CPU Performance cores (0 GB VRAM contention
with qwen3.5:4b on RTX 3050 6 GB) and kokoro-onnx TTS on CPU (no PyTorch required).
Never records continuously without explicit user consent or visible CLI status.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

# Pin OpenMP threads to the 6 Performance cores of the Intel Core i5-13450HX
os.environ.setdefault("OMP_NUM_THREADS", "6")

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
KOKORO_MODEL_PATH = MODELS_DIR / "kokoro-v1.0.onnx"
KOKORO_VOICES_PATH = MODELS_DIR / "voices-v1.0.bin"

DEFAULT_WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small.en")
DEFAULT_TTS_VOICE = os.getenv("KOKORO_VOICE", "bm_george")
DEFAULT_TTS_LANG = os.getenv("KOKORO_LANG", "en-gb")
DEFAULT_WAKE_GREETING = os.getenv("JOHN_WAKE_GREETING", "Hi Roopeswara, listening.")
SAMPLE_RATE = 16000


_whisper_cache: dict[tuple[Any, ...], Any] = {}
_kokoro_cache: Any = None


def build_whisper_config(
    *,
    use_gpu: bool = False,
    model_name: str | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    """Return hardware-tuned faster-whisper initialization kwargs.

    Automatically upgrades from English-only ``small.en`` to multilingual ``small``
    when a non-English language (e.g. ``te`` for Telugu) or ``auto`` is requested.
    """
    resolved_model = model_name or DEFAULT_WHISPER_MODEL
    if model_name is None and language and language.lower() not in {"en", "english"}:
        if resolved_model.endswith(".en"):
            resolved_model = resolved_model[:-3] or "small"
    if use_gpu:
        return {
            "model_size_or_path": model_name or "turbo",
            "device": "cuda",
            "compute_type": "int8_float16",
        }
    return {
        "model_size_or_path": resolved_model,
        "device": "cpu",
        "compute_type": "int8",
        "cpu_threads": 6,
        "num_workers": 1,
    }


def list_microphones() -> list[dict[str, Any]]:
    """List available audio input devices via sounddevice==0.5.3."""
    import sounddevice as sd  # type: ignore[import-not-found]

    devices = sd.query_devices()
    inputs: list[dict[str, Any]] = []
    for idx, dev in enumerate(devices):
        if int(dev.get("max_input_channels", 0)) > 0:
            inputs.append(
                {
                    "index": idx,
                    "name": str(dev.get("name", f"Device {idx}")),
                    "channels": int(dev["max_input_channels"]),
                    "default_samplerate": float(dev.get("default_samplerate", SAMPLE_RATE)),
                }
            )
    return inputs


def record_audio_seconds(seconds: float = 5.0, *, sample_rate: int = SAMPLE_RATE, device: int | None = None):
    """Record mono float32 audio for a fixed duration with visible listening status."""
    import numpy as np  # type: ignore[import-not-found]
    import sounddevice as sd  # type: ignore[import-not-found]

    frames = int(max(0.5, seconds) * sample_rate)
    print(f"[MIC LIVE] Recording {seconds:.1f}s... speak now.")
    audio = sd.rec(frames, samplerate=sample_rate, channels=1, dtype="float32", device=device)
    sd.wait()
    print("[MIC STOP] Recording complete.")
    return np.squeeze(audio)


def transcribe_audio(
    audio_array: Any,
    *,
    use_gpu: bool = False,
    model_name: str | None = None,
    language: str | None = None,
) -> str:
    """Transcribe mono float32 16 kHz audio via faster-whisper with Silero VAD filtering."""
    from faster_whisper import WhisperModel  # type: ignore[import-not-found]

    whisper_lang = None if not language or language.lower() == "auto" else language.lower()
    cfg = build_whisper_config(use_gpu=use_gpu, model_name=model_name, language=language)
    cache_key = tuple(sorted(cfg.items()))
    whisper = _whisper_cache.get(cache_key)
    if whisper is None:
        if use_gpu:
            print(
                "[WARNING] CUDA Whisper uses ~1.1 GB VRAM. Use only in online mode or when Ollama is unloaded."
            )
        whisper = WhisperModel(**cfg)
        _whisper_cache[cache_key] = whisper
    segments, _info = whisper.transcribe(
        audio_array,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        language=whisper_lang,
    )
    return " ".join(seg.text.strip() for seg in segments).strip()


def speak_text(
    text: str,
    *,
    voice: str = DEFAULT_TTS_VOICE,
    lang: str = DEFAULT_TTS_LANG,
    speed: float = 1.0,
) -> bool:
    """Synthesize and play speech offline via kokoro-onnx (CPU, no PyTorch)."""
    if not text.strip():
        return False
    if not KOKORO_MODEL_PATH.exists() or not KOKORO_VOICES_PATH.exists():
        print(
            "[TTS MISSING WEIGHTS] Download kokoro-v1.0.onnx and voices-v1.0.bin from\n"
            "  https://github.com/thewh1teagle/kokoro-onnx/releases\n"
            f"and place them in: {MODELS_DIR}"
        )
        return False

    global _kokoro_cache
    import re
    import sounddevice as sd  # type: ignore[import-not-found]
    from kokoro_onnx import Kokoro  # type: ignore[import-not-found]

    # Strip simple markdown markers so TTS sounds natural and synthesizes faster
    clean_text = re.sub(r"[*_`#]+", "", text).strip()
    if not clean_text:
        return False

    try:
        if _kokoro_cache is None:
            _kokoro_cache = Kokoro(str(KOKORO_MODEL_PATH), str(KOKORO_VOICES_PATH))
        samples, sample_rate = _kokoro_cache.create(clean_text, voice=voice, speed=speed, lang=lang)
        sd.play(samples, sample_rate)
        sd.wait()
    except KeyboardInterrupt:
        try:
            sd.stop()
        except Exception:
            pass
        print("\n[TTS] Speech interrupted.")
    return True


_DEFAULT_HOTKEY = os.getenv("JOHN_HOTKEY", "<ctrl>+<shift>+<space>")

_APP_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("john ai", ("project john ai", "john ai project", "john ai")),
    ("task manager", ("task manager", "taskmanager")),
    ("antigravity", ("antigravity", "anti gravity", "gravity")),
    ("vscode", ("vs code", "vscode", "visual studio code")),
    ("firefox", ("firefox", "fire fox", "by fox", "mozilla firefox", "mozilla")),
    ("chrome", ("google chrome", "chrome")),
    ("edge", ("microsoft edge", "edge")),
    ("calculator", ("calculator", "calc")),
    ("notepad", ("notepad", "note pad")),
    ("explorer", ("file explorer", "windows explorer", "explorer", "files")),
    ("settings", ("windows settings", "settings")),
)

_OPEN_VERBS = (
    "open",
    "launch",
    "start",
    "run",
    "teruvu",
    "open cheyi",
    "open cheyyi",
    "open cheyandi",
    "తెరువు",
    "ఓపెన్",
)


def parse_fast_commands(transcript: str) -> list[dict[str, str]]:
    """Parse strict allow-listed, zero-LLM voice actions (single or chained).

    Returns an ordered list of steps like:
      [{"kind": "open_app", "target": "chrome"}, {"kind": "mic_on", "target": "listen"}]
    Returns [] if the utterance is conversational or contains unsafe/unknown actions.
    """
    import re

    raw = (transcript or "").strip().lower()
    if not raw:
        return []
    # Never fast-path destructive or shell-style utterances
    if re.search(r"\b(delete|remove|format|shutdown|restart|kill|powershell|cmd\.exe|rm\s+-rf|uninstall)\b", raw):
        return []

    clauses = re.split(r"(?:,|;|\band\s+then\b|\bafter\s+that\b|\bthen\b|\band\b|\btarvata\b|\bmariyu\b|తర్వాత)", raw)
    steps: list[dict[str, str]] = []
    for clause in clauses:
        part = clause.strip(" .!?")
        if not part:
            continue
        if re.search(r"\b(?:turn\s+(?:the\s+)?mic\s+on|mic\s+on|microphone\s+on|keep\s+listening|start\s+listening|on\s+the\s+mic)\b", part):
            steps.append({"kind": "mic_on", "target": "listen"})
            continue

        has_open_verb = any(v in part for v in _OPEN_VERBS)
        matched_app: str | None = None
        for canonical, aliases in _APP_ALIASES:
            if any(re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", part) for alias in aliases):
                matched_app = canonical
                break
        if matched_app and (has_open_verb or len(part.split()) <= 3):
            steps.append({"kind": "open_app", "target": matched_app})
    return steps


def execute_fast_commands(steps: list[dict[str, str]]) -> tuple[str, bool]:
    """Execute validated fast-path commands in order. Returns (spoken_summary, keep_listening)."""
    import john_core
    from audit_log import log_event

    notes: list[str] = []
    keep_listening = False
    for step in steps:
        kind = step["kind"]
        target = step["target"]
        if kind == "mic_on":
            keep_listening = True
            notes.append("Mic is staying on — ready for your next command.")
            log_event(
                tool_name="fast_voice_cmd",
                arguments={"kind": "mic_on"},
                outcome_status="ok",
                result_preview="keep_listening=True",
            )
        elif kind == "open_app":
            outcome, msg = john_core.open_app(target)
            log_event(
                tool_name="fast_voice_cmd",
                arguments={"kind": "open_app", "app": target},
                outcome_status=outcome if outcome in {"ok", "blocked", "cancelled", "error"} else "error",
                result_preview=msg,
            )
            if outcome == "ok":
                notes.append(f"Opened {target}.")
            else:
                notes.append(msg)
    return " ".join(notes), keep_listening


def _handle_voice_utterance(
    transcript: str,
    history: list[dict[str, Any]],
    *,
    language: str | None = None,
    tts_enabled: bool = True,
) -> bool:
    """Route utterance via instant fast-path first, falling back to john_hybrid.

    Returns True when the user asked to keep the mic on for a follow-up command.
    """
    fast_steps = parse_fast_commands(transcript)
    if fast_steps:
        summary, keep_listening = execute_fast_commands(fast_steps)
        print(f"JOHN [FAST]> {summary}")
        if tts_enabled and (not language or language.lower() != "te"):
            speak_text(summary)
        return keep_listening

    import john_hybrid

    reply, backend = john_hybrid.run_hybrid_agent(transcript, history)
    tag = "CLOUD" if backend == "cloud" else "LOCAL"
    print(f"JOHN [{tag}]> {reply}")
    if tts_enabled and (not language or language.lower() != "te"):
        speak_text(reply)
    return False


def _run_one_voice_turn(
    *,
    seconds: float,
    device: int | None,
    use_gpu_stt: bool,
    whisper_model: str | None,
    language: str | None,
    tts_enabled: bool,
    verify_speaker: bool,
    greeting: str,
    history: list[dict[str, Any]],
) -> None:
    import numpy as np  # type: ignore[import-not-found]

    if greeting:
        print(f"JOHN> {greeting}")
        if tts_enabled and (not language or language.lower() != "te"):
            speak_text(greeting)

    keep_listening = True
    while keep_listening:
        keep_listening = False
        audio = record_audio_seconds(seconds=seconds, device=device)
        rms = float(np.sqrt(np.mean(np.square(audio)))) if len(audio) else 0.0
        if rms < 0.003:
            print(f"[STT] Audio too quiet (RMS={rms:.5f}); returning to standby.")
            return
        if verify_speaker:
            import voice_profile

            check = voice_profile.verify_speaker_audio(audio, sample_rate=SAMPLE_RATE)
            print(
                f"[VOICEPRINT] match={check['matched']} "
                f"score={check['match_percent']}% "
                f"quality={check['quality']['quality_grade']}"
            )
            if check["enrolled"] and not check["matched"]:
                print("[VOICEPRINT] Ignored command: speaker did not match enrolled owner.")
                return
        transcript = transcribe_audio(
            audio,
            use_gpu=use_gpu_stt,
            model_name=whisper_model,
            language=language,
        )
        if not transcript:
            print("[STT] No speech detected.")
            return
        print(f"You (voice)> {transcript}")
        keep_listening = _handle_voice_utterance(
            transcript,
            history,
            language=language,
            tts_enabled=tts_enabled,
        )


def run_hotkey_listener(
    *,
    hotkey: str = _DEFAULT_HOTKEY,
    device: int | None = None,
    seconds: float = 5.0,
    language: str | None = "auto",
    use_gpu_stt: bool = False,
    whisper_model: str | None = None,
    greeting: str = DEFAULT_WAKE_GREETING,
    verify_speaker: bool = False,
    tts_enabled: bool = False,
) -> None:
    """Global Windows hotkey daemon (default: Ctrl+Shift+Space) powered by pynput.

    Defaults to silent fast-action mode (``tts_enabled=False``) and multilingual
    Telugu+English STT (``language="auto"``) so commands execute immediately.
    """
    import threading
    from pynput import keyboard  # type: ignore[import-not-found]

    busy = threading.Lock()
    history: list[dict[str, Any]] = []

    def _on_activate() -> None:
        if not busy.acquire(blocking=False):
            return
        try:
            _run_one_voice_turn(
                seconds=seconds,
                device=device,
                use_gpu_stt=use_gpu_stt,
                whisper_model=whisper_model,
                language=language,
                tts_enabled=tts_enabled,
                verify_speaker=verify_speaker,
                greeting=greeting if tts_enabled else "Listening...",
                history=history,
            )
        finally:
            busy.release()

    def _trigger() -> None:
        threading.Thread(target=_on_activate, daemon=True).start()

    mode = "spoken reply ON" if tts_enabled else "silent fast-command mode (no TTS delay)"
    print(
        f"[HOTKEY] Ready! Press {hotkey} anywhere in Windows ({mode}, lang={language or 'auto'}). "
        "Ctrl+C in terminal to stop."
    )
    with keyboard.GlobalHotKeys({hotkey: _trigger}) as listener:
        try:
            listener.join()
        except KeyboardInterrupt:
            print("\nStopped hotkey listener.")


def run_wake_word_listener(
    *,
    threshold: float = 0.5,
    device: int | None = None,
    respond: bool = False,
    seconds: float = 5.0,
    language: str | None = None,
    use_gpu_stt: bool = False,
    whisper_model: str | None = None,
    greeting: str = DEFAULT_WAKE_GREETING,
    verify_speaker: bool = False,
) -> None:
    """Low-CPU idle wake-word loop using openWakeWord (ONNX runtime on Windows) + PyAudioWPatch.

    Automatically loads custom ``models/hey_john.onnx`` if present; otherwise falls back to
    built-in ONNX wake models (e.g. ``hey_jarvis``). When ``respond=True``, detecting the
    wake word records a command, transcribes it, runs ``john_hybrid``, and replies aloud.
    """
    import time
    import numpy as np  # type: ignore[import-not-found]
    import openwakeword.utils as oww_utils  # type: ignore[import-not-found]
    import pyaudiowpatch as pyaudio  # type: ignore[import-not-found]
    from openwakeword.model import Model as OWWModel  # type: ignore[import-not-found]

    custom_wake = MODELS_DIR / "hey_john.onnx"
    oww_kwargs: dict[str, Any] = {"inference_framework": "onnx"}
    if custom_wake.is_file():
        oww_kwargs["wakeword_models"] = [str(custom_wake)]
        active_label = "custom 'Hey JOHN' (hey_john.onnx)"
    else:
        active_label = "built-in openWakeWord (default: hey_jarvis; add models/hey_john.onnx for custom 'Hey JOHN')"

    try:
        oww = OWWModel(**oww_kwargs)
    except Exception:
        print("[WAKE WORD] Downloading openWakeWord ONNX model files (one-time)...")
        oww_utils.download_models()
        oww = OWWModel(**oww_kwargs)

    pa = pyaudio.PyAudio()
    chunk = 1280  # 80 ms @ 16 kHz
    stream = pa.open(
        format=pyaudio.paInt16,
        channels=1,
        rate=SAMPLE_RATE,
        input=True,
        input_device_index=device,
        frames_per_buffer=chunk,
    )
    history: list[dict[str, Any]] = []
    cooldown_until = 0.0
    print(f"[WAKE WORD] Listening locally via {active_label} (threshold={threshold}) — press Ctrl+C to stop.")
    if respond:
        print("[WAKE WORD] Hands-free reply mode ON: wake trigger -> record -> STT -> JOHN -> TTS.")
    try:
        while True:
            raw = stream.read(chunk, exception_on_overflow=False)
            if time.monotonic() < cooldown_until:
                continue
            pcm = np.frombuffer(raw, dtype=np.int16)
            preds = oww.predict(pcm)
            for name, score in preds.items():
                if float(score) >= threshold:
                    print(f"[WAKE DETECTED] {name} (score={float(score):.2f})")
                    oww.reset()
                    if respond:
                        import john_hybrid

                        stream.stop_stream()
                        try:
                            _run_one_voice_turn(
                                seconds=seconds,
                                device=device,
                                use_gpu_stt=use_gpu_stt,
                                whisper_model=whisper_model,
                                language=language,
                                tts_enabled=True,
                                verify_speaker=verify_speaker,
                                greeting=greeting,
                                history=history,
                            )
                        finally:
                            cooldown_until = time.monotonic() + 1.5
                            stream.start_stream()
                    else:
                        cooldown_until = time.monotonic() + 1.5
                    break
    except KeyboardInterrupt:
        print("\nStopped wake-word listener.")
    finally:
        stream.stop_stream()
        stream.close()
        pa.terminate()


def run_voice_loop(
    *,
    seconds: float = 5.0,
    use_gpu_stt: bool = False,
    whisper_model: str | None = None,
    language: str | None = None,
    tts_enabled: bool = True,
    device: int | None = None,
) -> int:
    """Push-to-talk (Enter) voice loop wired directly to john_hybrid.run_hybrid_agent()."""
    import numpy as np  # type: ignore[import-not-found]
    import john_hybrid

    history: list[dict[str, Any]] = []
    lang_label = language or "en"
    print(
        f"JOHN Phase 6 Voice Loop (lang={lang_label}) — press Enter to speak, "
        "Ctrl+C to interrupt speech, 'exit' to quit."
    )
    if lang_label.lower() == "te" and tts_enabled:
        print(
            "[TTS NOTE] Offline Kokoro v1.0 does not ship native Telugu voices; "
            "Telugu replies display as text unless cloud/Indic TTS is configured."
        )
    while True:
        try:
            cmd = input("\n[Press Enter to talk / 'exit']> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting voice loop.")
            return 0
        if cmd.lower() in {"exit", "quit"}:
            return 0

        audio = record_audio_seconds(seconds=seconds, device=device)
        rms = float(np.sqrt(np.mean(np.square(audio)))) if len(audio) else 0.0
        if rms < 0.003:
            print(f"[STT] Audio too quiet (RMS={rms:.5f}); skipping phantom transcription.")
            continue
        transcript = transcribe_audio(
            audio,
            use_gpu=use_gpu_stt,
            model_name=whisper_model,
            language=language,
        )
        if not transcript:
            print("[STT] No speech detected.")
            continue
        print(f"You (voice)> {transcript}")
        _handle_voice_utterance(
            transcript,
            history,
            language=language,
            tts_enabled=tts_enabled,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="JOHN Phase 6 offline voice pipeline.")
    parser.add_argument("--test-mic", action="store_true", help="List mics and measure 2s RMS level.")
    parser.add_argument("--test-stt", action="store_true", help="Record 5s and run faster-whisper STT.")
    parser.add_argument("--test-tts", action="store_true", help="Speak a test sentence via kokoro-onnx.")
    parser.add_argument("--wake-word", action="store_true", help="Run openWakeWord idle listener.")
    parser.add_argument("--wake-respond", action="store_true", help="Hands-free mode: wake trigger records, asks JOHN, and speaks reply.")
    parser.add_argument("--hotkey", action="store_true", help="Listen globally for Ctrl+Shift+Space to activate JOHN anywhere in Windows.")
    parser.add_argument("--hotkey-combo", type=str, default=_DEFAULT_HOTKEY, help="Override pynput hotkey combo (default: <ctrl>+<shift>+<space>).")
    parser.add_argument("--wake-greeting", type=str, default=DEFAULT_WAKE_GREETING, help="Greeting spoken when wake word triggers.")
    parser.add_argument("--verify-speaker", action="store_true", help="Check local enrolled voiceprint before executing wake commands.")
    parser.add_argument("--tts", action="store_true", help="Enable spoken Kokoro TTS replies in --hotkey mode (off by default for instant execution).")
    parser.add_argument("--no-tts", action="store_true", help="Disable spoken TTS replies in --wake-respond / --run-voice modes.")
    parser.add_argument("--run-voice", action="store_true", help="Run push-to-talk loop with john_hybrid.")
    parser.add_argument("--gpu-stt", action="store_true", help="Opt-in CUDA Whisper turbo (uses ~1.1 GB VRAM).")
    parser.add_argument("--whisper-model", type=str, default=None, help="Override STT model (e.g. base.en, small).")
    parser.add_argument("--language", type=str, default=None, help="STT language code (e.g. en, te, auto).")
    parser.add_argument("--seconds", type=float, default=5.0, help="Recording duration for push-to-talk / test-stt.")
    parser.add_argument("--device", type=int, default=None, help="Optional input device index from --test-mic.")
    args = parser.parse_args()

    if args.test_mic:
        import numpy as np  # type: ignore[import-not-found]

        mics = list_microphones()
        print(f"Detected {len(mics)} input device(s):")
        for m in mics:
            print(f"  [{m['index']}] {m['name']} ({m['channels']} ch, {m['default_samplerate']:.0f} Hz)")
        sample = record_audio_seconds(seconds=2.0, device=args.device)
        rms = float(np.sqrt(np.mean(np.square(sample)))) if len(sample) else 0.0
        print(f"2s RMS level: {rms:.5f}")
        return 0

    if args.test_stt:
        audio = record_audio_seconds(seconds=args.seconds, device=args.device)
        text = transcribe_audio(
            audio,
            use_gpu=args.gpu_stt,
            model_name=args.whisper_model,
            language=args.language,
        )
        print(f"Transcript: {text!r}")
        return 0

    if args.test_tts:
        ok = speak_text("Hello, I am JOHN. Offline voice output is operational.")
        return 0 if ok else 1

    if args.hotkey:
        run_hotkey_listener(
            hotkey=args.hotkey_combo,
            device=args.device,
            seconds=args.seconds,
            language=args.language or "auto",
            use_gpu_stt=args.gpu_stt,
            whisper_model=args.whisper_model,
            greeting=args.wake_greeting,
            verify_speaker=bool(args.verify_speaker),
            tts_enabled=bool(args.tts and not args.no_tts),
        )
        return 0

    if args.wake_word or args.wake_respond:
        run_wake_word_listener(
            device=args.device,
            respond=bool(args.wake_respond),
            seconds=args.seconds,
            language=args.language,
            use_gpu_stt=args.gpu_stt,
            whisper_model=args.whisper_model,
            greeting=args.wake_greeting,
            verify_speaker=bool(args.verify_speaker),
        )
        return 0

    if args.run_voice:
        return run_voice_loop(
            seconds=args.seconds,
            use_gpu_stt=args.gpu_stt,
            whisper_model=args.whisper_model,
            language=args.language,
            tts_enabled=not args.no_tts,
            device=args.device,
        )

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
