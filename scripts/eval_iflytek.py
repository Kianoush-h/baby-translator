"""Is any need audible in the iFLYTEK six-class cry set?

CLAP audio embeddings (the detector's own vector) on the loudest 5 s of each
labelled training clip, up to --per-class clips per class, then a balanced
logistic regression in stratified 5-fold cross-validation. Reports balanced
accuracy, macro-F1, per-class F1 and the confusion matrix, next to a
shuffled-label control so chance is measured rather than assumed.

The set has no baby identity, so clips from one recording session may land in
both train and test folds; the numbers are therefore an upper bound.

Usage:
  python -X utf8 scripts/eval_iflytek.py --per-class 200 --out data/eval/iflytek
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from train_reason import Encoder  # noqa: E402

LAB = Path(os.environ.get("BABY_LAB", "C:/Users/ASUS/Desktop/baby-lab"))
ROOT = LAB / "data" / "hf_pjr_Baby-Cry-Classification-Baidu" / "extracted" / "train"
CLASSES = ("awake", "diaper", "hug", "hungry", "sleepy", "uncomfortable")
SR = 16000
WINDOW_S = 5


def loudest_window(audio: np.ndarray) -> np.ndarray:
    n = WINDOW_S * SR
    if len(audio) <= n:
        return np.pad(audio, (0, n - len(audio)))
    best, best_e = 0, -1.0
    for start in range(0, len(audio) - n + 1, SR):
        e = float(np.mean(audio[start : start + n] ** 2))
        if e > best_e:
            best, best_e = start, e
    return audio[best : best + n]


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


def embed_all(args: argparse.Namespace) -> dict:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cache = out / f"clap_{args.per_class}_{args.seed}.npz"
    if cache.exists():
        d = np.load(cache)
        return {"x": d["x"], "y": d["y"], "names": d["names"]}
    rng = random.Random(args.seed)
    encode = Encoder("laion/clap-htsat-unfused", threads=args.threads)
    xs, ys, names = [], [], []
    for ci, cls in enumerate(CLASSES):
        files = sorted((ROOT / cls).glob("*.wav"))
        rng.shuffle(files)
        for i, f in enumerate(files[: args.per_class]):
            xs.append(encode(loudest_window(load(f))))
            ys.append(ci)
            names.append(f.name)
            if i % 50 == 0:
                print(f"{cls}: {i}/{min(len(files), args.per_class)}", flush=True)
    data = {"x": np.stack(xs), "y": np.array(ys), "names": np.array(names)}
    np.savez(cache, **data)
    return data


def cross_validate(x: np.ndarray, y: np.ndarray, seed: int) -> dict:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import balanced_accuracy_score, confusion_matrix, f1_score
    from sklearn.model_selection import StratifiedKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    pred = np.zeros_like(y)
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=seed).split(x, y):
        clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, C=0.5, class_weight="balanced"))
        clf.fit(x[tr], y[tr])
        pred[te] = clf.predict(x[te])
    per_class = f1_score(y, pred, average=None, labels=list(range(len(CLASSES))))
    return {"balanced_accuracy": round(float(balanced_accuracy_score(y, pred)), 3),
            "macro_f1": round(float(f1_score(y, pred, average="macro")), 3),
            "per_class_f1": {c: round(float(v), 3) for c, v in zip(CLASSES, per_class)},
            "confusion": confusion_matrix(y, pred, labels=list(range(len(CLASSES)))).tolist()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-class", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--out", default="data/eval/iflytek")
    args = ap.parse_args()
    data = embed_all(args)
    x, y = data["x"], data["y"]
    rng = np.random.default_rng(args.seed)
    report = {"classes": CLASSES, "n": int(len(y)),
              "per_class_n": {c: int((y == i).sum()) for i, c in enumerate(CLASSES)},
              "chance_balanced_accuracy": round(1 / len(CLASSES), 3),
              "clap_logistic": cross_validate(x, y, args.seed),
              "shuffled_labels_control": cross_validate(x, rng.permutation(y), args.seed)}
    Path(args.out, "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
