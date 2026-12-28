"""Evaluate the CLAP cry detector on the hoyyu1 cry-vs-not-cry set.

Three measurements, all the way the app hears audio (16 kHz mono, 1 s windows,
rolling 5 s CLAP window):

1. clips: a stratified subsample of 5 s clips (positives across CryCeleb,
   EnesBabyCries1 and iFLYTEK; negatives across speech, household noise,
   human non-speech, cat and silence). Each clip is scored once as a full
   5 s window, which is what the detector sees after five seconds of that
   sound. Reports AUC, and precision / recall per source at the current
   threshold and at the best-F1 threshold.
2. stream: clips of one class are concatenated into 15 s segments that
   alternate cry / not cry; the pipeline runs second by second with and
   without the 3-window smoothing. Reports accuracy on the windows that lie
   fully inside one segment, and the detection / release delay at the
   boundaries.
3. prompts: with the clip embeddings cached, score alternative prompt sets
   and a supervised logistic head without touching the audio again. Choices
   are made on hoyyu1 folds 1 to 3 and reported on folds 4 and 5.
4. external: the same variants on sets nothing was tuned on, ESC-50 (40
   cries, 240 negatives with the confusable classes forced in) and 120
   donateacry cries.

Clip embeddings are cached in --out so a re-run only recomputes the summary.

Usage:
  python -X utf8 scripts/eval_detector.py clips --per-source 400 --out data/eval/detector
  python -X utf8 scripts/eval_detector.py stream --segments 20 --out data/eval/detector
  python -X utf8 scripts/eval_detector.py prompts --per-source 400 --out data/eval/detector
  python -X utf8 scripts/eval_detector.py external --out data/eval/detector
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
os.environ.setdefault("BT_THREADS", "2")
from babytranslator.detectors import LEVELS, OTHER_PROMPTS, SILENCE_DB, ClapDetector, level_normalise  # noqa: E402
from babytranslator.features import extract, rms_db  # noqa: E402

LAB = Path(os.environ.get("BABY_LAB", "C:/Users/ASUS/Desktop/baby-lab"))
HOYYU = LAB / "data" / "hf_hoyyu1_infant-cry-detection"
SR = 16000
SOURCES = {"cryceleb": "cry: CryCeleb", "EnesBabyCries": "cry: EnesBabyCries1", "xunfei": "cry: iFLYTEK",
           "vox": "speech", "domestic": "household noise", "non": "human non-speech",
           "meow": "cat", "silence": "silence"}


def load_clip(path: Path) -> np.ndarray:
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


def sample_clips(per_source: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows = list(csv.DictReader(open(HOYYU / "metadata" / "all28479.csv", encoding="utf-8")))
    by_source: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_source[r["subclass"]].append(r)
    picked = []
    for source, items in sorted(by_source.items()):
        rng.shuffle(items)
        n = per_source if items[0]["class_string"] == "positive" else int(round(per_source * 3 / 5))
        picked.extend(items[:n])
    return picked


def score_windows(det: ClapDetector, audio: np.ndarray) -> list[float]:
    """Feed one-second windows and return the detector's probability after each."""
    det._buffer.clear()
    det._buffered = 0
    out = []
    for i in range(0, len(audio) - SR + 1, SR):
        w = audio[i : i + SR]
        out.append(det.cry_probability(w, SR, extract(w, SR)))
    return out


def embed_clips(args: argparse.Namespace, det: ClapDetector) -> dict:
    """CLAP embedding of every sampled clip, cached as one npz."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cache = out / f"clips_{args.per_source}_{args.seed}{suffix(args)}.npz"
    if cache.exists():
        d = np.load(cache)
        return {k: d[k] for k in d.files}
    rows = sample_clips(args.per_source, args.seed)
    if args.folds:
        rows = [r for r in rows if int(r["fold"]) in args.folds]
    xs, levels = [], []
    for i, r in enumerate(rows):
        folder = "positive" if r["class_string"] == "positive" else "negative"
        audio = load_clip(HOYYU / "extracted" / folder / r["wav"])[: 5 * SR]
        xs.append(det.embed(level_normalise(audio, args.target_db), SR))
        levels.append(rms_db(audio))
        if i % 100 == 0:
            print(f"{i}/{len(rows)}", flush=True)
    data = {"x": np.stack(xs), "level": np.array(levels), "wav": np.array([r["wav"] for r in rows]),
            "source": np.array([r["subclass"] for r in rows]),
            "label": np.array([int(r["class_string"] == "positive") for r in rows]),
            "fold": np.array([int(r["fold"]) for r in rows])}
    np.savez(cache, **data)
    return data


def suffix(args: argparse.Namespace) -> str:
    """Cache name suffix for the optional level normalisation and fold filter."""
    s = ""
    if getattr(args, "target_db", None) is not None:
        s += f"_n{int(abs(args.target_db))}"
    if getattr(args, "folds", None):
        s += "_f" + "".join(str(f) for f in args.folds)
    return s


def gated(p: np.ndarray, level: np.ndarray) -> np.ndarray:
    """The detector's silence gate: windows under SILENCE_DB score zero."""
    return np.where(level < SILENCE_DB, 0.0, p)


def clips(args: argparse.Namespace) -> None:
    det = ClapDetector()
    data = embed_clips(args, det)
    p = gated(np.array([det.score(x)[0] for x in data["x"]]), data["level"])
    summary = summarise(data["label"], p, data["source"], args.threshold)
    summary["silence_gate_db"] = SILENCE_DB
    summary["target_db"] = args.target_db
    summary["folds"] = args.folds
    summary["cries_under_gate"] = int(((data["level"] < SILENCE_DB) & (data["label"] == 1)).sum())
    Path(args.out, f"clips_summary{suffix(args)}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


def summarise(y, p, src, threshold) -> dict:
    from sklearn.metrics import roc_auc_score

    f1s = [(f1_at(y, p, t), t) for t in np.unique(np.round(p, 3))]
    best_f1, best_t = max(f1s)
    summary = {"n_pos": int(y.sum()), "n_neg": int((1 - y).sum()),
               "auc": round(float(roc_auc_score(y, p)), 4),
               "best_f1": round(float(best_f1), 4), "best_threshold": round(float(best_t), 3),
               "thresholds": {}}
    for t in sorted({0.5, threshold, round(float(best_t), 3)}):
        summary["thresholds"][str(t)] = table_at(y, p, src, t)
    summary["neg_quantiles"] = {SOURCES.get(s, s): {q: round(float(np.quantile(p[(src == s)], q / 100)), 3)
                                                     for q in (50, 90, 99, 100)}
                                for s in sorted(set(src[y == 0]))}
    summary["pos_quantiles"] = {SOURCES.get(s, s): {q: round(float(np.quantile(p[(src == s)], q / 100)), 3)
                                                     for q in (0, 1, 10, 50)}
                                for s in sorted(set(src[y == 1]))}
    return summary

ORIGINAL_LEVELS = (
    (0.3, ("a baby fussing and whimpering", "a baby whining softly")),
    (0.65, ("a baby crying", "an infant crying loudly")),
    (1.0, ("a baby screaming and crying", "a baby screaming hysterically")),
)
ORIGINAL_OTHER = OTHER_PROMPTS[:18]   # the set shipped before this evaluation
PROMPT_SETS = {
    "original": (ORIGINAL_LEVELS, ORIGINAL_OTHER),
    "original_cries_more_negatives": (ORIGINAL_LEVELS, OTHER_PROMPTS),
    "infant_wording_more_negatives": (LEVELS, OTHER_PROMPTS),   # the shipped set
}
TUNE_FOLDS = (1, 2, 3)


def prompts(args: argparse.Namespace) -> None:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.preprocessing import StandardScaler

    det = ClapDetector()
    data = embed_clips(args, det)
    x, y, src, fold, level = data["x"], data["label"], data["source"], data["fold"], data["level"]
    tune = np.isin(fold, TUNE_FOLDS)
    held = ~tune
    report = {"tune_folds": TUNE_FOLDS, "n_tune": int(tune.sum()), "n_held": int(held.sum()), "variants": {}}

    def evaluate(name: str, p: np.ndarray, extra: dict | None = None) -> None:
        f1s = [(f1_at(y[tune], p[tune], t), t) for t in np.unique(np.round(p[tune], 3))]
        _, t = max(f1s)
        t = round(float(t), 3)
        rec = {"threshold_from_tune": t,
               "tune": {"auc": round(float(roc_auc_score(y[tune], p[tune])), 4), "f1": round(f1_at(y[tune], p[tune], t), 3)},
               "held_out": {"auc": round(float(roc_auc_score(y[held], p[held])), 4), "f1": round(f1_at(y[held], p[held], t), 3),
                            **table_at(y[held], p[held], src[held], t)}}
        if extra:
            rec.update(extra)
        report["variants"][name] = rec
        print(name, json.dumps({"t": t, "tune_auc": rec["tune"]["auc"], "held_auc": rec["held_out"]["auc"], "held_f1": rec["held_out"]["f1"]}))

    for name, (levels, other) in PROMPT_SETS.items():
        cry = tuple(pr for _, prs in levels for pr in prs)
        text = det.text_embeddings(cry + other)
        p = gated(np.array([det.score(e, text, levels)[0] for e in x]), level)
        evaluate(name, p, {"n_prompts": len(cry) + len(other)})
    # supervised head on the same embeddings, trained on the tune folds only
    scaler = StandardScaler().fit(x[tune])
    clf = LogisticRegression(max_iter=3000, C=args.C, class_weight="balanced").fit(scaler.transform(x[tune]), y[tune])
    p_head = gated(clf.predict_proba(scaler.transform(x))[:, 1], level)
    evaluate("logistic_head", p_head, {"C": args.C})
    p_cur = gated(np.array([det.score(e)[0] for e in x]), level)
    evaluate("mean_of_shipped_prompts_and_head", 0.5 * (p_cur + p_head))
    Path(args.out, "prompts_summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    import joblib
    joblib.dump({"scaler": scaler, "clf": clf}, Path(args.out, "logistic_head_tune_folds.joblib"))


ESC = LAB / "data" / "ESC-50" / "ESC-50-master"
DONATE = LAB / "data" / "donateacry-corpus" / "donateacry_corpus_cleaned_and_updated_data"
HARD = ("laughing", "dog", "cat", "siren", "sneezing", "coughing", "snoring", "breathing", "crow", "rooster")


def external(args: argparse.Namespace) -> None:
    """Sets the prompts and head never saw: ESC-50 and donateacry, as in research/models.md."""
    from sklearn.metrics import roc_auc_score

    det = ClapDetector()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cache = out / f"external_{args.seed}{suffix(args)}.npz"
    if cache.exists():
        d = np.load(cache)
        data = {k: d[k] for k in d.files}
    else:
        rng = random.Random(args.seed)
        rows = list(csv.DictReader(open(ESC / "meta" / "esc50.csv", encoding="utf-8")))
        pos = [(ESC / "audio" / r["filename"], "cry: ESC-50") for r in rows if r["category"] == "crying_baby"]
        hard = [r for r in rows if r["category"] in HARD]
        rest = [r for r in rows if r["category"] not in HARD and r["category"] != "crying_baby"]
        rng.shuffle(hard)
        rng.shuffle(rest)
        neg = [(ESC / "audio" / r["filename"], f"ESC-50: {r['category']}") for r in hard[:120] + rest[:120]]
        donate = sorted(DONATE.glob("*/*.wav"))
        rng.shuffle(donate)
        pos += [(f, "cry: donateacry (8 kHz)") for f in donate[:120]]
        xs, labels, sources, names, levels = [], [], [], [], []
        for i, (path, source) in enumerate(pos + neg):
            audio = load_clip(path)
            n = 5 * SR
            audio = audio[:n] if len(audio) >= n else np.pad(audio, (0, n - len(audio)))
            xs.append(det.embed(level_normalise(audio, args.target_db), SR))
            levels.append(rms_db(audio))
            labels.append(int(source.startswith("cry")))
            sources.append(source)
            names.append(path.name)
            if i % 50 == 0:
                print(f"{i}/{len(pos) + len(neg)}", flush=True)
        data = {"x": np.stack(xs), "level": np.array(levels), "label": np.array(labels),
                "source": np.array(sources), "wav": np.array(names)}
        np.savez(cache, **data)
    x, y, src, level = data["x"], data["label"], data["source"], data["level"]
    report = {"n_pos": int(y.sum()), "n_neg": int((1 - y).sum()), "variants": {}}
    scorers = {name: (lambda e, lv=levels, tx=det.text_embeddings(tuple(pr for _, prs in levels for pr in prs) + other): det.score(e, tx, lv)[0])
               for name, (levels, other) in PROMPT_SETS.items()}
    head_path = out / "logistic_head_tune_folds.joblib"
    if head_path.exists():
        import joblib
        head = joblib.load(head_path)
        p_head = gated(head["clf"].predict_proba(head["scaler"].transform(x))[:, 1], level)
    for name, score in scorers.items():
        p = gated(np.array([score(e) for e in x]), level)
        report["variants"][name] = {"auc": round(float(roc_auc_score(y, p)), 4), **table_at(y, p, src, args.threshold)}
    if head_path.exists():
        report["variants"]["logistic_head"] = {"auc": round(float(roc_auc_score(y, p_head)), 4), **table_at(y, p_head, src, 0.5)}
    report["target_db"] = args.target_db
    (out / f"external_summary{suffix(args)}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, v in report["variants"].items():
        print(name, "auc", v["auc"], "overall", v["overall"])


def f1_at(y, p, t) -> float:
    pred = p >= t
    tp = int((pred & (y == 1)).sum())
    fp = int((pred & (y == 0)).sum())
    fn = int((~pred & (y == 1)).sum())
    return 2 * tp / max(1, 2 * tp + fp + fn)


def table_at(y, p, src, t) -> dict:
    pred = p >= t
    tp_all = int((pred & (y == 1)).sum())
    rows = {"overall": {"precision": round(tp_all / max(1, int(pred.sum())), 3),
                        "recall": round(tp_all / max(1, int(y.sum())), 3),
                        "f1": round(f1_at(y, p, t), 3)}}
    for s in sorted(set(src)):
        m = src == s
        if y[m][0] == 1:
            rows[SOURCES.get(s, s)] = {"n": int(m.sum()), "recall": round(float(pred[m].mean()), 3)}
        else:
            fp = int(pred[m].sum())
            rows[SOURCES.get(s, s)] = {"n": int(m.sum()), "false_positive_rate": round(fp / m.sum(), 3),
                                       "precision_vs_all_cries": round(tp_all / max(1, tp_all + fp), 3)}
    return rows


def stream(args: argparse.Namespace) -> None:
    from babytranslator.pipeline import Pipeline

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed + 1)
    rows = list(csv.DictReader(open(HOYYU / "metadata" / "all28479.csv", encoding="utf-8")))
    pos = [r for r in rows if r["class_string"] == "positive"]
    neg = [r for r in rows if r["class_string"] == "negative" and r["subclass"] != "silence"]
    rng.shuffle(pos)
    rng.shuffle(neg)
    segments = []
    for k in range(args.segments):
        for label, pool in ((1, pos), (0, neg)):
            picks = pool[3 * k : 3 * k + 3]
            folder = "positive" if label else "negative"
            audio = np.concatenate([load_clip(HOYYU / "extracted" / folder / r["wav"])[: 5 * SR] for r in picks])
            segments.append((label, audio, [r["subclass"] for r in picks]))
    det = ClapDetector(threshold=args.threshold)
    raw_pipe = Pipeline(detector=det, sr=SR, smooth=1)
    per_second = []   # (label, position in segment, raw prob, smoothed prob)
    smooth_probs = []
    for label, audio, _ in segments:
        for i in range(0, len(audio) - SR + 1, SR):
            res = raw_pipe.analyse(audio[i : i + SR])
            smooth_probs.append(res.cry_prob)
            smoothed = float(np.mean(smooth_probs[-3:]))
            per_second.append((label, i // SR, res.cry_prob, smoothed))
    report = {"segments": len(segments), "seconds": len(per_second), "threshold": args.threshold}
    for name, col in (("raw", 2), ("smoothed_3", 3)):
        inside = [(x[0], x[col]) for x in per_second if x[1] >= 4]   # 5 s window fully inside the segment
        y = np.array([l for l, _ in inside])
        pred = np.array([v >= args.threshold for _, v in inside])
        report[name] = {"windows_inside": int(len(y)),
                        "recall": round(float(pred[y == 1].mean()), 3),
                        "false_positive_rate": round(float(pred[y == 0].mean()), 3),
                        "detect_delay_s": delays(per_second, col, args.threshold, 1),
                        "release_delay_s": delays(per_second, col, args.threshold, 0),
                        "flips_per_minute": round(60 * int((np.diff(np.array([x[col] >= args.threshold for x in per_second]).astype(int)) != 0).sum()) / len(per_second), 2)}
    (out / "stream_summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


def delays(per_second, col, t, label) -> dict:
    """Seconds from the start of a segment of `label` until the decision matches it."""
    ds = []
    for i, x in enumerate(per_second):
        if x[1] != 0 or x[0] != label:
            continue
        for j in range(i, min(i + 15, len(per_second))):
            if (per_second[j][col] >= t) == bool(label):
                ds.append(j - i + 1)
                break
        else:
            ds.append(None)
    hit = [d for d in ds if d is not None]
    return {"median": float(np.median(hit)) if hit else None, "max": max(hit) if hit else None,
            "never": len(ds) - len(hit)}


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("clips")
    c.add_argument("--per-source", type=int, default=400, help="positives per cry source; negatives scaled to match")
    c.add_argument("--seed", type=int, default=0)
    c.add_argument("--threshold", type=float, default=ClapDetector().threshold)
    c.add_argument("--out", default="data/eval/detector")
    c.add_argument("--target-db", type=float, default=None, help="scale windows above the gate to this RMS before CLAP")
    c.add_argument("--folds", type=lambda v: tuple(int(x) for x in v.split(",")), default=None,
                   help="keep only these hoyyu1 folds of the sample, e.g. 4,5")
    s = sub.add_parser("stream")
    s.add_argument("--segments", type=int, default=20, help="15 s segments per class")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--threshold", type=float, default=ClapDetector().threshold)
    s.add_argument("--out", default="data/eval/detector")
    pr = sub.add_parser("prompts")
    pr.add_argument("--per-source", type=int, default=400)
    pr.add_argument("--seed", type=int, default=0)
    pr.add_argument("--C", type=float, default=0.1)
    pr.add_argument("--out", default="data/eval/detector")
    ex = sub.add_parser("external")
    ex.add_argument("--seed", type=int, default=0)
    ex.add_argument("--threshold", type=float, default=ClapDetector().threshold)
    ex.add_argument("--out", default="data/eval/detector")
    ex.add_argument("--target-db", type=float, default=None)
    args = ap.parse_args()
    {"clips": clips, "stream": stream, "prompts": prompts, "external": external}[args.cmd](args)


if __name__ == "__main__":
    main()
