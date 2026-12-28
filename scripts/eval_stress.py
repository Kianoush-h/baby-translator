"""Stress sanity check on the Fauchon pain-rated cries.

The Fauchon set has 20 babies, each recorded during a bath (no pain) and a
vaccination (pain); every cry exists twice, resynthesised at a fundamental of
360 Hz and of 500 Hz, so pitch height is controlled by design and only the
other ingredients can separate the two contexts. 80 adult listeners rated
each stimulus 1 (no pain) to 3 (extreme pain).

Each stimulus is played through the app's pipeline (CLAP detector, 1 s
windows, fresh 30 s history) and the final stress, the acoustic and model
arousal and the ingredients are recorded. Reported: bath vs vaccine means,
the AUC of each number for pain vs no pain, the within-baby win rate, and the
Spearman correlation with the listeners' mean rating.

Usage:
  python -X utf8 scripts/eval_stress.py --out data/eval/stress
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
os.environ.setdefault("BT_THREADS", "2")
from babytranslator.detectors import ClapDetector  # noqa: E402
from babytranslator.pipeline import Pipeline  # noqa: E402

LAB = Path(os.environ.get("BABY_LAB", "C:/Users/ASUS/Desktop/baby-lab"))
ROOT = LAB / "data" / "zenodo_Fauchon_BabyCriesPain" / "extracted" / "Fauchon_BabyCriesIRMpain"
SR = 16000
NUMBERS = ("stress", "acoustic_arousal", "model_arousal", "cry_share", "pitch", "spread", "loud", "voiced", "burst", "cry_prob")


def load(path: Path) -> np.ndarray:
    import soundfile as sf
    from scipy.signal import resample_poly

    audio, sr = sf.read(path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != SR:
        from math import gcd
        g = gcd(SR, sr)
        audio = resample_poly(audio, SR // g, sr // g).astype(np.float32)
    return audio


def ratings() -> dict[tuple[int, str, int], float]:
    by: dict[tuple, list[float]] = defaultdict(list)
    with open(ROOT / "OpenData" / "behavioral_data.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            if r["rating"] not in ("", "NA"):
                by[(int(r["baby_id"]), r["cry_context"], int(r["pitch"]))].append(float(r["rating"]))
    return {k: float(np.mean(v)) for k, v in by.items()}


def run_stimulus(det: ClapDetector, audio: np.ndarray) -> dict:
    pipe = Pipeline(detector=det, sr=SR)
    det._buffer.clear()
    det._buffered = 0
    probs = []
    for i in range(0, len(audio) - SR + 1, SR):
        res = pipe.analyse(audio[i : i + SR])
        probs.append(res.cry_prob)
    est = pipe.stress
    f0 = np.array([f for f in est._f0 if f > 0]) if any(est._f0) else np.array([0.0])
    return {
        "stress": res.stress, "mood": res.mood,
        "cry_share": round(float(np.mean(est._cry)), 3),
        "acoustic_arousal": round(est._acoustic_arousal(), 3),
        "model_arousal": round(float(np.mean(est._model)), 3) if est._model else 0.0,
        "pitch": round(min(1.0, max(0.0, (float(np.median(f0)) - 300.0) / 400.0)), 3),
        "spread": round(min(1.0, float(np.percentile(f0, 75) - np.percentile(f0, 25)) / 250.0), 3) if len(f0) > 1 else 0.0,
        "loud": round(min(1.0, max(0.0, (float(np.mean(est._db)) + 30.0) / 25.0)), 3) if est._db else 0.0,
        "voiced": round(min(1.0, float(np.mean(est._voiced)) / 0.7), 3) if est._voiced else 0.0,
        "burst": round(min(1.0, sum(1 for a, b in zip(list(est._cry)[:-1], list(est._cry)[1:]) if a == 0 and b == 1) / 4.0), 3),
        "cry_prob": round(float(np.mean(probs)), 3),
        "f0_median_hz": round(float(np.median(f0)), 0),
    }


def auc(pos: list[float], neg: list[float]) -> float:
    from sklearn.metrics import roc_auc_score
    y = [1] * len(pos) + [0] * len(neg)
    s = list(pos) + list(neg)
    return float(roc_auc_score(y, s)) if len(set(s)) > 1 else 0.5


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/eval/stress")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cache = out / "fauchon_per_stimulus.json"
    if cache.exists():
        recs = json.loads(cache.read_text(encoding="utf-8"))
    else:
        det = ClapDetector()
        recs = []
        for path in sorted((ROOT / "BabyCries").glob("*.wav")):
            parts = path.stem.split("_")
            if parts[-1] not in ("360", "500"):
                continue   # practice stimuli
            context = "vaccine" if "P" in parts[1:-2] else "bath"
            rec = {"file": path.name, "baby": int(parts[0]), "context": context, "pitch_hz": int(parts[-1])}
            rec.update(run_stimulus(det, load(path)))
            recs.append(rec)
            print(path.name, rec["stress"], rec["mood"], flush=True)
        cache.write_text(json.dumps(recs, indent=1), encoding="utf-8")
    rate = ratings()
    for r in recs:
        r["listener_rating"] = rate.get((r["baby"], r["context"], r["pitch_hz"]))
    pain = [r for r in recs if r["context"] == "vaccine"]
    bath = [r for r in recs if r["context"] == "bath"]
    report = {"n_pain": len(pain), "n_bath": len(bath),
              "detected_as_crying_share": round(float(np.mean([r["cry_share"] for r in recs])), 3),
              "mood_counts": {c: {m: sum(1 for r in recs if r["context"] == c and r["mood"] == m)
                                  for m in ("calm", "fussy", "distressed")} for c in ("bath", "vaccine")},
              "listener_rating_mean": {"bath": round(float(np.mean([r["listener_rating"] for r in bath])), 2),
                                       "vaccine": round(float(np.mean([r["listener_rating"] for r in pain])), 2)},
              "numbers": {}}
    from scipy.stats import spearmanr
    for key in NUMBERS:
        p = [r[key] for r in pain]
        b = [r[key] for r in bath]
        wins = ties = 0
        for r in pain:
            match = [q for q in bath if q["baby"] == r["baby"] and q["pitch_hz"] == r["pitch_hz"]]
            if match:
                wins += r[key] > match[0][key]
                ties += r[key] == match[0][key]
        rho = spearmanr([r[key] for r in recs], [r["listener_rating"] for r in recs]).statistic
        report["numbers"][key] = {"bath_mean": round(float(np.mean(b)), 3), "vaccine_mean": round(float(np.mean(p)), 3),
                                  "auc_pain_vs_bath": round(auc(p, b), 3),
                                  "within_baby_pain_higher": f"{wins}/{len(pain)}" + (f" ({ties} ties)" if ties else ""),
                                  "spearman_vs_listeners": round(float(rho), 3) if rho == rho else None}
    (out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
