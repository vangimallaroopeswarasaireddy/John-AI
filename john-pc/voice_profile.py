"""100% local voice quality diagnostics & owner voiceprint enrollment/verification.

All audio and embeddings stay strictly on this PC (gitignored ``models/voiceprint_owner.json``).
Uses numpy + scipy only — zero cloud uploads and zero PyTorch required.

Honesty note:
  Acoustic MFCC + pitch embeddings are useful for convenience speaker checking and
  voice quality diagnostics in quiet rooms, NOT as a cryptographic password replacement
  or defense against high-quality voice spoofing. For security-grade speaker verification,
  pair with an explicit passphrase or a dedicated neural ECAPA-TDNN ONNX model.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from scipy.fftpack import dct
from scipy.signal import get_window

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
DEFAULT_PROFILE_PATH = MODELS_DIR / "voiceprint_owner.json"
DEFAULT_OWNER_NAME = "Roopeswara"
SAMPLE_RATE = 16000
DEFAULT_MATCH_THRESHOLD = 0.75

ENROLL_PROMPTS: tuple[str, ...] = (
    "Hi JOHN, this is Roopeswara.",
    "Hey JOHN, what is the status of my PC today?",
    "Namaskaram JOHN, Telugu lo matladu.",
    "JOHN, please check my tasks and reminders.",
    "Hi JOHN, recognize my voice for commands.",
)


def _hz_to_mel(hz: np.ndarray | float) -> np.ndarray | float:
    return 2595.0 * np.log10(1.0 + np.asarray(hz, dtype=np.float64) / 700.0)


def _mel_to_hz(mel: np.ndarray | float) -> np.ndarray | float:
    return 700.0 * (10.0 ** (np.asarray(mel, dtype=np.float64) / 2595.0) - 1.0)


def _mel_filterbank(n_filters: int, n_fft: int, sample_rate: int) -> np.ndarray:
    low_mel = float(_hz_to_mel(80.0))
    high_mel = float(_hz_to_mel(min(7600.0, sample_rate / 2.0)))
    mel_points = np.linspace(low_mel, high_mel, n_filters + 2)
    hz_points = _mel_to_hz(mel_points)
    bins = np.floor((n_fft + 1) * hz_points / sample_rate).astype(int)
    fbank = np.zeros((n_filters, n_fft // 2 + 1), dtype=np.float64)
    for m in range(1, n_filters + 1):
        left, center, right = bins[m - 1], bins[m], bins[m + 1]
        if center == left:
            center += 1
        if right == center:
            right += 1
        for k in range(max(0, left), min(center, fbank.shape[1])):
            fbank[m - 1, k] = (k - left) / max(1, center - left)
        for k in range(max(0, center), min(right, fbank.shape[1])):
            fbank[m - 1, k] = (right - k) / max(1, right - center)
    return fbank


def _estimate_pitch_hz(frame: np.ndarray, sample_rate: int) -> float | None:
    """Simple autocorrelation fundamental frequency estimator (70–350 Hz)."""
    if len(frame) < 256:
        return None
    centered = frame - float(np.mean(frame))
    energy = float(np.dot(centered, centered))
    if energy < 1e-6:
        return None
    corr = np.correlate(centered, centered, mode="full")[len(centered) - 1 :]
    min_lag = max(1, int(sample_rate / 350.0))
    max_lag = min(len(corr) - 1, int(sample_rate / 70.0))
    if max_lag <= min_lag:
        return None
    segment = corr[min_lag:max_lag]
    peak_idx = int(np.argmax(segment))
    peak_val = float(segment[peak_idx])
    if corr[0] <= 0 or (peak_val / corr[0]) < 0.35:
        return None
    lag = min_lag + peak_idx
    return float(sample_rate / lag)


def analyze_voice_quality(audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> dict[str, Any]:
    """Compute objective capture quality metrics ('how my voice was')."""
    sig = np.asarray(audio, dtype=np.float64).reshape(-1)
    if sig.size == 0:
        return {
            "duration_s": 0.0,
            "rms": 0.0,
            "peak": 0.0,
            "clipping_ratio": 0.0,
            "active_speech_ratio": 0.0,
            "snr_db_est": 0.0,
            "pitch_hz_median": None,
            "quality_grade": "empty",
            "tip": "No audio captured. Check microphone selection.",
        }

    rms = float(np.sqrt(np.mean(sig * sig)))
    peak = float(np.max(np.abs(sig)))
    clipping_ratio = float(np.mean(np.abs(sig) >= 0.98))

    frame_len = max(160, int(0.025 * sample_rate))
    hop = max(80, int(0.010 * sample_rate))
    frame_rms: list[float] = []
    pitches: list[float] = []
    for start in range(0, max(1, sig.size - frame_len + 1), hop):
        frame = sig[start : start + frame_len]
        if frame.size < frame_len:
            break
        fr = float(np.sqrt(np.mean(frame * frame)))
        frame_rms.append(fr)
        if fr > 0.01:
            f0 = _estimate_pitch_hz(frame, sample_rate)
            if f0 is not None:
                pitches.append(f0)

    if frame_rms:
        arr = np.asarray(frame_rms, dtype=np.float64)
        noise_floor = float(np.percentile(arr, 15))
        speech_level = float(np.percentile(arr, 90))
        active_thresh = max(0.008, noise_floor * 2.5)
        active_ratio = float(np.mean(arr >= active_thresh))
        snr_db = float(20.0 * np.log10((speech_level + 1e-6) / (noise_floor + 1e-6)))
    else:
        active_ratio = 0.0
        snr_db = 0.0

    pitch_med = round(float(np.median(pitches)), 1) if pitches else None

    if rms < 0.005 or active_ratio < 0.12:
        grade = "too_quiet"
        tip = "Speak closer to the mic or raise input gain (or use headset --device 16)."
    elif clipping_ratio > 0.02:
        grade = "clipping"
        tip = "Mic input is too loud/distorted. Lower input gain or step back slightly."
    elif snr_db < 8.0:
        grade = "noisy"
        tip = "Background noise is high. Move to a quieter spot or use a headset mic."
    elif snr_db >= 15.0 and active_ratio >= 0.25:
        grade = "excellent"
        tip = "Clear voice signal suitable for STT and voiceprint enrollment."
    else:
        grade = "good"
        tip = "Usable voice signal."

    return {
        "duration_s": round(float(sig.size / sample_rate), 2),
        "rms": round(rms, 5),
        "peak": round(peak, 4),
        "clipping_ratio": round(clipping_ratio, 5),
        "active_speech_ratio": round(active_ratio, 3),
        "snr_db_est": round(snr_db, 1),
        "pitch_hz_median": pitch_med,
        "quality_grade": grade,
        "tip": tip,
    }


def extract_voice_embedding(
    audio: np.ndarray,
    sample_rate: int = SAMPLE_RATE,
    n_mfcc: int = 20,
    n_mels: int = 32,
    n_fft: int = 512,
) -> np.ndarray:
    """Extract an L2-normalized acoustic speaker vector (MFCC mean/std + pitch stat)."""
    sig = np.asarray(audio, dtype=np.float64).reshape(-1)
    if sig.size < int(0.4 * sample_rate):
        raise ValueError("Audio clip too short (need at least 0.4s).")

    # Pre-emphasis
    emphasized = np.append(sig[0], sig[1:] - 0.97 * sig[:-1])
    frame_len = int(0.025 * sample_rate)
    hop = int(0.010 * sample_rate)
    win = get_window("hamming", frame_len, fftbins=True)

    frames: list[np.ndarray] = []
    pitches: list[float] = []
    frame_candidates: list[tuple[float, np.ndarray, np.ndarray]] = []
    for start in range(0, emphasized.size - frame_len + 1, hop):
        raw_frame = sig[start : start + frame_len]
        fr_rms = float(np.sqrt(np.mean(raw_frame * raw_frame)))
        if fr_rms < 0.008:
            continue
        frame_candidates.append((fr_rms, raw_frame, emphasized[start : start + frame_len] * win))

    if len(frame_candidates) < 10:
        raise ValueError("Not enough voiced speech detected. Speak louder and closer to the mic.")

    # Keep only genuinely strong speech frames (adaptive gate) so pauses/room noise
    # do not drag down same-speaker similarity on laptop array mics.
    p90_rms = float(np.percentile([c[0] for c in frame_candidates], 90))
    energy_gate = max(0.008, 0.28 * p90_rms)
    for fr_rms, raw_frame, emp_frame in frame_candidates:
        if fr_rms < energy_gate:
            continue
        frames.append(emp_frame)
        f0 = _estimate_pitch_hz(raw_frame, sample_rate)
        if f0 is not None:
            pitches.append(f0)

    if len(frames) < 10:
        frames = [c[2] for c in frame_candidates]
        pitches = [
            f0
            for _r, raw_f, _e in frame_candidates
            if (f0 := _estimate_pitch_hz(raw_f, sample_rate)) is not None
        ]

    mat = np.stack(frames, axis=0)
    mag = np.abs(np.fft.rfft(mat, n=n_fft, axis=1))
    power = (mag * mag) / float(n_fft)
    fbank = _mel_filterbank(n_mels, n_fft, sample_rate)
    energies = np.dot(power, fbank.T)
    energies = np.where(energies <= 1e-10, 1e-10, energies)
    log_e = np.log(energies)
    mfcc = dct(log_e, type=2, axis=1, norm="ortho")[:, 1 : n_mfcc + 1]

    mean_vec = np.mean(mfcc, axis=0)
    std_vec = np.std(mfcc, axis=0)
    pitch_mean = float(np.median(pitches)) / 200.0 if pitches else 0.0
    pitch_std = float(np.std(pitches)) / 100.0 if len(pitches) >= 3 else 0.0

    # Emphasize cepstral mean (timbre/vocal tract) over variance
    vec = np.concatenate([mean_vec, 0.35 * std_vec, np.array([pitch_mean, 0.25 * pitch_std])])
    norm = float(np.linalg.norm(vec))
    if norm <= 1e-10:
        raise ValueError("Degenerate audio signal; could not build voiceprint.")
    return (vec / norm).astype(np.float64)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na <= 1e-10 or nb <= 1e-10:
        return 0.0
    return float(np.clip(np.dot(a, b) / (na * nb), -1.0, 1.0))


def save_voice_profile(
    embeddings: list[np.ndarray],
    *,
    owner_name: str = DEFAULT_OWNER_NAME,
    profile_path: Path = DEFAULT_PROFILE_PATH,
    sample_rate: int = SAMPLE_RATE,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
) -> dict[str, Any]:
    if not embeddings:
        raise ValueError("At least one valid voice embedding is required.")
    stacked = np.stack(embeddings, axis=0)
    centroid = np.mean(stacked, axis=0)
    centroid = centroid / max(1e-10, float(np.linalg.norm(centroid)))
    intra_sims = [cosine_similarity(e, centroid) for e in embeddings]
    profile = {
        "schema_version": 1,
        "owner_name": owner_name,
        "engine": "local_mfcc_pitch_v1",
        "sample_rate": sample_rate,
        "sample_count": len(embeddings),
        "threshold": round(float(threshold), 3),
        "intra_similarity_min": round(float(min(intra_sims)), 4),
        "intra_similarity_mean": round(float(np.mean(intra_sims)), 4),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "embedding": [round(float(x), 7) for x in centroid.tolist()],
        "security_note": "Convenience local speaker check only; not a cryptographic password.",
    }
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    profile_path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    return profile


def load_voice_profile(profile_path: Path = DEFAULT_PROFILE_PATH) -> dict[str, Any] | None:
    if not profile_path.is_file():
        return None
    try:
        data = json.loads(profile_path.read_text(encoding="utf-8"))
        if not isinstance(data.get("embedding"), list):
            return None
        return data
    except Exception:
        return None


def verify_speaker_audio(
    audio: np.ndarray,
    *,
    sample_rate: int = SAMPLE_RATE,
    profile_path: Path = DEFAULT_PROFILE_PATH,
    threshold_override: float | None = None,
) -> dict[str, Any]:
    profile = load_voice_profile(profile_path)
    quality = analyze_voice_quality(audio, sample_rate)
    if profile is None:
        return {
            "enrolled": False,
            "matched": False,
            "similarity": 0.0,
            "match_percent": 0.0,
            "threshold": threshold_override or DEFAULT_MATCH_THRESHOLD,
            "owner_name": DEFAULT_OWNER_NAME,
            "quality": quality,
            "reason": "No local voiceprint enrolled yet. Run: python voice_profile.py --enroll",
        }
    try:
        probe = extract_voice_embedding(audio, sample_rate)
    except ValueError as exc:
        return {
            "enrolled": True,
            "matched": False,
            "similarity": 0.0,
            "match_percent": 0.0,
            "threshold": float(threshold_override if threshold_override is not None else profile.get("threshold", DEFAULT_MATCH_THRESHOLD)),
            "owner_name": str(profile.get("owner_name", DEFAULT_OWNER_NAME)),
            "quality": quality,
            "reason": str(exc),
        }

    ref = np.asarray(profile["embedding"], dtype=np.float64)
    sim = cosine_similarity(probe, ref)
    thresh = float(threshold_override if threshold_override is not None else profile.get("threshold", DEFAULT_MATCH_THRESHOLD))
    matched = sim >= thresh
    return {
        "enrolled": True,
        "matched": matched,
        "similarity": round(sim, 4),
        "match_percent": round(max(0.0, sim) * 100.0, 1),
        "threshold": round(thresh, 3),
        "owner_name": str(profile.get("owner_name", DEFAULT_OWNER_NAME)),
        "quality": quality,
        "engine": str(profile.get("engine", "local_mfcc_pitch_v1")),
        "reason": "Voice matched enrolled owner profile." if matched else "Voice similarity below threshold.",
    }


def _record(seconds: float, device: int | None) -> np.ndarray:
    import sounddevice as sd  # type: ignore[import-not-found]

    frames = int(max(0.5, seconds) * SAMPLE_RATE)
    print(f"[MIC LIVE] Recording {seconds:.1f}s... speak now.")
    audio = sd.rec(frames, samplerate=SAMPLE_RATE, channels=1, dtype="float32", device=device)
    sd.wait()
    print("[MIC STOP] Done.")
    return np.squeeze(audio)


def main() -> int:
    parser = argparse.ArgumentParser(description="JOHN local voice diagnostics & speaker enrollment.")
    parser.add_argument("--enroll", action="store_true", help="Enroll local owner voiceprint (strictly on-device).")
    parser.add_argument("--verify", action="store_true", help="Verify speaker against enrolled local voiceprint.")
    parser.add_argument("--analyze", action="store_true", help="Measure mic/voice quality ('how my voice was').")
    parser.add_argument("--status", action="store_true", help="Show local voiceprint status.")
    parser.add_argument("--delete", action="store_true", help="Delete local voiceprint file.")
    parser.add_argument("--owner", type=str, default=DEFAULT_OWNER_NAME, help="Owner display name.")
    parser.add_argument("--samples", type=int, default=5, help="Number of enrollment clips.")
    parser.add_argument("--seconds", type=float, default=3.5, help="Seconds per clip.")
    parser.add_argument("--threshold", type=float, default=None, help="Override cosine match threshold.")
    parser.add_argument("--device", type=int, default=None, help="Input mic device index.")
    args = parser.parse_args()

    if args.delete:
        if DEFAULT_PROFILE_PATH.exists():
            DEFAULT_PROFILE_PATH.unlink()
            print(f"Deleted local voiceprint: {DEFAULT_PROFILE_PATH}")
        else:
            print("No local voiceprint to delete.")
        return 0

    if args.status:
        profile = load_voice_profile()
        if not profile:
            print("Status: NOT ENROLLED (run: python voice_profile.py --enroll)")
            return 0
        summary = {k: v for k, v in profile.items() if k != "embedding"}
        print(json.dumps(summary, indent=2))
        return 0

    if args.analyze:
        audio = _record(args.seconds, args.device)
        print(json.dumps(analyze_voice_quality(audio), indent=2))
        return 0

    if args.enroll:
        target_samples = max(2, min(10, args.samples))
        print(f"Local Voice Enrollment for '{args.owner}' ({target_samples} clips, stored ONLY on this PC).")
        print("Note: Acoustic MFCC voiceprint is a convenience check, not a cryptographic password.")
        embeddings: list[np.ndarray] = []
        for idx in range(target_samples):
            prompt = ENROLL_PROMPTS[idx % len(ENROLL_PROMPTS)]
            input(f"\n[{idx + 1}/{target_samples}] Press Enter and say: \"{prompt}\" > ")
            audio = _record(args.seconds, args.device)
            qual = analyze_voice_quality(audio)
            print(
                f"  Quality: {qual['quality_grade']} | RMS={qual['rms']} | SNR~{qual['snr_db_est']} dB | Pitch={qual['pitch_hz_median']} Hz"
            )
            try:
                emb = extract_voice_embedding(audio)
                embeddings.append(emb)
                print("  Sample accepted.")
            except ValueError as exc:
                print(f"  Sample skipped: {exc} ({qual['tip']})")
        if len(embeddings) < 2:
            print("Enrollment failed: need at least 2 clear speech clips.")
            return 1
        saved = save_voice_profile(
            embeddings,
            owner_name=args.owner,
            threshold=args.threshold if args.threshold is not None else DEFAULT_MATCH_THRESHOLD,
        )
        print(
            f"\nEnrolled '{saved['owner_name']}' locally with {saved['sample_count']} sample(s). "
            f"Consistency mean={saved['intra_similarity_mean']} min={saved['intra_similarity_min']} -> {DEFAULT_PROFILE_PATH}"
        )
        return 0

    if args.verify:
        audio = _record(args.seconds, args.device)
        res = verify_speaker_audio(audio, threshold_override=args.threshold)
        print(json.dumps(res, indent=2))
        return 0 if res["matched"] else 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
