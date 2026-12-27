"""Acoustic features computed on one window of mono audio.

All functions take a float32 numpy array in the range -1..1 and the sample rate.
They are deliberately dependency-free (numpy only) so the live path stays fast.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

EPS = 1e-9


@dataclass(frozen=True)
class WindowFeatures:
    rms_db: float          # loudness in dBFS, 0 is full scale
    f0_hz: float           # fundamental frequency estimate, 0 when unvoiced
    periodicity: float     # 0..1, how harmonic the window is
    centroid_hz: float     # spectral centroid
    voiced_ratio: float    # share of 50 ms frames that look voiced


def rms_db(x: np.ndarray) -> float:
    return float(20.0 * np.log10(np.sqrt(np.mean(x * x) + EPS) + EPS))


def spectral_centroid(x: np.ndarray, sr: int) -> float:
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    freqs = np.fft.rfftfreq(len(x), 1.0 / sr)
    return float(np.sum(freqs * spectrum) / (np.sum(spectrum) + EPS))


def _frame_f0(frame: np.ndarray, sr: int, fmin: float, fmax: float) -> tuple[float, float]:
    """Autocorrelation pitch estimate for one frame. Returns (f0, periodicity)."""
    frame = frame - np.mean(frame)
    energy = float(np.dot(frame, frame))
    if energy < EPS:
        return 0.0, 0.0
    corr = np.correlate(frame, frame, mode="full")[len(frame) - 1 :]
    corr = corr / (corr[0] + EPS)
    lag_min = int(sr / fmax)
    lag_max = min(int(sr / fmin), len(corr) - 1)
    if lag_max <= lag_min:
        return 0.0, 0.0
    segment = corr[lag_min:lag_max]
    best = int(np.argmax(segment))
    periodicity = float(segment[best])
    lag = lag_min + best
    return sr / lag, max(0.0, min(1.0, periodicity))


def pitch(x: np.ndarray, sr: int, fmin: float = 150.0, fmax: float = 1200.0,
          frame_ms: float = 50.0) -> tuple[float, float, float]:
    """Median f0 of voiced frames, mean periodicity, and the voiced ratio."""
    n = int(sr * frame_ms / 1000.0)
    if len(x) < n:
        return 0.0, 0.0, 0.0
    f0s: list[float] = []
    periods: list[float] = []
    voiced = 0
    frames = 0
    for start in range(0, len(x) - n + 1, n // 2):
        frame = x[start : start + n]
        if rms_db(frame) < -50:
            frames += 1
            continue
        f0, per = _frame_f0(frame, sr, fmin, fmax)
        frames += 1
        periods.append(per)
        if per > 0.55 and f0 > 0:
            voiced += 1
            f0s.append(f0)
    if frames == 0:
        return 0.0, 0.0, 0.0
    f0 = float(np.median(f0s)) if f0s else 0.0
    periodicity = float(np.mean(periods)) if periods else 0.0
    return f0, periodicity, voiced / frames


def extract(x: np.ndarray, sr: int) -> WindowFeatures:
    x = np.asarray(x, dtype=np.float32)
    f0, per, voiced_ratio = pitch(x, sr)
    return WindowFeatures(
        rms_db=rms_db(x),
        f0_hz=f0,
        periodicity=per,
        centroid_hz=spectral_centroid(x, sr),
        voiced_ratio=voiced_ratio,
    )
