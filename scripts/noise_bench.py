"""Noise robustness of the cry detectors: false positives on non-cry sound and
misses on cries buried in it.

Negatives: speech (hoyyu1 vox clips), television-like mixtures (speech plus
laughter and applause from ESC-50), white noise, pink noise. Positives: ESC-50
crying_baby clips, clean and mixed with each noise at 0 dB and -10 dB SNR.
Every clip is 5 s, fed as five one-second windows through the Pipeline; a clip
counts as "crying" when any of the last three windows is flagged. Levels are
normalised to -20 dBFS RMS so loudness alone does not decide.

    python scripts/noise_bench.py --detector heuristic --clips 12
    python scripts/noise_bench.py --detector clap --clips 12 --markdown

Datasets are read only. Paths default to the baby-lab folders on this machine.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))

SR = 16000
LAB = Path("C:/Users/ASUS/Desktop/baby-lab/data")
ESC50 = LAB / "ESC-50/ESC-50-master"
HOYYU_NEG = LAB / "hf_hoyyu1_infant-cry-detection/extracted/negative"
TARGET_DB = -20.0


def load(path: Path, seconds: float = 5.0) -> np.ndarray:
    import soundfile as sf
    from scipy.signal import resample_poly

    audio, sr = sf.read(path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != SR:
        audio = resample_poly(audio, SR, sr).astype(np.float32)
    n = int(seconds * SR)
    if len(audio) < n:
        audio = np.pad(audio, (0, n - len(audio)))
    return audio[:n]


def esc50(category: str, n: int, rng: np.random.Generator) -> list[np.ndarray]:
    with open(ESC50 / "meta" / "esc50.csv", newline="") as fh:
        files = sorted(r["filename"] for r in csv.DictReader(fh) if r["category"] == category)
    picked = rng.choice(files, size=min(n, len(files)), replace=False)
    return [load(ESC50 / "audio" / f) for f in picked]


def hoyyu(prefix: str, n: int, rng: np.random.Generator) -> list[np.ndarray]:
    files = sorted(HOYYU_NEG.glob(f"{prefix}_*.wav"))
    picked = rng.choice(len(files), size=min(n, len(files)), replace=False)
    return [load(files[i]) for i in picked]


def normalise(x: np.ndarray, db: float | None = None) -> np.ndarray:
    db = TARGET_DB if db is None else db
    rms = float(np.sqrt(np.mean(x * x)) + 1e-9)
    y = x * (10 ** (db / 20.0) / rms)
    return np.clip(y, -1.0, 1.0).astype(np.float32)


def white(n: int, rng: np.random.Generator) -> list[np.ndarray]:
    return [normalise(rng.standard_normal(5 * SR).astype(np.float32)) for _ in range(n)]


def pink(n: int, rng: np.random.Generator) -> list[np.ndarray]:
    out = []
    for _ in range(n):
        spectrum = np.fft.rfft(rng.standard_normal(5 * SR))
        freqs = np.fft.rfftfreq(5 * SR, 1.0 / SR)
        spectrum[1:] /= np.sqrt(freqs[1:])
        spectrum[0] = 0
        out.append(normalise(np.fft.irfft(spectrum, n=5 * SR).astype(np.float32)))
    return out


def television(speech: list[np.ndarray], n: int, rng: np.random.Generator) -> list[np.ndarray]:
    """Speech with laughter and applause under it, band-limited like a small speaker."""
    from scipy.signal import butter, sosfilt

    extras = esc50("laughing", n, rng) + esc50("clapping", n, rng)
    sos = butter(4, [120, 6000], btype="band", fs=SR, output="sos")
    out = []
    for i in range(n):
        mix = normalise(speech[i % len(speech)]) + 0.5 * normalise(extras[i]) + 0.35 * normalise(extras[n + i])
        out.append(normalise(sosfilt(sos, mix).astype(np.float32)))
    return out


def mix(cry: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    cry = normalise(cry)
    noise = normalise(noise, TARGET_DB - snr_db)
    return np.clip(cry + noise, -1.0, 1.0).astype(np.float32)


_DETECTORS: dict[str, object] = {}


def judge(detector_name: str, clips: list[np.ndarray]) -> int:
    """How many clips are flagged as crying (any of the last three windows)."""
    from babytranslator.detectors import make_detector
    from babytranslator.pipeline import Pipeline

    shared = _DETECTORS.setdefault(detector_name, make_detector(detector_name))
    flagged = 0
    for clip in clips:
        det = shared.fresh() if hasattr(shared, "fresh") else shared
        pipe = Pipeline(detector=det, sr=SR)
        hits = [pipe.analyse(clip[i * SR:(i + 1) * SR]).crying for i in range(5)]
        flagged += any(hits[2:])
    return flagged


def main() -> None:
    global TARGET_DB
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--detector", default="heuristic", choices=["heuristic", "clap"])
    parser.add_argument("--clips", type=int, default=12, help="clips per condition")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--level", type=float, default=TARGET_DB, help="RMS level in dBFS for all clips")
    args = parser.parse_args()
    TARGET_DB = args.level
    os.environ.setdefault("BT_THREADS", "2")
    rng = np.random.default_rng(args.seed)
    n = args.clips

    speech = hoyyu("vox", n, rng)
    noises = {
        "speech": [normalise(s) for s in speech],
        "television": television(speech, n, rng),
        "white noise": white(n, rng),
        "pink noise": pink(n, rng),
    }
    cries = esc50("crying_baby", n, rng)

    rows = []
    for name, clips in noises.items():
        fp = judge(args.detector, clips)
        rows.append((f"{name} alone", "false positives", fp, n))
    rows.append(("cry, clean", "misses", n - judge(args.detector, [normalise(c) for c in cries]), n))
    for snr in (0, -10):
        for name, clips in noises.items():
            mixed = [mix(c, clips[i % len(clips)], snr) for i, c in enumerate(cries)]
            rows.append((f"cry + {name} at {snr} dB", "misses", n - judge(args.detector, mixed), n))

    if args.markdown:
        print(f"| Condition ({args.detector}, {args.level:g} dBFS) | Error | Count |")
        print("| --- | --- | --- |")
        for cond, kind, k, total in rows:
            print(f"| {cond} | {kind} | {k} / {total} |")
    else:
        print(json.dumps([{"condition": c, "error": e, "count": k, "of": t} for c, e, k, t in rows], indent=1))


if __name__ == "__main__":
    main()
