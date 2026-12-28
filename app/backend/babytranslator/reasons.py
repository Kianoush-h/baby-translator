"""Cry reason: a personal model learnt from the parent's confirmations.

Across babies the cause of a cry is not audible (research/reason-experiments.md),
so a population head is used only if it has beaten chance on held-out babies,
which the current one has not. Each confirmation the parent gives is stored
with the CLAP embedding of the cry and the context features; once enough of
them exist for at least two reasons, a personal head is fitted on them (and
blended with the population head when one qualifies). The screen is told how
far the learning has come so the answer is never presented as more than it is.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .context import REASONS
from .feedback import FeedbackStore

FLOOR = 0.02
# A population head is used only when its held-out balanced accuracy, stored
# by scripts/train_reason.py next to the weights, beats chance by this margin.
# The CLAP head on EnesBabyCries1 scores 0.30 on unseen babies against a
# chance of 0.33 (research/reason-experiments.md), so by default none is used.
MIN_GAIN_OVER_CHANCE = 0.05


class PersonalReasonModel:
    def __init__(self, feedback: FeedbackStore, population_path: Path | None = None,
                 min_confirmations: int = 10):
        self.feedback = feedback
        self.min_confirmations = min_confirmations
        self.population = _load_head(population_path) if population_path else None
        self._personal = None
        self._fitted_on = -1
        self.refresh()

    # --- learning -----------------------------------------------------------
    def refresh(self) -> None:
        """Refit the personal head when new confirmations have arrived."""
        records = self._records()
        if len(records) == self._fitted_on:
            return
        self._fitted_on = len(records)
        self._personal = None
        usable = [r for r in records if r.get("embedding") and r["answer"] in REASONS]
        classes = {r["answer"] for r in usable}
        if len(usable) < self.min_confirmations or len(classes) < 2:
            return
        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler

        x = np.array([r["embedding"] + r.get("context_features", []) for r in usable], dtype=np.float32)
        y = np.array([r["answer"] for r in usable])
        scaler = StandardScaler().fit(x)
        clf = LogisticRegression(max_iter=2000, class_weight="balanced").fit(scaler.transform(x), y)
        self._personal = (scaler, clf, list(clf.classes_))

    def status(self) -> dict:
        return {"confirmations": self._fitted_on if self._fitted_on >= 0 else 0,
                "needed": self.min_confirmations, "personal": self._personal is not None,
                "population": self.population is not None}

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
            parts.append(_predict(self._personal, x))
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


def _load_head(path: Path):
    """The population head, or None when it is missing or has not beaten chance."""
    path = Path(path)
    if not path.exists() or not _beats_chance(path.with_name("metrics.json")):
        return None
    import joblib
    bundle = joblib.load(path)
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
    dist = {r: FLOOR for r in REASONS}
    for label, p in zip(labels, probs):
        if label in dist:
            dist[label] = max(FLOOR, float(p))
    total = sum(dist.values())
    return {r: v / total for r, v in dist.items()}
