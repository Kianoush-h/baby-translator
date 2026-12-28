"""Pipeline tests on synthetic audio: a cry-like harmonic tone versus noise and silence."""

import numpy as np
import pytest

from babytranslator.features import extract
from babytranslator.pipeline import Pipeline

SR = 16000


def cry_like(seconds: float = 1.0, f0: float = 450.0, level: float = 0.3) -> np.ndarray:
    """Harmonic tone with slow vibrato, roughly the shape of an infant cry."""
    t = np.arange(int(SR * seconds)) / SR
    vibrato = 1.0 + 0.03 * np.sin(2 * np.pi * 5 * t)
    phase = 2 * np.pi * np.cumsum(f0 * vibrato) / SR
    tone = sum(np.sin(k * phase) / k for k in range(1, 6))
    return (level * tone / np.max(np.abs(tone))).astype(np.float32)


def noise(seconds: float = 1.0, level: float = 0.05) -> np.ndarray:
    rng = np.random.default_rng(0)
    return (level * rng.standard_normal(int(SR * seconds))).astype(np.float32)


def silence(seconds: float = 1.0) -> np.ndarray:
    return np.zeros(int(SR * seconds), dtype=np.float32)


def test_features_find_the_pitch_of_a_cry_like_tone():
    feats = extract(cry_like(f0=450.0), SR)
    assert 400 < feats.f0_hz < 500
    assert feats.periodicity > 0.7
    assert feats.rms_db > -20


def test_silence_is_not_crying():
    p = Pipeline(sr=SR)
    for _ in range(3):
        result = p.analyse(silence())
    assert not result.crying
    assert result.mood == "calm"
    assert result.stress == 0


def test_noise_is_not_crying():
    p = Pipeline(sr=SR)
    for _ in range(3):
        result = p.analyse(noise())
    assert not result.crying


def test_cry_like_tone_is_detected_and_raises_stress():
    p = Pipeline(sr=SR)
    for _ in range(5):
        result = p.analyse(cry_like())
    assert result.crying
    assert result.cry_prob > 0.5
    assert result.stress > 20
    assert result.mood in {"fussy", "distressed"}
    assert set(result.need_dist) == {"hungry", "tired", "discomfort", "pain", "burping", "lonely"}


def test_stress_falls_back_after_the_cry_stops():
    p = Pipeline(sr=SR)
    for _ in range(5):
        p.analyse(cry_like())
    high = p.analyse(cry_like()).stress
    for _ in range(25):
        result = p.analyse(silence())
    assert result.stress < high
    assert not result.crying


@pytest.mark.parametrize("seconds", [0.5, 1.0, 2.0])
def test_any_window_length_is_accepted(seconds):
    result = Pipeline(sr=SR).analyse(cry_like(seconds))
    assert result.t == pytest.approx(seconds, abs=0.1)
