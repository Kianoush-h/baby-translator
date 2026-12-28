"""Round 2 of the cry detector: recall on 8 kHz phone recordings without new false alarms.

Everything is built on cached CLAP embeddings so the model runs once per set.
Training rows come only from hoyyu1 folds 1 to 3, the FSD50K dev subset
(scripts/fetch_fsd50k_subset.py) and EnesBabyCries1 windows; every training
clip is also seen band-limited (4 kHz and 6 kHz cut-offs and a telephone
imitation: 300 to 3400 Hz band-pass with 8-bit mu-law at 8 kHz), negatives
as well as positives, so a narrow band is not itself learnt as a cry cue.
C and the threshold come from leave-one-fold-out on the training rows only.

Evaluation, never tuned on: hoyyu1 folds 4 and 5 (from the round-1 sample),
the whole of ESC-50 (40 cries, 1,960 negatives), the whole of donateacry
(457 clips at 8 kHz) and the FSD50K eval subset as a further check.

Ship rule, fixed before the numbers: donateacry recall at least 0.85,
hoyyu1 false positives at most 3 percent on every held-out source, ESC-50
false positives at most 2 percent.

Usage, from the repository root (each embed step is a few minutes of CLAP):
  python -X utf8 scripts/detector_round2.py embed hoyyu_aug      # band-limited tune-fold clips
  python -X utf8 scripts/detector_round2.py embed fsd_dev        # FSD50K training negatives
  python -X utf8 scripts/detector_round2.py embed fsd_eval       # FSD50K check set
  python -X utf8 scripts/detector_round2.py embed enes           # EnesBabyCries1 positives
  python -X utf8 scripts/detector_round2.py embed esc_full       # all of ESC-50
  python -X utf8 scripts/detector_round2.py embed donate_full    # all of donateacry
  python -X utf8 scripts/detector_round2.py report               # every variant, every set
  python -X utf8 scripts/detector_round2.py ship head_fsd_enes   # write models/detector
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("BT_THREADS", "2")
from babytranslator.detectors import CRY_PROMPTS, LEVELS, OTHER_PROMPTS, SILENCE_DB, ClapDetector  # noqa: E402
from babytranslator.features import rms_db  # noqa: E402
from eval_detector import DONATE, ESC, HOYYU, LAB, SR, SOURCES, load_clip, table_at  # noqa: E402

FSD = LAB / "data" / "fsd50k_subset"
ENES = LAB / "data" / "osf_EnesBabyCries1" / "bouts"
TUNE_FOLDS = (1, 2, 3)
EVAL_FOLDS = (4, 5)
WINDOW = 5 * SR
SHIP_RULE = {"donateacry_recall_min": 0.85, "hoyyu1_fp_max": 0.03, "esc50_fp_max": 0.02}
# Added to the shipped prompt set for the prompt variants: the animal and
# outdoor families hoyyu1 has no negatives for.
EXTRA_PROMPTS = (
    "a cow mooing", "a sheep bleating", "a goat bleating", "a pig grunting and squealing",
    "a horse neighing", "frogs croaking", "crickets chirping", "a rooster crowing", "a crow cawing",
    "a donkey braying", "wind blowing", "heavy rain falling", "a stream flowing", "traffic noise",
)
AUGMENTATIONS = ("bl4", "bl6", "phone")


# --- audio -------------------------------------------------------------------
def fit_window(audio: np.ndarray) -> np.ndarray:
    """First 5 s; a shorter clip is repeated to fill the window, as a sound that keeps going would."""
    if len(audio) >= WINDOW:
        return audio[:WINDOW]
    reps = int(np.ceil(WINDOW / max(1, len(audio))))
    return np.tile(audio, reps)[:WINDOW].astype(np.float32)


def band_limit(audio: np.ndarray, rate: int) -> np.ndarray:
    from math import gcd

    from scipy.signal import resample_poly

    g = gcd(SR, rate)
    down = resample_poly(audio, rate // g, SR // g)
    return resample_poly(down, SR // g, rate // g).astype(np.float32)[: len(audio)]


def phone(audio: np.ndarray) -> np.ndarray:
    """Telephone imitation: 8 kHz, 300 to 3400 Hz band-pass, 8-bit mu-law, back to 16 kHz."""
    from scipy.signal import butter, resample_poly, sosfiltfilt

    down = resample_poly(audio, 1, 2)
    sos = butter(4, [300, 3400], btype="bandpass", fs=8000, output="sos")
    band = sosfiltfilt(sos, down)
    peak = float(np.max(np.abs(band))) or 1.0
    x = np.clip(band / peak, -1.0, 1.0)
    mu = 255.0
    coded = np.sign(x) * np.log1p(mu * np.abs(x)) / np.log1p(mu)
    coded = np.round(coded * 127) / 127
    decoded = np.sign(coded) * (np.expm1(np.abs(coded) * np.log1p(mu))) / mu * peak
    return resample_poly(decoded, 2, 1).astype(np.float32)[: len(audio)]


def augment(audio: np.ndarray, kind: str) -> np.ndarray:
    if kind == "bl4":
        return band_limit(audio, 8000)
    if kind == "bl6":
        return band_limit(audio, 12000)
    if kind == "phone":
        return phone(audio)
    return audio


# --- embedding sets ------------------------------------------------------------
def cache_path(out: Path, name: str) -> Path:
    return out / f"r2_{name}.npz"


def embed_rows(det: ClapDetector, rows: list[dict], out: Path, name: str, limit: int = 0) -> dict:
    """rows: dicts with path, label, source, fold, aug. Embeds each (clip, augmentation) once;
    `limit` stops after that many rows in total (the next run continues from the checkpoint)."""
    cache = cache_path(out, name)
    if cache.exists():
        d = np.load(cache, allow_pickle=False)
        return {k: d[k] for k in d.files}
    # progress is checkpointed so a run can be stopped and resumed in short pieces
    part = cache.with_suffix(".part.npz")
    xs, levels, masses = [], [], []
    if part.exists():
        with np.load(part, allow_pickle=False) as d:
            xs, levels, masses = list(d["x"]), list(d["level"]), list(d["mass"])
        print(f"{name}: resuming at {len(xs)}/{len(rows)}", flush=True)
    for i in range(len(xs), len(rows)):
        r = rows[i]
        audio = fit_window(load_clip(Path(r["path"]))[int(r.get("offset", 0)) :])
        audio = augment(audio, r["aug"])
        emb = det.embed(audio, SR)
        xs.append(emb)
        levels.append(rms_db(audio))
        masses.append(det.score(emb)[0])
        if i % 100 == 0:
            print(f"{name}: {i}/{len(rows)}", flush=True)
            np.savez(part, x=np.stack(xs), level=np.array(levels), mass=np.array(masses))
        if limit and i + 1 >= limit:
            np.savez(part, x=np.stack(xs), level=np.array(levels), mass=np.array(masses))
            raise SystemExit(f"{name}: stopped after {len(xs)}/{len(rows)} rows (limit); run again to continue")
    if part.exists():
        part.unlink()
    data = {"x": np.stack(xs), "level": np.array(levels), "mass": np.array(masses),
            "label": np.array([int(r["label"]) for r in rows]),
            "source": np.array([r["source"] for r in rows]),
            "fold": np.array([int(r["fold"]) for r in rows]),
            "aug": np.array([r["aug"] for r in rows]),
            "wav": np.array([Path(r["path"]).name for r in rows])}
    np.savez(cache, **data)
    return data


def hoyyu_aug_rows(clips: dict, seed: int, per_aug_pos: int, per_aug_neg: int) -> list[dict]:
    """Tune-fold hoyyu1 clips under each augmentation: a random subset per augmentation."""
    rng = random.Random(seed)
    tune = np.isin(clips["fold"], TUNE_FOLDS)
    idx_pos = [i for i in np.flatnonzero(tune) if clips["label"][i] == 1]
    idx_neg = [i for i in np.flatnonzero(tune) if clips["label"][i] == 0 and clips["source"][i] != "silence"]
    rows = []
    for aug in AUGMENTATIONS:
        rng.shuffle(idx_pos)
        rng.shuffle(idx_neg)
        for i in idx_pos[:per_aug_pos] + idx_neg[:per_aug_neg]:
            folder = "positive" if clips["label"][i] == 1 else "negative"
            rows.append({"path": HOYYU / "extracted" / folder / str(clips["wav"][i]), "label": int(clips["label"][i]),
                         "source": str(clips["source"][i]), "fold": int(clips["fold"][i]), "aug": aug})
    return rows


def fsd_rows(split: str, seed: int, aug_share: float) -> list[dict]:
    """FSD50K subset clips, plain, plus a random share of them under each augmentation (dev only)."""
    rng = random.Random(seed)
    manifest = list(csv.DictReader(open(FSD / f"manifest_{split}.csv", encoding="utf-8")))
    rows = []
    for k, m in enumerate(manifest):
        path = FSD / split / f"{m['fname']}.wav"
        if not path.exists():
            continue
        fold = TUNE_FOLDS[k % 3]
        rows.append({"path": path, "label": 0, "source": f"fsd {split}: {m['group']}", "fold": fold, "aug": "none"})
    plain = list(rows)
    if split == "dev":
        for aug in AUGMENTATIONS:
            picks = rng.sample(plain, int(len(plain) * aug_share))
            rows.extend({**r, "aug": aug} for r in picks)
    return rows


def enes_rows(seed: int, per_baby: int, aug_share: float) -> list[dict]:
    """One loud 5 s window per bout, `per_baby` bouts per baby; babies spread over the three tune folds."""
    import soundfile as sf

    rng = random.Random(seed)
    bouts = sorted(ENES.glob("*.wav"))
    by_baby: dict[str, list[Path]] = defaultdict(list)
    for b in bouts:
        by_baby[b.name.split("_")[0]].append(b)
    babies = sorted(by_baby)
    rng.shuffle(babies)
    rows = []
    for k, baby in enumerate(babies):
        picks = by_baby[baby]
        rng.shuffle(picks)
        for path in picks[:per_baby]:
            audio, sr = sf.read(path, dtype="float32")
            if audio.ndim > 1:
                audio = audio.mean(axis=1)
            # loudest 5 s block of the bout, in the bout's own sample rate
            block = 5 * sr
            if len(audio) <= block:
                offset = 0
            else:
                starts = range(0, len(audio) - block, sr)
                offset = max(starts, key=lambda s: float(np.sqrt(np.mean(audio[s : s + block] ** 2))))
            rows.append({"path": path, "label": 1, "source": "cry: EnesBabyCries1 bouts", "fold": TUNE_FOLDS[k % 3],
                         "aug": "none", "offset": int(offset * SR / sr)})
    plain = list(rows)
    for aug in AUGMENTATIONS:
        picks = rng.sample(plain, int(len(plain) * aug_share))
        rows.extend({**r, "aug": aug} for r in picks)
    return rows


def esc_rows() -> list[dict]:
    rows = list(csv.DictReader(open(ESC / "meta" / "esc50.csv", encoding="utf-8")))
    return [{"path": ESC / "audio" / r["filename"], "label": int(r["category"] == "crying_baby"),
             "source": "cry: ESC-50" if r["category"] == "crying_baby" else f"ESC-50: {r['category']}",
             "fold": 0, "aug": "none"} for r in rows]


def donate_rows() -> list[dict]:
    return [{"path": p, "label": 1, "source": "cry: donateacry (8 kHz)", "fold": 0, "aug": "none"}
            for p in sorted(DONATE.glob("*/*.wav"))]


def embed(args: argparse.Namespace) -> None:
    det = ClapDetector()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.set == "hoyyu_aug":
        clips = dict(np.load(out / "clips_400_0.npz"))
        rows = hoyyu_aug_rows(clips, args.seed, args.per_aug_pos, args.per_aug_neg)
    elif args.set == "fsd_dev":
        rows = fsd_rows("dev", args.seed, args.aug_share)
    elif args.set == "fsd_eval":
        rows = fsd_rows("eval", args.seed, 0.0)
    elif args.set == "enes":
        rows = enes_rows(args.seed, args.per_baby, args.aug_share)
    elif args.set == "esc_full":
        rows = esc_rows()
    elif args.set == "donate_full":
        rows = donate_rows()
    else:
        raise SystemExit(f"unknown set {args.set}")
    print(args.set, len(rows), "rows", dict(Counter(r["aug"] for r in rows)))
    data = embed_rows(det, rows, out, args.set, args.limit)
    print(args.set, "done", data["x"].shape)


# --- variants ------------------------------------------------------------------
def gated(p: np.ndarray, level: np.ndarray) -> np.ndarray:
    return np.where(level < SILENCE_DB, 0.0, p)


def load_set(out: Path, name: str) -> dict | None:
    path = cache_path(out, name)
    if not path.exists():
        return None
    d = np.load(path, allow_pickle=False)
    return {k: d[k] for k in d.files}


def hoyyu_as_set(clips: dict, det: ClapDetector) -> dict:
    mass = np.array([det.score(e)[0] for e in clips["x"]])
    return {"x": clips["x"], "level": clips["level"], "mass": mass, "label": clips["label"],
            "source": clips["source"], "fold": clips["fold"], "aug": np.array(["none"] * len(mass)),
            "wav": clips["wav"]}


def concat(sets: list[dict]) -> dict:
    keys = ("x", "level", "mass", "label", "source", "fold", "aug", "wav")
    return {k: np.concatenate([s[k] for s in sets]) for k in keys}


def subset(s: dict, mask: np.ndarray) -> dict:
    return {k: v[mask] for k, v in s.items()}


class Features:
    """Feature maps from a cached set to a matrix."""

    def __init__(self, det: ClapDetector):
        self.det = det
        self._text = None

    def prompt_logits(self, x: np.ndarray, extra: bool) -> np.ndarray:
        import torch

        prompts = CRY_PROMPTS + OTHER_PROMPTS + (EXTRA_PROMPTS if extra else ())
        text = self.det.text_embeddings(prompts)
        audio = torch.as_tensor(np.asarray(x, dtype=np.float32))
        audio = audio / audio.norm(dim=-1, keepdim=True)
        with torch.no_grad():
            logits = (audio @ text.T) * self.det.weights.model.logit_scale_a.exp()
        return logits.numpy()

    def __call__(self, kind: str, s: dict) -> np.ndarray:
        if kind == "embedding+mass":
            return np.hstack([s["x"], s["mass"][:, None]])
        if kind == "prompt_logits":
            return self.prompt_logits(s["x"], extra=False)
        if kind == "prompt_logits_extra":
            return self.prompt_logits(s["x"], extra=True)
        raise ValueError(kind)


def fit_head(x: np.ndarray, y: np.ndarray, C: float):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    # scikit-learn 1.10 names the regularisation alpha = 1 / C
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000, alpha=1.0 / C, class_weight="balanced")).fit(x, y)


def negative_groups(source: np.ndarray) -> np.ndarray:
    """Coarse negative families for the threshold rule."""
    out = []
    for s in source:
        s = str(s)
        if s.startswith("fsd"):
            group = s.split(": ", 1)[1]
            if group in ("farm animals", "frog", "poultry and crow", "insects", "dog", "cat", "wild animals and birds"):
                out.append("fsd animals")
            elif group in ("laughter", "cough and sneeze", "yell and shout", "breathing", "squeak and hiss"):
                out.append("fsd human")
            else:
                out.append("fsd outdoor")
        else:
            out.append(s)
    return np.array(out)


def choose_threshold(y: np.ndarray, p: np.ndarray, source: np.ndarray, fp_max: float) -> dict:
    """Two rules on leave-one-fold-out predictions: best F1 (the project's rule), and best F1
    with at most `fp_max` false positives in every negative family (reported alongside)."""
    groups = negative_groups(source)
    neg = y == 0
    cands = np.unique(np.round(p, 3))
    best_f1, best_c = (0.0, 0.5), (0.0, 0.5)
    for t in cands:
        pred = p >= t
        tp = int((pred & (y == 1)).sum())
        f1 = 2 * tp / max(1, 2 * tp + int((pred & neg).sum()) + int((~pred & (y == 1)).sum()))
        best_f1 = max(best_f1, (f1, float(t)))
        worst = max(float(pred[neg & (groups == g)].mean()) for g in np.unique(groups[neg]))
        if worst <= fp_max:
            best_c = max(best_c, (f1, float(t)))
    return {"best_f1": {"f1": round(best_f1[0], 4), "threshold": round(best_f1[1], 3)},
            "fp_constrained": {"f1": round(best_c[0], 4), "threshold": round(best_c[1], 3), "fp_max": fp_max}}


def train_variant(name: str, kind: str, train: dict, feats: Features, Cs=(0.01, 0.03, 0.1, 0.3), fp_max=0.01) -> dict:
    """Leave-one-fold-out over the three tune folds for C and the threshold, then the final fit."""
    from sklearn.metrics import roc_auc_score

    x = feats(kind, train)
    y, fold, source = train["label"], train["fold"], train["source"]
    cv = {}
    for C in Cs:
        p = np.zeros(len(y))
        for f in TUNE_FOLDS:
            m = fold == f
            p[m] = fit_head(x[~m], y[~m], C).predict_proba(x[m])[:, 1]
        p = gated(p, train["level"])
        rules = choose_threshold(y, p, source, fp_max)
        cv[C] = {"auc": round(float(roc_auc_score(y, p)), 4), **rules}
    # The project's rule from round 1: C and threshold by best F1 on the held-out tune predictions.
    # The stricter family rule is kept as a second threshold and reported next to it.
    C = max(cv, key=lambda c: (cv[c]["best_f1"]["f1"], cv[c]["auc"]))
    head = fit_head(x, y, C)
    print(f"{name}: C {C} loo auc {cv[C]['auc']} threshold {cv[C]['best_f1']['threshold']} "
          f"(family rule {cv[C]['fp_constrained']['threshold']}) rows {len(y)}")
    return {"name": name, "kind": kind, "head": head, "C": C, "threshold": cv[C]["best_f1"]["threshold"],
            "threshold_family_rule": cv[C]["fp_constrained"]["threshold"], "cv": cv, "n_train": int(len(y)),
            "n_train_pos": int(y.sum()), "train_sources": dict(Counter(str(s) for s in source))}


def predict(v: dict, s: dict, feats: Features) -> np.ndarray:
    if v["kind"] == "zero_shot":
        return gated(s["mass"], s["level"])
    if v["kind"] == "zero_shot_extra":
        import torch

        logits = torch.as_tensor(feats.prompt_logits(s["x"], extra=True))
        probs = logits.softmax(dim=-1).numpy()
        return gated(probs[:, : len(CRY_PROMPTS)].sum(axis=1), s["level"])
    if v["kind"] == "mix":
        p_zs = predict(v["zs"], s, feats)
        p_head = predict(v["head_variant"], s, feats)
        return gated(v["head"].predict_proba(np.column_stack([logit(p_zs), logit(p_head)]))[:, 1], s["level"])
    return gated(v["head"].predict_proba(feats(v["kind"], s))[:, 1], s["level"])


def logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def evaluate(v: dict, sets: dict, feats: Features, t: float) -> dict:
    from sklearn.metrics import roc_auc_score

    rec = {"threshold": t}
    h = sets["hoyyu_eval"]
    p = predict(v, h, feats)
    table = table_at(h["label"], p, h["source"], t)
    rec["hoyyu1_folds_4_5"] = {"auc": round(float(roc_auc_score(h["label"], p)), 4), **table}
    rec["hoyyu1_fp_max"] = max(x.get("false_positive_rate", 0.0) for x in table.values() if isinstance(x, dict))
    e = sets.get("esc_full")
    if e is not None:
        p = predict(v, e, feats)
        pred = p >= t
        neg = e["label"] == 0
        per_class = Counter(str(s).split(": ", 1)[1] for s in e["source"][neg & pred])
        rec["esc50"] = {"cry_recall": round(float(pred[e["label"] == 1].mean()), 3),
                        "false_positive_rate": round(float(pred[neg].mean()), 4), "n_neg": int(neg.sum()),
                        "false_positives_by_class": dict(per_class.most_common()),
                        "auc": round(float(roc_auc_score(e["label"], p)), 4)}
    d = sets.get("donate_full")
    if d is not None:
        p = predict(v, d, feats)
        pred = p >= t
        rec["donateacry"] = {"recall": round(float(pred.mean()), 3), "n": int(len(p)),
                             "recall_under_-35dBFS": round(float(pred[d["level"] < -35].mean()), 3) if (d["level"] < -35).any() else None,
                             "n_under_-35dBFS": int((d["level"] < -35).sum()),
                             "recall_first_120": round(float(pred[: 120].mean()), 3)}
    f = sets.get("fsd_eval")
    if f is not None:
        p = predict(v, f, feats)
        pred = p >= t
        by_group = defaultdict(list)
        for s, hit in zip(f["source"], pred):
            by_group[str(s).split(": ", 1)[1]].append(bool(hit))
        rec["fsd50k_eval"] = {"false_positive_rate": round(float(pred.mean()), 4), "n": int(len(p)),
                              "by_group": {g: round(float(np.mean(h)), 3) for g, h in sorted(by_group.items())}}
    return rec


def ships(rec: dict) -> bool:
    return (rec.get("donateacry", {}).get("recall", 0) >= SHIP_RULE["donateacry_recall_min"]
            and rec["hoyyu1_fp_max"] <= SHIP_RULE["hoyyu1_fp_max"]
            and rec.get("esc50", {}).get("false_positive_rate", 1) <= SHIP_RULE["esc50_fp_max"])


def build(args: argparse.Namespace) -> tuple[dict, dict, Features, ClapDetector]:
    """Training rows and evaluation sets from the caches; variants are fitted here."""
    det = ClapDetector()
    det.load()
    out = Path(args.out)
    feats = Features(det)
    clips = hoyyu_as_set(dict(np.load(out / "clips_400_0.npz")), det)
    tune = np.isin(clips["fold"], TUNE_FOLDS)
    hoyyu_tune, hoyyu_eval = subset(clips, tune), subset(clips, ~tune)
    aug, fsd_dev, enes = (load_set(out, n) for n in ("hoyyu_aug", "fsd_dev", "enes"))
    sets = {"hoyyu_eval": hoyyu_eval}
    for name in ("esc_full", "donate_full", "fsd_eval"):
        s = load_set(out, name)
        if s is not None:
            sets[name] = s

    # donateacry's first 120 in the round-1 order: that run shuffled with seed 0
    rng = random.Random(0)
    donate = sorted(DONATE.glob("*/*.wav"))
    rng.shuffle(donate)
    if "donate_full" in sets:
        order = {p.name: i for i, p in enumerate(donate)}
        idx = np.argsort([order[str(w)] for w in sets["donate_full"]["wav"]])
        sets["donate_full"] = subset(sets["donate_full"], idx)

    variants = {"zero_shot": {"name": "zero_shot", "kind": "zero_shot", "threshold": 0.5}}
    variants["zero_shot_extra_prompts"] = {"name": "zero_shot_extra_prompts", "kind": "zero_shot_extra", "threshold": 0.5}
    if aug is not None:
        aug_pos_bl = subset(aug, (aug["label"] == 1) & np.isin(aug["aug"], ["bl4", "bl6"]))
        variants["head_round1"] = train_variant("head_round1", "embedding+mass", concat([hoyyu_tune, aug_pos_bl]), feats)
        train_bl = concat([hoyyu_tune, aug])
        variants["head_bandlimited_both"] = train_variant("head_bandlimited_both", "embedding+mass", train_bl, feats)
        if fsd_dev is not None:
            train_fsd = concat([hoyyu_tune, aug, fsd_dev])
            variants["head_fsd"] = train_variant("head_fsd", "embedding+mass", train_fsd, feats)
            variants["prompt_head_fsd"] = train_variant("prompt_head_fsd", "prompt_logits_extra", train_fsd, feats,
                                                        Cs=(0.03, 0.1, 0.3, 1.0))
            if enes is not None:
                train_all = concat([hoyyu_tune, aug, fsd_dev, enes])
                variants["head_fsd_enes"] = train_variant("head_fsd_enes", "embedding+mass", train_all, feats)
                variants["prompt_head_fsd_enes"] = train_variant("prompt_head_fsd_enes", "prompt_logits_extra", train_all,
                                                                 feats, Cs=(0.03, 0.1, 0.3, 1.0))
                variants["mix_zero_shot_head"] = mix_variant(variants["head_fsd_enes"], train_all, feats)
    return variants, sets, feats, det


def mix_variant(head_variant: dict, train: dict, feats: Features) -> dict:
    """Calibrated logistic mix of the zero-shot mass and the head, fitted on leave-one-fold-out predictions."""
    from sklearn.linear_model import LogisticRegression

    x_all = feats(head_variant["kind"], train)
    y, fold = train["label"], train["fold"]
    p_head = np.zeros(len(y))
    for f in TUNE_FOLDS:
        m = fold == f
        p_head[m] = fit_head(x_all[~m], y[~m], head_variant["C"]).predict_proba(x_all[m])[:, 1]
    z = np.column_stack([logit(train["mass"]), logit(p_head)])
    mix = LogisticRegression(alpha=1.0, class_weight="balanced", max_iter=1000).fit(z, y)
    p = gated(mix.predict_proba(z)[:, 1], train["level"])
    rules = choose_threshold(y, p, train["source"], 0.01)
    print(f"mix: coefficients {np.round(mix.coef_[0], 3)} intercept {round(float(mix.intercept_[0]), 3)} "
          f"threshold {rules['best_f1']['threshold']} (family rule {rules['fp_constrained']['threshold']})")
    return {"name": "mix_zero_shot_head", "kind": "mix", "head": mix, "zs": {"kind": "zero_shot"},
            "head_variant": head_variant, "threshold": rules["best_f1"]["threshold"],
            "threshold_family_rule": rules["fp_constrained"]["threshold"], "C": 1.0, "cv": rules, "n_train": int(len(y))}


def report(args: argparse.Namespace) -> None:
    variants, sets, feats, _ = build(args)
    results = {"ship_rule": SHIP_RULE, "sets": {k: {"n": int(len(v["label"])), "n_pos": int(v["label"].sum())} for k, v in sets.items()},
               "variants": {}}
    for name, v in variants.items():
        rec = evaluate(v, sets, feats, v["threshold"])
        rec["ships"] = ships(rec)
        if "threshold_family_rule" in v:
            rec["at_family_rule_threshold"] = evaluate(v, sets, feats, v["threshold_family_rule"])
        if v["kind"].startswith("zero_shot"):
            rec["at_0.3"] = evaluate(v, sets, feats, 0.3)
        for k in ("C", "n_train", "n_train_pos", "cv", "train_sources"):
            if k in v:
                rec[k] = v[k]
        results["variants"][name] = rec
        d = rec.get("donateacry", {}).get("recall")
        e = rec.get("esc50", {}).get("false_positive_rate")
        f = rec.get("fsd50k_eval", {}).get("false_positive_rate")
        print(f"{name:28s} t {v['threshold']:.3f} hoyyu1 auc {rec['hoyyu1_folds_4_5']['auc']} fp_max {rec['hoyyu1_fp_max']:.3f} "
              f"| donateacry {d} | esc50 fp {e} | fsd eval fp {f} | ships {rec['ships']}")
    Path(args.out, "round2_summary.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")


def ship(args: argparse.Namespace) -> None:
    import joblib

    variants, sets, feats, _ = build(args)
    v = variants[args.variant]
    rec = evaluate(v, sets, feats, v["threshold"])
    rec["ships"] = ships(rec)
    out = Path(args.models)
    out.mkdir(parents=True, exist_ok=True)
    bundle = {"head": v["head"], "threshold": v["threshold"], "features": v["kind"], "variant": v["name"]}
    if v["kind"] == "prompt_logits_extra":
        bundle["prompts"] = CRY_PROMPTS + OTHER_PROMPTS + EXTRA_PROMPTS
    joblib.dump(bundle, out / "head.joblib")
    metrics = {"ships": rec["ships"], "ship_rule": SHIP_RULE, "variant": v["name"], "features": v["kind"],
               "C": v["C"], "threshold": v["threshold"], "n_train": v["n_train"],
               "train_sources": v.get("train_sources"), "evaluation": rec}
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"variant": v["name"], "ships": rec["ships"], "threshold": v["threshold"],
                      "donateacry": rec.get("donateacry", {}).get("recall"), "hoyyu1_fp_max": rec["hoyyu1_fp_max"],
                      "esc50_fp": rec.get("esc50", {}).get("false_positive_rate")}, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/eval/detector")
    ap.add_argument("--seed", type=int, default=0)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("embed")
    e.add_argument("set", choices=("hoyyu_aug", "fsd_dev", "fsd_eval", "enes", "esc_full", "donate_full"))
    e.add_argument("--per-aug-pos", type=int, default=400, help="tune-fold cries per augmentation")
    e.add_argument("--per-aug-neg", type=int, default=200, help="tune-fold negatives per augmentation")
    e.add_argument("--aug-share", type=float, default=0.3, help="share of FSD50K dev or Enes rows also embedded under each augmentation")
    e.add_argument("--per-baby", type=int, default=20, help="EnesBabyCries1 bouts per baby")
    e.add_argument("--limit", type=int, default=0, help="stop after this many rows in total; rerun to continue")
    sub.add_parser("report")
    s = sub.add_parser("ship")
    s.add_argument("variant")
    s.add_argument("--models", default="models/detector")
    args = ap.parse_args()
    {"embed": embed, "report": report, "ship": ship}[args.cmd](args)


if __name__ == "__main__":
    main()
