"""Supervised cry-detection head on the CLAP embedding, with band-limit augmentation.

Motivation: the zero-shot prompts lose 8 kHz phone recordings (donateacry
recall 0.72, research/detection-eval.md). A logistic head on the shared CLAP
embedding plus the zero-shot cry mass is trained on hoyyu1 folds 1 to 3, with
every training cry also seen band-limited to 4 kHz (16 -> 8 -> 16 kHz) and to
6 kHz (16 -> 12 -> 16 kHz). C and the threshold come from leave-one-fold-out
over folds 1 to 3 only. Evaluation sets are never tuned on: hoyyu1 folds 4
and 5, ESC-50 and donateacry (cached by scripts/eval_detector.py).

Ship rule (decided here, printed and stored in metrics.json): donateacry
recall at least 0.80, hoyyu1 false positives at most 3 percent per source,
ESC-50 false positives at most 2 percent. The head is written to --out either
way; the detector loads it only when metrics.json says "ships": true.

Superseded in round 2 by scripts/detector_round2.py, which adds FSD50K animal
and outdoor negatives and is what builds the shipped head; a bundle written
here is not loaded by the detector (its features key differs), so the round-1
numbers in research/detection-eval.md can still be reproduced without
changing the app.

Usage (after eval_detector.py clips and external have filled data/eval/detector):
  python -X utf8 scripts/train_detector_head.py --cache data/eval/detector --out models/detector
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("BT_THREADS", "2")
from babytranslator.detectors import ClapDetector, SILENCE_DB  # noqa: E402
from eval_detector import HOYYU, SR, SOURCES, load_clip, table_at  # noqa: E402

TUNE_FOLDS = (1, 2, 3)
EVAL_FOLDS = (4, 5)
BAND_LIMITS = (8000, 12000)   # intermediate rates: 4 kHz and 6 kHz cut-offs
SHIP_RULE = {"donateacry_recall_min": 0.80, "hoyyu1_fp_max": 0.03, "esc50_fp_max": 0.02}


def band_limit(audio: np.ndarray, rate: int) -> np.ndarray:
    from math import gcd

    from scipy.signal import resample_poly

    g = gcd(SR, rate)
    down = resample_poly(audio, rate // g, SR // g)
    return resample_poly(down, SR // g, rate // g).astype(np.float32)[: len(audio)]


def augmented_positives(args: argparse.Namespace, det: ClapDetector, clips: dict) -> dict:
    """Embeddings of the tune-fold cries after band limiting, cached once."""
    cache = Path(args.cache) / "clips_400_0_bandlimited.npz"
    if cache.exists():
        d = np.load(cache)
        return {k: d[k] for k in d.files}
    keep = (clips["label"] == 1) & np.isin(clips["fold"], TUNE_FOLDS)
    xs, folds, rates = [], [], []
    wavs = clips["wav"][keep]
    for i, (wav, fold) in enumerate(zip(wavs, clips["fold"][keep])):
        audio = load_clip(HOYYU / "extracted" / "positive" / str(wav))[: 5 * SR]
        for rate in BAND_LIMITS:
            xs.append(det.embed(band_limit(audio, rate), SR))
            folds.append(int(fold))
            rates.append(rate)
        if i % 50 == 0:
            print(f"band-limited cries: {i}/{len(wavs)}", flush=True)
    data = {"x": np.stack(xs), "fold": np.array(folds), "rate": np.array(rates)}
    np.savez(cache, **data)
    return data


def features(det: ClapDetector, x: np.ndarray) -> np.ndarray:
    """Embedding plus the zero-shot cry mass as one extra column."""
    mass = np.array([det.score(e)[0] for e in x], dtype=np.float32)
    return np.hstack([x, mass[:, None]])


def fit_head(x: np.ndarray, y: np.ndarray, C: float):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, C=C, class_weight="balanced")).fit(x, y)


def best_f1_threshold(y: np.ndarray, p: np.ndarray) -> tuple[float, float]:
    best = (0.0, 0.5)
    for t in np.unique(np.round(p, 3)):
        pred = p >= t
        tp = int((pred & (y == 1)).sum())
        f1 = 2 * tp / max(1, 2 * tp + int((pred & (y == 0)).sum()) + int((~pred & (y == 1)).sum()))
        best = max(best, (f1, float(t)))
    return best


def main() -> None:
    from sklearn.metrics import roc_auc_score
    import joblib

    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="data/eval/detector")
    ap.add_argument("--out", default="models/detector")
    args = ap.parse_args()
    det = ClapDetector()
    clips = dict(np.load(Path(args.cache) / "clips_400_0.npz"))
    external = dict(np.load(Path(args.cache) / "external_0.npz"))
    aug = augmented_positives(args, det, clips)

    tune = np.isin(clips["fold"], TUNE_FOLDS)
    x_tune = np.vstack([features(det, clips["x"][tune]), features(det, aug["x"])])
    y_tune = np.concatenate([clips["label"][tune], np.ones(len(aug["x"]), dtype=int)])
    f_tune = np.concatenate([clips["fold"][tune], aug["fold"]])

    # leave-one-fold-out on folds 1 to 3 for C and the threshold
    cv = {}
    for C in (0.01, 0.03, 0.1, 0.3):
        p = np.zeros(len(y_tune))
        for fold in TUNE_FOLDS:
            m = f_tune == fold
            p[m] = fit_head(x_tune[~m], y_tune[~m], C).predict_proba(x_tune[m])[:, 1]
        f1, t = best_f1_threshold(y_tune, p)
        cv[C] = {"auc": round(float(roc_auc_score(y_tune, p)), 4), "f1": round(f1, 4), "threshold": round(t, 3)}
        print(f"C={C}: leave-one-fold-out auc {cv[C]['auc']} f1 {cv[C]['f1']} threshold {cv[C]['threshold']}")
    C = max(cv, key=lambda c: (cv[c]["f1"], cv[c]["auc"]))
    threshold = cv[C]["threshold"]
    head = fit_head(x_tune, y_tune, C)

    # evaluation, nothing tuned here
    def gated_probs(x, level):
        p = head.predict_proba(features(det, x))[:, 1]
        return np.where(level < SILENCE_DB, 0.0, p)

    held = np.isin(clips["fold"], EVAL_FOLDS)
    p_h = gated_probs(clips["x"][held], clips["level"][held])
    y_h, s_h = clips["label"][held], clips["source"][held]
    p_e = gated_probs(external["x"], external["level"])
    y_e, s_e = external["label"], external["source"]
    hoyyu = table_at(y_h, p_h, s_h, threshold)
    ext = table_at(y_e, p_e, s_e, threshold)
    esc_neg = np.array([str(s).startswith("ESC-50:") for s in s_e])
    donate = s_e == "cry: donateacry (8 kHz)"
    summary = {
        "donateacry_recall": round(float((p_e[donate] >= threshold).mean()), 3),
        "esc50_cry_recall": round(float((p_e[s_e == "cry: ESC-50"] >= threshold).mean()), 3),
        "esc50_false_positive_rate": round(float((p_e[esc_neg] >= threshold).mean()), 3),
        "hoyyu1_false_positive_rate_max": max(v.get("false_positive_rate", 0.0) for v in hoyyu.values() if isinstance(v, dict)),
    }
    ships = (summary["donateacry_recall"] >= SHIP_RULE["donateacry_recall_min"]
             and summary["hoyyu1_false_positive_rate_max"] <= SHIP_RULE["hoyyu1_fp_max"]
             and summary["esc50_false_positive_rate"] <= SHIP_RULE["esc50_fp_max"])
    metrics = {
        "ships": bool(ships), "ship_rule": SHIP_RULE, "C": C, "threshold": threshold,
        "train": {"clips": int(tune.sum()), "band_limited_cries": int(len(aug["x"])), "folds": TUNE_FOLDS,
                  "leave_one_fold_out": cv},
        "hoyyu1_folds_4_5": {"auc": round(float(roc_auc_score(y_h, p_h)), 4), **hoyyu},
        "external": {"auc": round(float(roc_auc_score(y_e, p_e)), 4), **ext},
        "summary": summary,
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    joblib.dump({"head": head, "threshold": threshold, "features": "clap_embedding + zero_shot_cry_mass"}, out / "head.joblib")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps({"ships": ships, "C": C, "threshold": threshold, **summary,
                      "hoyyu1_auc": metrics["hoyyu1_folds_4_5"]["auc"], "external_auc": metrics["external"]["auc"]}, indent=2))
    for name, table in (("hoyyu1 folds 4-5", hoyyu), ("external", ext)):
        print(name)
        for k, v in table.items():
            print("  ", k, v)


if __name__ == "__main__":
    main()
