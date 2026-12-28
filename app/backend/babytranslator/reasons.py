"""Cry reason: a personal model learnt from the parent's confirmations.

Across babies the cause of a cry is not audible (research/reason-experiments.md),
so a population head is used only if it has beaten chance on held-out babies,
which the current one has not. Each confirmation the parent gives is stored
with the CLAP embedding of the cry and the context features; once enough of
them exist for at least two reasons, a personal shrunk-centroid model
(personal.py) is fitted on them, standardised by a population prior of the
feature space (and blended with the population head when one qualifies).

How many confirmations are enough, and what accuracy to expect, was measured
on EnesBabyCries1 babies (research/personal-model.md): the model is used from
MIN_CONFIRMATIONS, where the time-ordered learning curve first clears chance
by MIN_GAIN_OVER_CHANCE, and the learning dict carries the expected accuracy
and its band so the screen never presents the answer as more than it is.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .context import REASONS
from .feedback import FeedbackStore
from .personal import Prior, ShrunkCentroid

FLOOR = 0.02
# A population head is used only when its held-out balanced accuracy, stored
# by scripts/train_reason.py next to the weights, beats chance by this margin.
# The CLAP head on EnesBabyCries1 scores 0.30 on unseen babies against a
# chance of 0.33 (research/reason-experiments.md), so by default none is used.
MIN_GAIN_OVER_CHANCE = 0.05
# First N at which the time-ordered learning curve of the personal model clears
# chance by MIN_GAIN_OVER_CHANCE (0.43 against 0.35; research/personal-model.md).
MIN_CONFIRMATIONS = 20
# What a parent can expect from the personal model, from the same measurement:
# balanced accuracy over three causes, leave-one-bout-out over 20 babies, mean
# and mean ± sd, against a chance of one in three.
EXPECTED = {"accuracy": 0.41, "low": 0.31, "high": 0.51, "chance": 0.33, "at": MIN_CONFIRMATIONS}
PRIOR_PATH = Path(__file__).with_name("priors") / "clap_reason_prior.json"
METHOD = "shrunk_centroid"


class PersonalReasonModel:
    def __init__(self, feedback: FeedbackStore, population_path: Path | None = None,
                 min_confirmations: int = MIN_CONFIRMATIONS, prior_path: Path | None = PRIOR_PATH):
        self.feedback = feedback
        self.min_confirmations = min_confirmations
        self.population = _load_head(population_path) if population_path else None
        self.prior, self.settings = load_prior(prior_path) if prior_path else (None, {})
        self._personal: ShrunkCentroid | None = None
        self._fitted_on = -1
        self.refresh()

    # --- learning -----------------------------------------------------------
    def refresh(self) -> None:
        """Refit the personal model when confirmations have been added or removed."""
        records = self._records()
        if len(records) == self._fitted_on:
            return
        self._fitted_on = len(records)
        self._personal = None
        usable = [r for r in records if r.get("embedding") and r["answer"] in REASONS]
        classes = {r["answer"] for r in usable}
        if len(usable) < self.min_confirmations or len(classes) < 2:
            return
        x = np.array([r["embedding"] + r.get("context_features", []) for r in usable], dtype=np.float32)
        y = np.array([r["answer"] for r in usable])
        prior = self.prior if self.prior is not None and len(self.prior.mean) == x.shape[1] else None
        self._personal = ShrunkCentroid(REASONS, prior, k=self.settings.get("k", 2.0),
                                        alpha=self.settings.get("alpha", 1.0),
                                        temperature=self.settings.get("temperature", 2.0)).fit(x, y)

    def status(self) -> dict:
        return {"confirmations": self._fitted_on if self._fitted_on >= 0 else 0,
                "needed": self.min_confirmations, "personal": self._personal is not None,
                "population": self.population is not None, "method": METHOD,
                "expected": dict(EXPECTED, at=self.min_confirmations)}

    # --- inference ----------------------------------------------------------
    def distribution(self, audio: np.ndarray, sr: int, context: np.ndarray,
                     embedding: np.ndarray | None = None) -> dict[str, float]:
        uniform = {r: 1.0 / len(REASONS) for r in REASONS}
        if embedding is None:
            return uniform
        x = np.concatenate([np.asarray(embedding, dtype=np.float32), np.asarray(context, dtype=np.float32)])[None, :]
        parts = []
        if self.population is not None:
            parts.append(_predict(self.population, x))
        if self._personal is not None:
            probs = self._personal.predict_proba(x)[0]
            parts.append(_floored(dict(zip(self._personal.classes, probs))))
        if not parts:
            return uniform
        dist = {r: float(np.mean([p[r] for p in parts])) for r in REASONS}
        total = sum(dist.values())
        return {r: v / total for r, v in dist.items()}

    def _records(self) -> list[dict]:
        root = self.feedback.root
        if not root.exists():
            return []
        out = []
        for path in sorted(root.glob("*.jsonl")):
            with open(path, encoding="utf-8") as fh:
                out.extend(json.loads(line) for line in fh if line.strip())
        return out


def load_prior(path: Path) -> tuple[Prior | None, dict]:
    """The population prior and the learner settings stored with it, or (None, {})."""
    path = Path(path)
    if not path.exists():
        return None, {}
    data = json.loads(path.read_text(encoding="utf-8"))
    settings = {key: float(data[key]) for key in ("k", "alpha", "temperature") if key in data}
    return Prior.from_dict(data), settings


def _load_head(path: Path):
    """The population head, or None when it is missing or has not beaten chance."""
    path = Path(path)
    if not path.exists() or not _beats_chance(path.with_name("metrics.json")):
        return None
    import joblib
    bundle = joblib.load(path)   # written by scripts/train_reason.py on this machine; models/ is not shared
    return (bundle["scaler"], bundle["clf"], list(bundle["labels"]))


def _beats_chance(metrics_path: Path) -> bool:
    if not metrics_path.exists():
        return False
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    labels = metrics.get("labels") or []
    test = metrics.get("test") or {}
    if not labels or "balanced_accuracy" not in test:
        return False
    return test["balanced_accuracy"] >= 1.0 / len(labels) + MIN_GAIN_OVER_CHANCE


def _predict(head, x: np.ndarray) -> dict[str, float]:
    scaler, clf, labels = head
    probs = clf.predict_proba(scaler.transform(x))[0]
    return _floored(dict(zip(labels, probs)))


def _floored(probs: dict[str, float]) -> dict[str, float]:
    """A distribution over every reason with a small floor, so nothing is ever ruled out."""
    dist = {r: FLOOR for r in REASONS}
    for label, p in probs.items():
        if label in dist:
            dist[label] = max(FLOOR, float(p))
    total = sum(dist.values())
    return {r: v / total for r, v in dist.items()}
