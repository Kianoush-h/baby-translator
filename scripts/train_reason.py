"""Train the cry reason classifier on EnesBabyCries1 windows plus context features.

Two stages, both resumable:
1. embed: run a pretrained audio encoder over the 3 s windows and cache one
   mean-pooled embedding per window (npz per split).
2. fit: train a logistic-regression or small MLP head on [embedding, context
   features] with class weights, evaluate on the baby-disjoint val and test
   splits, save the head and the metrics.

Context features here are age (known) and the other fields as unknown, which is
all the corpus provides; parent confirmations add the rest later.

Usage:
  python scripts/train_reason.py embed --windows data/manifests/enes_windows_3s.csv \
      --bouts <bouts-dir> --encoder MIT/ast-finetuned-audioset-10-10-0.4593 \
      --out data/embeddings/ast --max-per-class 1500
  python scripts/train_reason.py fit --embeddings data/embeddings/ast --out models/reason
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
from babytranslator.context import FEATURE_NAMES, Context  # noqa: E402

LABELS = ("hunger", "discomfort", "loneliness")   # classes with enough data
TO_APP = {"hunger": "hungry", "discomfort": "discomfort", "loneliness": "lonely"}
TARGET_SR = 16000


def load_windows(path: str, max_per_class: int | None, seed: int) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    by_split: dict[str, list[dict]] = defaultdict(list)
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["cause"] in LABELS:
                by_split[row["split"]].append(row)
    if max_per_class:
        for split, rows in by_split.items():
            per_class: dict[str, list[dict]] = defaultdict(list)
            for r in rows:
                per_class[r["cause"]].append(r)
            kept = []
            for cls_rows in per_class.values():
                rng.shuffle(cls_rows)
                kept.extend(cls_rows[:max_per_class])
            by_split[split] = kept
    return by_split


def read_window(bouts: Path, row: dict, cache: dict) -> np.ndarray:
    import soundfile as sf
    from scipy.signal import resample_poly

    if row["file"] not in cache:
        audio, sr = sf.read(bouts / row["file"], dtype="float32")
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        if sr != TARGET_SR:
            audio = resample_poly(audio, TARGET_SR, sr).astype(np.float32)
        cache.clear()
        cache[row["file"]] = audio
    audio = cache[row["file"]]
    start, end = int(float(row["start"]) * TARGET_SR), int(float(row["end"]) * TARGET_SR)
    return audio[start:end]


def context_for(row: dict) -> np.ndarray:
    """Age is the only context field the corpus provides; the rest stay unknown."""
    age = row.get("age_months")
    return Context(age_months=float(age) if age not in (None, "") else None).features()


class Encoder:
    """Pretrained audio encoder: 16 kHz mono audio in, one pooled embedding out.

    CLAP encoders (name contains "clap") are fed at 48 kHz and return the
    512-value audio projection, the same vector the app's detector exposes as
    `last_embedding`. Other encoders return the mean of the last hidden state.
    """

    def __init__(self, encoder: str, threads: int = 2):
        import torch
        from transformers import AutoFeatureExtractor, AutoModel, ClapModel, ClapProcessor

        torch.set_num_threads(max(1, threads))
        self.name = encoder
        self.is_clap = "clap" in encoder.lower()
        if self.is_clap:
            self.processor = ClapProcessor.from_pretrained(encoder)
            self.model = ClapModel.from_pretrained(encoder).eval()
        else:
            self.extractor = AutoFeatureExtractor.from_pretrained(encoder)
            self.model = AutoModel.from_pretrained(encoder).eval()

    def __call__(self, audio: np.ndarray) -> np.ndarray:
        import torch

        with torch.no_grad():
            if self.is_clap:
                from scipy.signal import resample_poly
                audio = resample_poly(audio, 3, 1).astype(np.float32)   # CLAP expects 48 kHz
                inputs = self.processor(audio=audio, sampling_rate=48000, return_tensors="pt")
                out = self.model.get_audio_features(**inputs)
                out = getattr(out, "pooler_output", None) if hasattr(out, "pooler_output") else out
                return out.squeeze(0).numpy()
            inputs = self.extractor(audio, sampling_rate=TARGET_SR, return_tensors="pt")
            return self.model(**inputs).last_hidden_state.mean(dim=1).squeeze(0).numpy()


def embed(args: argparse.Namespace) -> None:
    encode = Encoder(args.encoder, args.threads)
    ages = {r["file"]: r["age_months"] for r in csv.DictReader(open(args.bouts_manifest, encoding="utf-8"))}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for split, rows in load_windows(args.windows, args.max_per_class, args.seed).items():
        target = out / f"{split}.npz"
        if target.exists():
            print(f"{split}: cached")
            continue
        feats, ctxs, labels, babies = [], [], [], []
        cache: dict = {}
        rows.sort(key=lambda r: r["file"])
        for i, row in enumerate(rows):
            audio = read_window(Path(args.bouts), row, cache)
            feats.append(encode(audio))
            row["age_months"] = ages.get(row["file"], "")
            ctxs.append(context_for(row))
            labels.append(LABELS.index(row["cause"]))
            babies.append(row["baby"])
            if i % 200 == 0:
                print(f"{split}: {i}/{len(rows)}", flush=True)
        np.savez(target, x=np.stack(feats), c=np.stack(ctxs), y=np.array(labels), baby=np.array(babies))
        print(f"{split}: {len(rows)} windows -> {target}")


def fit(args: argparse.Namespace) -> None:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import balanced_accuracy_score, confusion_matrix, f1_score
    from sklearn.preprocessing import StandardScaler
    import joblib

    data = {s: np.load(Path(args.embeddings) / f"{s}.npz") for s in ("train", "val", "test")}
    def xy(d):
        return np.hstack([d["x"], d["c"]]), d["y"]
    x_tr, y_tr = xy(data["train"])
    scaler = StandardScaler().fit(x_tr)
    clf = LogisticRegression(max_iter=2000, C=args.C, class_weight="balanced")
    clf.fit(scaler.transform(x_tr), y_tr)
    metrics = {}
    for split in ("val", "test"):
        x, y = xy(data[split])
        pred = clf.predict(scaler.transform(x))
        metrics[split] = {
            "balanced_accuracy": round(float(balanced_accuracy_score(y, pred)), 3),
            "macro_f1": round(float(f1_score(y, pred, average="macro")), 3),
            "confusion": confusion_matrix(y, pred, labels=list(range(len(LABELS)))).tolist(),
            "n": int(len(y)),
        }
    chance = round(1 / len(LABELS), 3)
    print(json.dumps({"labels": LABELS, "chance_balanced_accuracy": chance, **metrics}, indent=2))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    joblib.dump({"scaler": scaler, "clf": clf, "labels": [TO_APP[l] for l in LABELS],
                 "context_features": FEATURE_NAMES, "encoder": args.encoder}, out / "reason_head.joblib")
    (out / "metrics.json").write_text(json.dumps({"labels": LABELS, **metrics}, indent=2), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("embed")
    e.add_argument("--windows", required=True)
    e.add_argument("--bouts", required=True)
    e.add_argument("--bouts-manifest", default="data/manifests/enes_bouts.csv")
    e.add_argument("--encoder", default="MIT/ast-finetuned-audioset-10-10-0.4593")
    e.add_argument("--out", required=True)
    e.add_argument("--max-per-class", type=int, default=None)
    e.add_argument("--seed", type=int, default=7)
    e.add_argument("--threads", type=int, default=4)
    f = sub.add_parser("fit")
    f.add_argument("--embeddings", required=True)
    f.add_argument("--out", required=True)
    f.add_argument("--encoder", default="")
    f.add_argument("--C", type=float, default=0.5)
    args = ap.parse_args()
    embed(args) if args.cmd == "embed" else fit(args)


if __name__ == "__main__":
    main()
