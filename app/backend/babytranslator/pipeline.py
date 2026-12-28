"""Analysis pipeline: detector, reason classifier and stress estimator.

Each stage is a small class with one method so the heuristic placeholders can be
swapped for trained models without touching the server. The placeholders are
tuned on simple acoustic facts: an infant cry is loud, strongly harmonic and has
a fundamental frequency of roughly 250 to 700 Hz.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Protocol

import numpy as np

from .context import REASONS, Context
from .features import WindowFeatures, extract


@dataclass
class Analysis:
    t: float
    crying: bool
    cry_prob: float
    need: str | None
    need_conf: float
    need_dist: dict[str, float]
    mood: str
    stress: int
    level_db: float
    f0_hz: float
    context_known: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class Detector(Protocol):
    def cry_probability(self, audio: np.ndarray, sr: int, feats: WindowFeatures) -> float: ...


class ReasonClassifier(Protocol):
    def distribution(self, audio: np.ndarray, sr: int, context: np.ndarray) -> dict[str, float]: ...


class HeuristicDetector:
    """Loudness, harmonicity and pitch range. Replaced by a trained model later."""

    def __init__(self, min_db: float = -38.0, f_lo: float = 250.0, f_hi: float = 750.0):
        self.min_db = min_db
        self.f_lo = f_lo
        self.f_hi = f_hi

    def cry_probability(self, audio: np.ndarray, sr: int, feats: WindowFeatures) -> float:
        loud = _sigmoid((feats.rms_db - self.min_db) / 4.0)
        in_range = 1.0 if self.f_lo <= feats.f0_hz <= self.f_hi else 0.15
        harmonic = _sigmoid((feats.periodicity - 0.6) / 0.08)
        voiced = min(1.0, feats.voiced_ratio / 0.4)
        return float(loud * in_range * harmonic * voiced)


class UnknownReason:
    """Placeholder until the reason model is wired in (issue #6)."""

    def distribution(self, audio: np.ndarray, sr: int, context: np.ndarray) -> dict[str, float]:
        return {r: 1.0 / len(REASONS) for r in REASONS}


@dataclass
class StressEstimator:
    """Stress 0..100 from the last 30 s of cry activity.

    Three ingredients, each scaled 0..1 and weighted:
    - cry share: how much of the last 30 s was crying
    - pitch: higher and more variable fundamental means more arousal
    - loudness: louder cries score higher
    """

    history_s: int = 30
    _f0: deque = field(default_factory=lambda: deque(maxlen=30))
    _db: deque = field(default_factory=lambda: deque(maxlen=30))
    _cry: deque = field(default_factory=lambda: deque(maxlen=30))

    def update(self, crying: bool, feats: WindowFeatures) -> tuple[int, str]:
        self._cry.append(1.0 if crying else 0.0)
        if crying:
            self._f0.append(feats.f0_hz)
            self._db.append(feats.rms_db)
        cry_share = float(np.mean(self._cry)) if self._cry else 0.0
        if self._f0:
            f0_mean = float(np.mean(self._f0))
            f0_var = float(np.std(self._f0)) / (f0_mean + 1e-6)
            pitch_score = _clip01((f0_mean - 300.0) / 400.0) * 0.7 + _clip01(f0_var / 0.3) * 0.3
            loud_score = _clip01((float(np.mean(self._db)) + 30.0) / 25.0)
        else:
            pitch_score = loud_score = 0.0
        stress = 100.0 * (0.5 * cry_share + 0.3 * pitch_score + 0.2 * loud_score)
        if cry_share < 0.1:
            mood = "calm"
        elif stress < 45:
            mood = "fussy"
        else:
            mood = "distressed"
        return int(round(stress)), mood


class Pipeline:
    def __init__(self, detector: Detector | None = None,
                 reasons: ReasonClassifier | None = None,
                 sr: int = 16000, cry_threshold: float | None = None, smooth: int = 3):
        self.sr = sr
        self.detector = detector or HeuristicDetector()
        self.reasons = reasons or UnknownReason()
        self.stress = StressEstimator()
        self.cry_threshold = cry_threshold if cry_threshold is not None \
            else getattr(self.detector, "threshold", 0.5)
        self.context = Context()
        self._probs: deque = deque(maxlen=smooth)
        self._recent: deque = deque(maxlen=5)   # last five windows of audio
        self._t = 0.0

    def set_context(self, data: dict) -> None:
        self.context = Context.from_dict(data)

    def recent_audio(self) -> np.ndarray:
        """The last few seconds heard, for a confirmation record."""
        return np.concatenate(list(self._recent)) if self._recent else np.zeros(0, dtype=np.float32)

    def analyse(self, audio: np.ndarray) -> Analysis:
        audio = np.asarray(audio, dtype=np.float32)
        self._t += len(audio) / self.sr
        self._recent.append(audio)
        feats = extract(audio, self.sr)
        p = self.detector.cry_probability(audio, self.sr, feats)
        self._probs.append(p)
        p_smooth = float(np.mean(self._probs))
        crying = p_smooth >= self.cry_threshold
        stress, mood = self.stress.update(crying, feats)
        if crying:
            dist = self.reasons.distribution(audio, self.sr, self.context.features())
            need = max(dist, key=dist.get)
            conf = dist[need]
            if conf < 0.3:
                need = None
        else:
            dist, need, conf = {}, None, 0.0
        return Analysis(
            t=round(self._t, 1), crying=crying, cry_prob=round(p_smooth, 3),
            need=need, need_conf=round(conf, 3),
            need_dist={k: round(v, 3) for k, v in dist.items()},
            mood=mood, stress=stress,
            level_db=round(feats.rms_db, 1), f0_hz=round(feats.f0_hz),
            context_known=self.context.known(),
        )


def _sigmoid(z: float) -> float:
    return float(1.0 / (1.0 + np.exp(-z)))


def _clip01(v: float) -> float:
    return float(min(1.0, max(0.0, v)))
