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
SAMPLE_RATE = 16000


_whisper_cache: dict[tuple[Any, ...], Any] = {}
_kokoro_cache: Any = None


def build_whisper_config(*, use_gpu: bool = False, model_name: str | None = None) -> dict[str, Any]:
    """Return hardware-tuned faster-whisper initialization kwargs."""
    if use_gpu:
        return {
            "model_size_or_path": model_name or "turbo",
            "device": "cuda",
            "compute_type": "int8_float16",
        }
    return {
        "model_size_or_path": model_name or DEFAULT_WHISPER_MODEL,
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

    cfg = build_whisper_config(use_gpu=use_gpu, model_name=model_name)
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
        language=language,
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


def run_wake_word_listener(*, threshold: float = 0.5, device: int | None = None) -> None:
    """Low-CPU idle wake-word loop using openWakeWord (ONNX runtime on Windows) + PyAudioWPatch."""
    import numpy as np  # type: ignore[import-not-found]
    import openwakeword.utils as oww_utils  # type: ignore[import-not-found]
    import pyaudiowpatch as pyaudio  # type: ignore[import-not-found]
    from openwakeword.model import Model as OWWModel  # type: ignore[import-not-found]

    try:
        oww = OWWModel(inference_framework="onnx")
    except Exception:
        print("[WAKE WORD] Downloading openWakeWord ONNX model files (one-time)...")
        oww_utils.download_models()
        oww = OWWModel(inference_framework="onnx")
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
    print(f"[WAKE WORD] Listening locally (threshold={threshold}) — press Ctrl+C to stop.")
    try:
        while True:
            raw = stream.read(chunk, exception_on_overflow=False)
            pcm = np.frombuffer(raw, dtype=np.int16)
            preds = oww.predict(pcm)
            for name, score in preds.items():
                if float(score) >= threshold:
                    print(f"[WAKE DETECTED] {name} (score={float(score):.2f})")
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
    tts_enabled: bool = True,
    device: int | None = None,
) -> int:
    """Push-to-talk (Enter) voice loop wired directly to john_hybrid.run_hybrid_agent()."""
    import numpy as np  # type: ignore[import-not-found]
    import john_hybrid

    history: list[dict[str, Any]] = []
    print("JOHN Phase 6 Voice Loop — press Enter to speak, Ctrl+C to interrupt speech, 'exit' to quit.")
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
        transcript = transcribe_audio(audio, use_gpu=use_gpu_stt, model_name=whisper_model)
        if not transcript:
            print("[STT] No speech detected.")
            continue
        print(f"You (voice)> {transcript}")
        reply, backend = john_hybrid.run_hybrid_agent(transcript, history)
        tag = "CLOUD" if backend == "cloud" else "LOCAL"
        print(f"JOHN [{tag}]> {reply}")
        if tts_enabled:
            speak_text(reply)


def main() -> int:
    parser = argparse.ArgumentParser(description="JOHN Phase 6 offline voice pipeline.")
    parser.add_argument("--test-mic", action="store_true", help="List mics and measure 2s RMS level.")
    parser.add_argument("--test-stt", action="store_true", help="Record 5s and run faster-whisper STT.")
    parser.add_argument("--test-tts", action="store_true", help="Speak a test sentence via kokoro-onnx.")
    parser.add_argument("--wake-word", action="store_true", help="Run openWakeWord idle listener.")
    parser.add_argument("--run-voice", action="store_true", help="Run push-to-talk loop with john_hybrid.")
    parser.add_argument("--gpu-stt", action="store_true", help="Opt-in CUDA Whisper turbo (uses ~1.1 GB VRAM).")
    parser.add_argument("--whisper-model", type=str, default=None, help="Override STT model (e.g. base.en, small).")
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
        text = transcribe_audio(audio, use_gpu=args.gpu_stt, model_name=args.whisper_model)
        print(f"Transcript: {text!r}")
        return 0

    if args.test_tts:
        ok = speak_text("Hello, I am JOHN. Offline voice output is operational.")
        return 0 if ok else 1

    if args.wake_word:
        run_wake_word_listener(device=args.device)
        return 0

    if args.run_voice:
        return run_voice_loop(
            seconds=args.seconds,
            use_gpu_stt=args.gpu_stt,
            whisper_model=args.whisper_model,
            device=args.device,
        )

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
