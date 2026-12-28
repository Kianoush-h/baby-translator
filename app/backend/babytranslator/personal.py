"""Shrunk class centroids: the personal reason learner.

A parent gives a handful of confirmations, far too few for a 521-weight
logistic regression. This learner keeps one centroid per reason in a space
standardised by a population prior (mean and within-class spread of cry
embeddings from other babies) and pulls each centroid from the population's
centroid for that reason toward the baby's own mean as confirmations arrive:

    centroid_c = (k * prior_c + n_c * mean_c) / (k + n_c)

`k` is the weight of the prior in confirmations; with k = 0 and no prior this
is a plain nearest-centroid classifier. The class prior is the baby's own
counts with `alpha` pseudo-counts, so a reason the parent never confirmed stays
rare. Scores are a diagonal Gaussian with a shared spread; `temperature`
scales the mean squared distance into log-odds so the shown confidence is
calibrated on held-out bouts (research/personal-model.md) rather than saturated.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

STD_FLOOR = 1e-3


@dataclass
class Prior:
    """Population statistics of the feature vector, from other babies' cries."""
    mean: np.ndarray
    std: np.ndarray
    centroids: dict[str, np.ndarray] = field(default_factory=dict)   # raw space, by label
    counts: dict[str, int] = field(default_factory=dict)

    @classmethod
    def identity(cls, dim: int) -> "Prior":
        return cls(np.zeros(dim, dtype=np.float32), np.ones(dim, dtype=np.float32))

    @classmethod
    def from_population(cls, x: np.ndarray, y: np.ndarray, identity_from: int | None = None,
                        keep_centroids: bool = True) -> "Prior":
        """Overall mean, pooled within-class standard deviation and class centroids.

        Dimensions from `identity_from` on (the context features, which the
        corpus does not vary) keep mean 0 and spread 1 so a parent's values
        enter unscaled.
        """
        x = np.asarray(x, dtype=np.float32)
        y = np.asarray(y)
        labels = sorted(set(y.tolist()))
        centroids = {lab: x[y == lab].mean(axis=0) for lab in labels}
        counts = {lab: int((y == lab).sum()) for lab in labels}
        within = np.concatenate([x[y == lab] - centroids[lab] for lab in labels]) if labels else x
        std = within.std(axis=0) if len(within) > 1 else np.ones(x.shape[1], dtype=np.float32)
        mean = x.mean(axis=0)
        std = np.maximum(std, STD_FLOOR).astype(np.float32)
        if identity_from is not None:
            mean[identity_from:] = 0.0
            std[identity_from:] = 1.0
        return cls(mean, std, centroids if keep_centroids else {}, counts)

    def standardise(self, x: np.ndarray) -> np.ndarray:
        return (np.asarray(x, dtype=np.float32) - self.mean) / self.std

    def to_dict(self) -> dict:
        return {"mean": self.mean.tolist(), "std": self.std.tolist(),
                "centroids": {k: v.tolist() for k, v in self.centroids.items()}, "counts": self.counts}

    @classmethod
    def from_dict(cls, d: dict) -> "Prior":
        return cls(np.asarray(d["mean"], dtype=np.float32), np.asarray(d["std"], dtype=np.float32),
                   {k: np.asarray(v, dtype=np.float32) for k, v in d.get("centroids", {}).items()},
                   {k: int(v) for k, v in d.get("counts", {}).items()})


class ShrunkCentroid:
    def __init__(self, classes: tuple[str, ...], prior: Prior | None = None, k: float = 4.0,
                 alpha: float = 1.0, temperature: float = 20.0):
        self.classes = tuple(classes)
        self.prior = prior
        self.k = float(k)
        self.alpha = float(alpha)
        self.temperature = float(temperature)
        self.centroids: np.ndarray | None = None      # (K, D) in standardised space
        self.log_prior: np.ndarray | None = None
        self.counts: np.ndarray | None = None

    def fit(self, x: np.ndarray, y) -> "ShrunkCentroid":
        x = np.asarray(x, dtype=np.float32)
        y = np.asarray(y)
        if x.ndim != 2:
            raise ValueError("x must be (n, dim)")
        prior = self.prior or Prior.identity(x.shape[1])
        z = prior.standardise(x) if len(x) else x
        k_classes, dim = len(self.classes), x.shape[1]
        centroids = np.zeros((k_classes, dim), dtype=np.float32)
        counts = np.zeros(k_classes, dtype=np.float32)
        for i, label in enumerate(self.classes):
            own = z[y == label] if len(x) else z
            n = len(own)
            counts[i] = n
            pop = prior.centroids.get(label)
            anchor = prior.standardise(pop[None, :])[0] if pop is not None else np.zeros(dim, dtype=np.float32)
            baby = own.mean(axis=0) if n else np.zeros(dim, dtype=np.float32)
            weight = self.k + n
            centroids[i] = anchor if weight == 0 else (self.k * anchor + n * baby) / weight
        self.centroids, self.counts = centroids, counts
        self.log_prior = np.log((counts + self.alpha) / (counts.sum() + self.alpha * k_classes))
        return self

    def scores(self, x: np.ndarray) -> np.ndarray:
        if self.centroids is None:
            raise RuntimeError("fit first")
        prior = self.prior or Prior.identity(self.centroids.shape[1])
        z = prior.standardise(np.atleast_2d(np.asarray(x, dtype=np.float32)))
        d2 = ((z[:, None, :] - self.centroids[None, :, :]) ** 2).mean(axis=2)
        return -0.5 * self.temperature * d2 + self.log_prior

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        s = self.scores(x)
        s = s - s.max(axis=1, keepdims=True)
        p = np.exp(s)
        return p / p.sum(axis=1, keepdims=True)

    def predict(self, x: np.ndarray) -> np.ndarray:
        return np.asarray(self.classes)[self.scores(x).argmax(axis=1)]
