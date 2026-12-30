"""Unit tests for 100% local voice quality diagnostics & voiceprint matching."""

from __future__ import annotations

import numpy as np
import pytest

import voice_profile


def _synth_voice(freq_hz: float, *, duration: float = 2.0, amp: float = 0.25, sr: int = 16000) -> np.ndarray:
    t = np.linspace(0.0, duration, int(sr * duration), endpoint=False)
    # Rich harmonic tone simulating distinct vocal tract pitch + formants
    sig = (
        0.55 * np.sin(2 * np.pi * freq_hz * t)
        + 0.25 * np.sin(2 * np.pi * (freq_hz * 2.0) * t)
        + 0.12 * np.sin(2 * np.pi * (freq_hz * 3.0) * t)
        + 0.08 * np.sin(2 * np.pi * (freq_hz * 5.0) * t)
    )
    envelope = 0.6 + 0.4 * np.sin(2 * np.pi * 3.0 * t)
    return (sig * envelope * amp).astype(np.float32)


def test_analyze_voice_quality_distinguishes_silence_and_clear_speech():
    silence = np.zeros(16000, dtype=np.float32)
    q_sil = voice_profile.analyze_voice_quality(silence)
    assert q_sil["quality_grade"] == "too_quiet"
    assert q_sil["pitch_hz_median"] is None

    clear = _synth_voice(135.0, duration=2.0, amp=0.3)
    q_ok = voice_profile.analyze_voice_quality(clear)
    assert q_ok["rms"] > 0.05
    assert q_ok["pitch_hz_median"] is not None
    assert 115.0 <= q_ok["pitch_hz_median"] <= 155.0


def test_enroll_and_verify_distinguishes_different_speakers(tmp_path):
    profile_path = tmp_path / "voiceprint_owner.json"
    owner_clips = [
        voice_profile.extract_voice_embedding(_synth_voice(130.0)),
        voice_profile.extract_voice_embedding(_synth_voice(134.0)),
        voice_profile.extract_voice_embedding(_synth_voice(128.0)),
    ]
    saved = voice_profile.save_voice_profile(
        owner_clips,
        owner_name="Roopeswara",
        profile_path=profile_path,
        threshold=0.86,
    )
    assert saved["owner_name"] == "Roopeswara"
    assert saved["sample_count"] == 3
    assert profile_path.is_file()

    # Same speaker matches
    same = voice_profile.verify_speaker_audio(_synth_voice(132.0), profile_path=profile_path)
    assert same["enrolled"] is True
    assert same["matched"] is True
    assert same["match_percent"] >= 90.0

    # Clearly different speaker is rejected
    other = voice_profile.verify_speaker_audio(_synth_voice(265.0), profile_path=profile_path)
    assert other["enrolled"] is True
    assert other["matched"] is False
    assert other["similarity"] < same["similarity"]


def test_short_or_silent_clip_rejected():
    with pytest.raises(ValueError):
        voice_profile.extract_voice_embedding(np.zeros(8000, dtype=np.float32))
    with pytest.raises(ValueError):
        voice_profile.extract_voice_embedding(np.zeros(20000, dtype=np.float32))
