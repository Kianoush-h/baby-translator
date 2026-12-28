"""Learning curve of the personal reason model: a simulated parent on EnesBabyCries1.

Each bout (one recording, one cause) is one confirmation. Per baby the bouts
are ordered in time; the first N are the parent's answers, the later ones are
the test. Features: mean CLAP embedding of the bout's cached 3 s windows plus
the context vector with age. Three learners are compared at N = 5, 10, 20, 40,
80 (where a baby has that many bouts and at least MIN_TEST later ones):

- logistic: the app's round-1 model, standard scaler plus balanced logistic regression
- centroid: nearest class centroid, no population knowledge
- shrunk: class centroids pulled from a population prior (other babies,
  leave-one-baby-out) toward the baby, babytranslator.personal.ShrunkCentroid

Usage (paths point at the checkout holding the cached embeddings):
  python -X utf8 scripts/personal_curve.py --windows data/manifests/enes_windows_3s.csv \
      --embeddings data/embeddings/clap --out data/eval/personal_curve.json
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from babytranslator.personal import Prior, ShrunkCentroid  # noqa: E402

LABELS = ("hunger", "discomfort", "loneliness")
NS = (5, 10, 15, 20, 30, 40, 80)
MIN_TEST = 5                      # a baby counts for N only with this many later bouts
K_GRID = (0.5, 1.0, 2.0, 4.0, 8.0)
ANCHORS = ("class", "mean")       # shrink toward the population's class centroids or its overall mean
EMBED_DIM = 512                   # CLAP audio projection; context features follow
TEMPERATURES = (1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0)


# --- data -------------------------------------------------------------------
def bout_time(file_name: str) -> str:
    """ddmmyyyyHHMM from the file name's last two fields (one file has a shifted underscore)."""
    digits = re.sub(r"\D", "", "".join(Path(file_name).stem.split("_")[-2:]))
    if len(digits) != 12:
        raise ValueError(f"no time in {file_name}")
    return digits[4:8] + digits[2:4] + digits[0:2] + digits[8:12]      # yyyymmddHHMM sorts in time


def load_bouts(windows_csv: str, embeddings: str, max_per_class: int = 1500, seed: int = 7) -> list[dict]:
    """One record per bout: baby, split, label, time key, mean embedding plus context.

    The cached npz files carry no window identity; the rows are rebuilt with
    the same sampling and order as scripts/train_reason.py embed and checked
    against the stored baby and label of every row.
    """
    from train_reason import LABELS as TRAIN_LABELS, load_windows

    out: dict[tuple, dict] = {}
    for split, rows in load_windows(windows_csv, max_per_class, seed).items():
        rows.sort(key=lambda r: r["file"])
        data = np.load(Path(embeddings) / f"{split}.npz")
        if len(rows) != len(data["y"]):
            raise ValueError(f"{split}: {len(rows)} manifest rows but {len(data['y'])} embeddings")
        feats = np.hstack([data["x"], data["c"]])
        for i, row in enumerate(rows):
            if str(data["baby"][i]) != row["baby"] or int(data["y"][i]) != TRAIN_LABELS.index(row["cause"]):
                raise ValueError(f"{split}: row {i} does not match the cached embedding")
            key = (row["baby"], row["file"])
            rec = out.setdefault(key, {"baby": row["baby"], "split": split, "file": row["file"],
                                       "label": row["cause"], "time": bout_time(row["file"]), "rows": []})
            rec["rows"].append(feats[i])
    bouts = []
    for rec in out.values():
        rec["x"] = np.mean(rec.pop("rows"), axis=0).astype(np.float32)
        bouts.append(rec)
    return bouts


# --- learners ---------------------------------------------------------------
def fit_logistic(x: np.ndarray, y: np.ndarray, classes: tuple[str, ...], prior: Prior | None):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    if len(set(y.tolist())) < 2:
        only = y[0]
        return lambda xt: np.array([only] * len(xt))
    scaler = StandardScaler().fit(x)
    clf = LogisticRegression(max_iter=2000, class_weight="balanced").fit(scaler.transform(x), y)
    return lambda xt: clf.predict(scaler.transform(xt))


def fit_centroid(x: np.ndarray, y: np.ndarray, classes: tuple[str, ...], prior: Prior | None):
    seen = tuple(c for c in classes if c in set(y.tolist()))
    model = ShrunkCentroid(seen, None, k=0.0, alpha=0.0).fit(x, y)
    return model.predict


def make_shrunk(k: float, anchor: str = "mean"):
    def fit(x: np.ndarray, y: np.ndarray, classes: tuple[str, ...], prior: Prior | None):
        if prior is not None and anchor == "mean":
            prior = Prior(prior.mean, prior.std)
        return ShrunkCentroid(classes, prior, k=k, alpha=1.0).fit(x, y).predict
    return fit


# --- evaluation -------------------------------------------------------------
def balanced_accuracy(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    labels = sorted(set(y_true.tolist()))
    recalls = [float(np.mean(y_pred[y_true == lab] == lab)) for lab in labels]
    return float(np.mean(recalls))


def population_prior(bouts: list[dict], exclude_baby: str | None = None) -> Prior:
    others = [b for b in bouts if b["baby"] != exclude_baby]
    return Prior.from_population(np.stack([b["x"] for b in others]), np.array([b["label"] for b in others]),
                                 identity_from=EMBED_DIM)


def by_baby(bouts: list[dict], seed: int | None = None) -> dict[str, list[dict]]:
    """Bouts per baby in time order, or shuffled with a seed (the random-order check)."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for b in bouts:
        groups[b["baby"]].append(b)
    rng = np.random.default_rng(seed) if seed is not None else None
    for rows in groups.values():
        rows.sort(key=lambda b: (b["time"], b["file"]))
        if rng is not None:
            rng.shuffle(rows)
    return dict(groups)


def leave_one_bout_out(bouts: list[dict], learners: dict, min_bouts: int = 15,
                       classes: tuple[str, ...] = LABELS, priors: dict[str, Prior] | None = None) -> dict:
    """Ceiling with all of a baby's other bouts as training (not a parent's situation)."""
    groups = by_baby(bouts)
    priors = priors if priors is not None else {baby: population_prior(bouts, baby) for baby in groups}
    out = {}
    for name, fit in learners.items():
        per = {}
        for baby, rows in groups.items():
            y = np.array([b["label"] for b in rows])
            if len(rows) < min_bouts or len(set(y.tolist())) < 2:
                continue
            x = np.stack([b["x"] for b in rows])
            pred = []
            for i in range(len(rows)):
                mask = np.ones(len(rows), dtype=bool)
                mask[i] = False
                pred.append(fit(x[mask], y[mask], classes, priors.get(baby))(x[i:i + 1])[0])
            per[baby] = balanced_accuracy(y, np.array(pred))
        out[name] = summary(per)
    return out


def learning_curve(bouts: list[dict], learners: dict, ns=NS, min_test: int = MIN_TEST,
                   classes: tuple[str, ...] = LABELS, priors: dict[str, Prior] | None = None,
                   seed: int | None = None) -> dict:
    """Per N and learner: balanced accuracy per eligible baby, plus chance and majority baselines.

    Chance is the balanced accuracy of a random guess over the classes present
    in the baby's test bouts; majority always answers the commonest of the
    first N confirmations. With a seed the bouts are in random order instead
    of time order (then the per-baby values are keyed by baby and seed).
    """
    groups = by_baby(bouts, seed)
    priors = priors if priors is not None else {baby: population_prior(bouts, baby) for baby in groups}
    result: dict = {"n": {}, "babies": {}}
    for n in ns:
        per: dict[str, dict[str, float]] = {name: {} for name in list(learners) + ["chance", "majority"]}
        for baby, rows in groups.items():
            if len(rows) < n + min_test:
                continue
            train, test = rows[:n], rows[n:]
            y_test = np.array([b["label"] for b in test])
            if len(set(y_test.tolist())) < 2:
                continue
            x_tr = np.stack([b["x"] for b in train])
            y_tr = np.array([b["label"] for b in train])
            x_te = np.stack([b["x"] for b in test])
            key = baby if seed is None else f"{baby}/{seed}"
            per["chance"][key] = 1.0 / len(set(y_test.tolist()))
            values, counts = np.unique(y_tr, return_counts=True)
            per["majority"][key] = balanced_accuracy(y_test, np.array([values[counts.argmax()]] * len(test)))
            for name, fit in learners.items():
                predict = fit(x_tr, y_tr, classes, priors.get(baby))
                per[name][key] = balanced_accuracy(y_test, predict(x_te))
        result["n"][n] = {name: summary(v) for name, v in per.items()}
        result["babies"][n] = per
    return result


def summary(values: dict[str, float]) -> dict:
    if not values:
        return {"babies": 0}
    arr = np.array(list(values.values()))
    return {"babies": len(arr), "mean": round(float(arr.mean()), 3), "sd": round(float(arr.std()), 3),
            "min": round(float(arr.min()), 3), "max": round(float(arr.max()), 3)}


def choose_shrinkage(bouts: list[dict], select_babies: set[str], ns=(5, 10, 15, 20),
                     grid=K_GRID, anchors=ANCHORS) -> tuple[tuple[str, float], dict]:
    """Anchor and prior weight with the best mean balanced accuracy over the selection babies, time order."""
    subset = [b for b in bouts if b["baby"] in select_babies]
    priors = {baby: population_prior(bouts, baby) for baby in select_babies}
    scores = {}
    for anchor in anchors:
        for k in grid:
            curve = learning_curve(subset, {"shrunk": make_shrunk(k, anchor)}, ns=ns, priors=priors)
            means = [curve["n"][n]["shrunk"].get("mean") for n in ns if curve["n"][n]["shrunk"]["babies"]]
            scores[f"{anchor} k={k:g}"] = round(float(np.mean(means)), 3) if means else None
    best = max((key for key in scores if scores[key] is not None), key=lambda key: scores[key])
    anchor, k = best.split(" k=")
    return (anchor, float(k)), scores


def choose_temperature(bouts: list[dict], k: float, anchor: str, n: int = 20,
                       grid=TEMPERATURES) -> tuple[float, dict]:
    """Temperature with the lowest log loss on held-out bouts after n confirmations."""
    groups = by_baby(bouts)
    losses = {}
    for t in grid:
        total, count = 0.0, 0
        for baby, rows in groups.items():
            if len(rows) < n + MIN_TEST:
                continue
            prior = population_prior(bouts, baby)
            if anchor == "mean":
                prior = Prior(prior.mean, prior.std)
            model = ShrunkCentroid(LABELS, prior, k=k, alpha=1.0, temperature=t)
            model.fit(np.stack([b["x"] for b in rows[:n]]), np.array([b["label"] for b in rows[:n]]))
            probs = model.predict_proba(np.stack([b["x"] for b in rows[n:]]))
            idx = [LABELS.index(b["label"]) for b in rows[n:]]
            total -= float(np.log(np.clip(probs[np.arange(len(idx)), idx], 1e-6, 1.0)).sum())
            count += len(idx)
        losses[t] = round(total / count, 3) if count else None
    best = min((t for t in grid if losses[t] is not None), key=lambda t: losses[t])
    return best, losses


def table(curve: dict, learners: list[str]) -> str:
    head = "| N | babies | chance | majority | " + " | ".join(learners) + " |"
    lines = [head, "|" + " --- |" * (4 + len(learners))]
    for n, row in curve["n"].items():
        if not row["chance"]["babies"]:
            lines.append(f"| {n} | 0 | | | " + " | ".join("" for _ in learners) + " |")
            continue
        cells = [f"{row[name]['mean']:.2f} ± {row[name]['sd']:.2f}" for name in learners]
        lines.append(f"| {n} | {row['chance']['babies']} | {row['chance']['mean']:.2f} | "
                     f"{row['majority']['mean']:.2f} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def random_order_curve(bouts: list[dict], learners: dict, priors: dict, seeds=range(5)) -> dict:
    """The same curve with each baby's bouts shuffled, pooled over seeds."""
    pooled: dict = {"n": {}, "babies": {}}
    for seed in seeds:
        c = learning_curve(bouts, learners, priors=priors, seed=seed)
        for n, per in c["babies"].items():
            target = pooled["babies"].setdefault(n, {name: {} for name in per})
            for name, values in per.items():
                target[name].update(values)
    for n, per in pooled["babies"].items():
        pooled["n"][n] = {name: summary(values) for name, values in per.items()}
    return pooled


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--windows", required=True)
    ap.add_argument("--embeddings", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prior-out", default=None, help="write the all-baby population prior here (json)")
    args = ap.parse_args()

    bouts = load_bouts(args.windows, args.embeddings)
    groups = by_baby(bouts)
    print(f"{len(bouts)} bouts, {len(groups)} babies, bouts per baby "
          f"{min(map(len, groups.values()))} to {max(map(len, groups.values()))}")
    train_babies = {b["baby"] for b in bouts if b["split"] == "train"}
    (anchor, k), shrink_scores = choose_shrinkage(bouts, train_babies)
    print(f"shrinkage by train babies: {shrink_scores} -> {anchor} k={k:g}")
    learners = {"logistic": fit_logistic, "centroid": fit_centroid, "shrunk": make_shrunk(k, anchor)}
    priors = {baby: population_prior(bouts, baby) for baby in groups}
    curve = learning_curve(bouts, learners, priors=priors)
    held_out = [b for b in bouts if b["split"] != "train"]
    curve_held = learning_curve(held_out, learners, priors=priors)
    curve_random = random_order_curve(bouts, learners, priors)
    ceiling = leave_one_bout_out(bouts, learners, priors=priors)
    temperature, losses = choose_temperature(bouts, k, anchor)
    print(f"temperature by log loss at N=20: {losses} -> {temperature}")
    names = list(learners)
    print("\nAll babies, time order\n" + table(curve, names))
    print("\nVal and test babies only, time order\n" + table(curve_held, names))
    print("\nAll babies, random order, 5 seeds\n" + table(curve_random, names))
    print("\nLeave-one-bout-out ceiling (babies with 15 or more bouts)")
    for name in names:
        print(f"  {name}: {ceiling[name]}")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"anchor": anchor, "k": k, "shrinkage_scores": shrink_scores,
                               "temperature": temperature, "temperature_log_loss": losses,
                               "time_order": curve, "time_order_held_out": curve_held,
                               "random_order": curve_random, "leave_one_bout_out": ceiling,
                               "bouts_per_baby": {b: len(r) for b, r in groups.items()}},
                              indent=1, default=str), encoding="utf-8")
    if args.prior_out:
        prior = population_prior(bouts)
        if anchor == "mean":
            prior = Prior(prior.mean, prior.std)
        Path(args.prior_out).write_text(json.dumps(prior.to_dict() | {
            "source": "EnesBabyCries1 bouts, CLAP laion/clap-htsat-unfused plus context features",
            "embed_dim": EMBED_DIM, "k": k, "alpha": 1.0, "temperature": temperature,
            "bouts": len(bouts), "babies": len(groups)}), encoding="utf-8")
        print(f"prior -> {args.prior_out}")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
