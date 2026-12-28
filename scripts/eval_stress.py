"""Stress sanity check on the Fauchon pain-rated cries.

The Fauchon set has 20 babies, each recorded during a bath (no pain) and a
vaccination (pain); every cry exists twice, resynthesised at a fundamental of
360 Hz and of 500 Hz, so pitch height is controlled by design and only the
other ingredients can separate the two contexts. 80 adult listeners rated
each stimulus 1 (no pain) to 3 (extreme pain).

Each stimulus is played through the app's pipeline (CLAP detector, 1 s
windows, fresh 30 s history) and the final stress, the arousal and every
component are recorded. Reported: bath vs vaccine means, the AUC of each
number for pain vs no pain with a 95 percent interval from a bootstrap over
babies, the within-baby win rate, and the Spearman correlation with the
listeners' mean rating. The listeners' rating and the study's own acoustic
descriptors (F0CV, harmonicity, roughness PC1) are reported as references.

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
COMPONENT_KEYS = ("spread", "voiced_rough", "entropy", "am", "rough_prompt", "distress_prompt", "pitch", "loud", "burst", "model")
NUMBERS = ("stress", "arousal") + COMPONENT_KEYS + ("cry_share", "cry_prob", "listener_rating", "ref_F0CV", "ref_harm", "ref_PC1")
CACHE_NAME = "fauchon_per_stimulus_v2.json"   # v2: the six-component arousal of round 2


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


def ratings() -> tuple[dict[tuple[int, str, int], float], dict[tuple[int, str, int], dict[str, float]]]:
    """Listeners' mean rating per stimulus, and the study's own descriptors per stimulus."""
    by: dict[tuple, list[float]] = defaultdict(list)
    refs: dict[tuple, dict[str, float]] = {}
    with open(ROOT / "OpenData" / "behavioral_data.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            key = (int(r["baby_id"]), r["cry_context"], int(r["pitch"]))
            refs[key] = {"ref_F0CV": float(r["F0CV"]), "ref_harm": float(r["harm"]), "ref_PC1": float(r["PC1"])}
            if r["rating"] not in ("", "NA"):
                by[key].append(float(r["rating"]))
    return {k: float(np.mean(v)) for k, v in by.items()}, refs


def run_stimulus(det: ClapDetector, audio: np.ndarray) -> dict:
    pipe = Pipeline(detector=det, sr=SR)
    det._buffer.clear()
    det._buffered = 0
    probs = []
    for i in range(0, len(audio) - SR + 1, SR):
        res = pipe.analyse(audio[i : i + SR])
        probs.append(res.cry_prob)
    est = pipe.stress
    comps = est.components()
    f0 = np.array([f for f in est._f0 if f > 0]) if any(est._f0) else np.array([0.0])
    rec = {
        "stress": res.stress, "mood": res.mood,
        "cry_share": round(float(np.mean(est._cry)), 3),
        "arousal": round(est.arousal(), 3),
        "cry_prob": round(float(np.mean(probs)), 3),
        "f0_median_hz": round(float(np.median(f0)), 0),
    }
    rec.update({k: (round(v, 3) if v is not None else None) for k, v in comps.items()})
    return rec


def auc_ci(pos: list[float], neg: list[float], groups_pos: list[int], groups_neg: list[int],
           n_boot: int = 1000, seed: int = 0) -> tuple[float, float]:
    """95 percent interval of the AUC from a bootstrap over babies (both contexts resampled together)."""
    rng = np.random.default_rng(seed)
    babies = sorted(set(groups_pos) | set(groups_neg))
    pos_by = defaultdict(list)
    neg_by = defaultdict(list)
    for v, g in zip(pos, groups_pos):
        pos_by[g].append(v)
    for v, g in zip(neg, groups_neg):
        neg_by[g].append(v)
    values = []
    for _ in range(n_boot):
        draw = rng.choice(babies, size=len(babies), replace=True)
        p = [v for b in draw for v in pos_by[b]]
        n = [v for b in draw for v in neg_by[b]]
        if p and n:
            values.append(auc(p, n))
    return float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5))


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
    cache = out / CACHE_NAME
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
    rate, refs = ratings()
    for r in recs:
        key = (r["baby"], r["context"], r["pitch_hz"])
        r["listener_rating"] = rate.get(key)
        r.update(refs.get(key, {}))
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
        # a component is None for a stimulus the detector never flagged as crying;
        # such a stimulus is left out of that row and the row says how many remain
        have = [r for r in recs if r.get(key) is not None]
        pain_k = [r for r in have if r["context"] == "vaccine"]
        bath_k = [r for r in have if r["context"] == "bath"]
        if len(pain_k) < 2 or len(bath_k) < 2:
            report["numbers"][key] = None
            continue
        p = [r[key] for r in pain_k]
        b = [r[key] for r in bath_k]
        wins = ties = 0
        for r in pain_k:
            match = [q for q in bath_k if q["baby"] == r["baby"] and q["pitch_hz"] == r["pitch_hz"]]
            if match:
                wins += r[key] > match[0][key]
                ties += r[key] == match[0][key]
        rho = spearmanr([r[key] for r in have], [r["listener_rating"] for r in have]).statistic
        lo, hi = auc_ci(p, b, [r["baby"] for r in pain_k], [r["baby"] for r in bath_k])
        report["numbers"][key] = {"n": len(have), "bath_mean": round(float(np.mean(b)), 3), "vaccine_mean": round(float(np.mean(p)), 3),
                                  "auc_pain_vs_bath": round(auc(p, b), 3), "auc_95": [round(lo, 2), round(hi, 2)],
                                  "within_baby_pain_higher": f"{wins}/{len(pain_k)}" + (f" ({ties} ties)" if ties else ""),
                                  "spearman_vs_listeners": round(float(rho), 3) if rho == rho else None}
    (out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{'number':16s} {'n':>3s} {'bath':>7s} {'pain':>7s} {'AUC':>5s} {'95%':>10s} {'within':>7s} {'rho':>6s}")
    for key, n in report["numbers"].items():
        if n is None:
            print(f"{key:16s} not measured")
            continue
        print(f"{key:16s} {n['n']:3d} {n['bath_mean']:7.3f} {n['vaccine_mean']:7.3f} {n['auc_pain_vs_bath']:5.3f} "
              f"{n['auc_95'][0]:5.2f}-{n['auc_95'][1]:4.2f} {n['within_baby_pain_higher']:>7s} {n['spearman_vs_listeners']:6.3f}")
    print("moods", json.dumps(report["mood_counts"]))


if __name__ == "__main__":
    main()
