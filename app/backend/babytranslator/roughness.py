"""Roughness of a cry: the acoustic family that marks pain in infant cries.

Pain cries are rougher than no-pain cries: less periodic (lower harmonics-to-noise
ratio), noisier spectrum (higher entropy and flatness) and less stable from one
pitch period to the next (jitter, shimmer). This is the family the Fauchon pain
study reduced to one roughness index, and docs/STRESS.md records how the index
built here, with scaling fixed on EnesBabyCries1, behaves on that study's cries.

Everything is numpy on 50 ms frames so it runs on the live path next to
`features.extract`. Each frame measure is pooled over a window with the median;
`index()` maps the pooled measures to 0..1 with fixed percentiles and averages
them with equal weight and the sign the literature gives them.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .features import EPS, _frame_f0, rms_db

# 10th and 90th percentile of each measure over 3 s cry windows from the
# EnesBabyCries1 training babies (scripts/arousal_index.py scale); a window at
# the 10th percentile of roughness scores 0, at the 90th scores 1.
SCALE: dict[str, tuple[float, float]] = {
    "hnr_db": (3.2, 8.9),
    "entropy": (0.41, 0.64),
    "flatness": (0.008, 0.080),
    "jitter": (0.012, 0.13),
    "shimmer": (0.11, 0.27),
}
# +1 when a higher value means a rougher cry, -1 when a lower value does.
SIGN = {"hnr_db": -1.0, "entropy": 1.0, "flatness": 1.0, "jitter": 1.0, "shimmer": 1.0}
NAMES = tuple(SCALE)


@dataclass(frozen=True)
class Roughness:
    hnr_db: float       # median harmonics-to-noise ratio of voiced frames, dB
    entropy: float      # median normalised spectral entropy, 0..1
    flatness: float     # median spectral flatness, 0..1
    jitter: float       # mean relative f0 change between consecutive voiced frames
    shimmer: float      # mean relative amplitude change between consecutive voiced frames
    voiced_frames: int  # how many voiced frames the numbers rest on

    def as_dict(self) -> dict[str, float]:
        return {n: float(getattr(self, n)) for n in NAMES}


def measure(x: np.ndarray, sr: int, frame_ms: float = 50.0, min_db: float = -50.0,
            fmin: float = 150.0, fmax: float = 1200.0) -> Roughness:
    """Frame-pooled roughness measures of one window of mono audio."""
    x = np.asarray(x, dtype=np.float32)
    n = int(sr * frame_ms / 1000.0)
    if len(x) < n:
        return Roughness(0.0, 0.0, 0.0, 0.0, 0.0, 0)
    window = np.hanning(n).astype(np.float32)
    hnr, ent, flat, f0s, amps = [], [], [], [], []
    for start in range(0, len(x) - n + 1, n // 2):
        frame = x[start : start + n]
        if rms_db(frame) < min_db:
            f0s.append(0.0)
            amps.append(0.0)
            continue
        f0, per = _frame_f0(frame, sr, fmin, fmax)
        spectrum = np.abs(np.fft.rfft(frame * window)) ** 2 + EPS
        p = spectrum / spectrum.sum()
        ent.append(float(-(p * np.log(p)).sum() / np.log(len(p))))
        flat.append(float(np.exp(np.mean(np.log(spectrum))) / np.mean(spectrum)))
        if per > 0.55 and f0 > 0:
            r = min(per, 0.9999)
            hnr.append(10.0 * np.log10(r / (1.0 - r)))
            f0s.append(f0)
            amps.append(float(np.sqrt(np.mean(frame * frame))))
        else:
            f0s.append(0.0)
            amps.append(0.0)
    jitter = _relative_change(np.array(f0s))
    shimmer = _relative_change(np.array(amps))
    return Roughness(
        hnr_db=float(np.median(hnr)) if hnr else 0.0,
        entropy=float(np.median(ent)) if ent else 0.0,
        flatness=float(np.median(flat)) if flat else 0.0,
        jitter=jitter, shimmer=shimmer, voiced_frames=len(hnr),
    )


def _relative_change(v: np.ndarray) -> float:
    """Mean |v[i] - v[i-1]| / mean(v) over consecutive pairs where both are voiced."""
    if len(v) < 2:
        return 0.0
    a, b = v[:-1], v[1:]
    ok = (a > 0) & (b > 0)
    if ok.sum() < 1:
        return 0.0
    return float(np.mean(np.abs(a[ok] - b[ok])) / (np.mean(v[v > 0]) + EPS))


def index(values: dict[str, float], scale: dict[str, tuple[float, float]] = SCALE) -> float:
    """Equal-weight roughness index 0..1 from pooled measures (dict of NAMES)."""
    parts = []
    for name in NAMES:
        lo, hi = scale[name]
        z = (float(values[name]) - lo) / (hi - lo)
        if SIGN[name] < 0:
            z = 1.0 - z
        parts.append(min(1.0, max(0.0, z)))
    return float(np.mean(parts))


def am_roughness(x: np.ndarray, sr: int, lo: float = 30.0, hi: float = 150.0,
                 env_sr: int = 1000) -> float:
    """Share of amplitude-modulation power between `lo` and `hi` Hz.

    Subharmonics, sidebands and chaotic phonation show up as fast amplitude
    modulation of the cry envelope; the modulation-spectrum roughness of the
    soundgen package (the corpus descriptor `roughness_median_S`) measures the
    same thing. Envelope by rectification and decimation to `env_sr`, power
    spectrum of the mean-removed envelope, ratio of the band to 1 Hz..env_sr/2.
    """
    from scipy.signal import resample_poly

    x = np.asarray(x, dtype=np.float32)
    if len(x) < sr // 10:
        return 0.0
    env = np.abs(x)
    step = max(1, sr // env_sr)
    env = resample_poly(env, 1, step)
    env = env - env.mean()
    if np.max(np.abs(env)) < EPS:
        return 0.0
    spec = np.abs(np.fft.rfft(env * np.hanning(len(env)))) ** 2
    freqs = np.fft.rfftfreq(len(env), step / sr)
    total = spec[freqs >= 1.0].sum() + EPS
    return float(spec[(freqs >= lo) & (freqs <= hi)].sum() / total)
