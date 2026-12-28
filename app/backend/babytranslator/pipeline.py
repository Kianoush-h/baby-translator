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
from .roughness import am_roughness, measure, scaled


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
    learning: dict = field(default_factory=dict)
    frame: int = 0        # 1-based count of windows received on the connection
    dropped: int = 0      # windows skipped so far because the server was behind

    def to_dict(self) -> dict:
        return asdict(self)


class Detector(Protocol):
    def cry_probability(self, audio: np.ndarray, sr: int, feats: WindowFeatures) -> float: ...


class ReasonClassifier(Protocol):
    def distribution(self, audio: np.ndarray, sr: int, context: np.ndarray,
                     embedding: np.ndarray | None = None) -> dict[str, float]: ...


class HeuristicDetector:
    """Loudness, harmonicity and pitch range. Replaced by a trained model later.

    The loudness gate sits at -50 dBFS: a cry across the room arrives at -35 to
    -45 dBFS, and the pitch and harmonicity gates, not loudness, keep speech,
    television and noise out (docs/ROBUSTNESS.md).
    """

    def __init__(self, min_db: float = -50.0, f_lo: float = 250.0, f_hi: float = 750.0):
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

    def distribution(self, audio: np.ndarray, sr: int, context: np.ndarray,
                     embedding: np.ndarray | None = None) -> dict[str, float]:
        return {r: 1.0 / len(REASONS) for r in REASONS}


# Mood: a crying baby is "distressed" when the arousal, not the duration of
# the crying, is high. The arousal components are scaled so a cry at the
# EnesBabyCries1 median scores about 0.5 on each (docs/STRESS.md).
DISTRESSED_AROUSAL = 0.5
# The six arousal components, equal weight; the prompt pair components exist
# only with the CLAP detector, the index is the mean of what is available.
COMPONENTS = ("spread", "voiced_rough", "entropy", "am", "rough_prompt", "distress_prompt")


@dataclass
class StressEstimator:
    """Stress 0..100 and mood over the last 30 s. See docs/STRESS.md.

    Arousal is the mean of up to six components, each 0..1, over the cry
    windows of the last 30 s: pitch spread, voiced roughness, spectral entropy,
    amplitude-modulation roughness, and with the CLAP detector the two
    contrastive prompt pairs (rough versus smooth, distressed versus calm).
    Stress = 100 × (0.25 cry share + 0.75 arousal × min(1, 3 cry share)).
    """

    history_s: int = 30
    _f0: deque = field(default_factory=lambda: deque(maxlen=30))
    _db: deque = field(default_factory=lambda: deque(maxlen=30))
    _voiced: deque = field(default_factory=lambda: deque(maxlen=30))
    _cry: deque = field(default_factory=lambda: deque(maxlen=30))
    _model: deque = field(default_factory=lambda: deque(maxlen=30))
    _entropy: deque = field(default_factory=lambda: deque(maxlen=30))
    _am: deque = field(default_factory=lambda: deque(maxlen=30))
    _pairs: dict = field(default_factory=dict)   # name -> deque of pair scores

    def update(self, crying: bool, feats: WindowFeatures,
               model_arousal: float | None = None,
               rough: dict | None = None,
               pairs: dict[str, float] | None = None) -> tuple[int, str]:
        """Add one window. `rough` holds `entropy` and `am` (roughness.py), `pairs` the
        detector's prompt pair scores; both only matter when `crying`."""
        self._cry.append(1.0 if crying else 0.0)
        if crying:
            self._f0.append(feats.f0_hz)
            self._db.append(feats.rms_db)
            self._voiced.append(feats.voiced_ratio)
            if model_arousal is not None:
                self._model.append(model_arousal)
            if rough is not None:
                self._entropy.append(float(rough["entropy"]))
                self._am.append(float(rough["am"]))
            for name, value in (pairs or {}).items():
                self._pairs.setdefault(name, deque(maxlen=30)).append(float(value))
        cry_share = float(np.mean(self._cry)) if self._cry else 0.0
        arousal = self.arousal()
        stress = 100.0 * (0.25 * cry_share + 0.75 * arousal * min(1.0, cry_share * 3))
        if cry_share < 0.1:
            mood = "calm"
        elif arousal < DISTRESSED_AROUSAL:
            mood = "fussy"
        else:
            mood = "distressed"
        return int(round(stress)), mood

    def arousal(self) -> float:
        """Mean of the available components of COMPONENTS, 0 before any cry window."""
        parts = [v for k, v in self.components().items() if k in COMPONENTS and v is not None]
        return float(np.mean(parts)) if parts else 0.0

    def components(self) -> dict[str, float | None]:
        """Every ingredient 0..1 over the cry windows held; None when not measured.

        Includes the numbers that are not in the index (pitch height, loudness,
        burst rate, the fuss / cry / scream ladder) for the evaluation tables.
        """
        if not self._f0:
            return {k: None for k in COMPONENTS + ("pitch", "loud", "burst", "model")}
        f0 = np.array([f for f in self._f0 if f > 0]) if any(self._f0) else np.array([0.0])
        bursts = sum(1 for a, b in zip(list(self._cry)[:-1], list(self._cry)[1:]) if a == 0 and b == 1)
        out: dict[str, float | None] = {
            "spread": _clip01(float(np.percentile(f0, 75) - np.percentile(f0, 25)) / 250.0) if len(f0) > 1 else 0.0,
            # pain cries are rougher, less periodic (Fauchon set): the voiced share enters inverted
            "voiced_rough": _clip01(1.0 - float(np.mean(self._voiced)) / 0.7),
            "entropy": scaled("entropy", float(np.mean(self._entropy))) if self._entropy else None,
            "am": scaled("am", float(np.mean(self._am))) if self._am else None,
            "pitch": _clip01((float(np.median(f0)) - 300.0) / 400.0),
            "loud": _clip01((float(np.mean(self._db)) + 30.0) / 25.0),
            "burst": _clip01(bursts / 4.0),
            "model": float(np.mean(self._model)) if self._model else None,
        }
        for name in ("rough_prompt", "distress_prompt"):
            q = self._pairs.get(name)
            out[name] = scaled(name, float(np.mean(q))) if q else None
        return out


class Pipeline:
    def __init__(self, detector: Detector | None = None,
                 reasons: ReasonClassifier | None = None,
                 sr: int = 16000, cry_threshold: float | None = None, smooth: float = 3.0):
        self.sr = sr
        self.detector = detector or HeuristicDetector()
        self.reasons = reasons or UnknownReason()
        self.stress = StressEstimator()
        self.cry_threshold = cry_threshold if cry_threshold is not None \
            else getattr(self.detector, "threshold", 0.5)
        self.context = Context()
        self.smooth_s = float(smooth)           # seconds of audio the cry decision is averaged over
        self._probs: deque = deque()            # (probability, seconds) of the windows in that span
        self._recent: deque = deque(maxlen=5)   # last five windows of audio
        self._t = 0.0

    def set_context(self, data: dict) -> None:
        self.context = Context.from_dict(data)

    def last_embedding(self) -> np.ndarray | None:
        return getattr(self.detector, "last_embedding", None)

    def recent_audio(self) -> np.ndarray:
        """The last few seconds heard, for a confirmation record."""
        return np.concatenate(list(self._recent)) if self._recent else np.zeros(0, dtype=np.float32)

    def absorb(self, audio: np.ndarray) -> None:
        """Account for a window that was heard but not scored (the server was behind)."""
        audio = np.asarray(audio, dtype=np.float32)
        self._t += len(audio) / self.sr
        self._recent.append(audio)
        if hasattr(self.detector, "absorb"):
            self.detector.absorb(audio, self.sr)

    def _smoothed(self, p: float, seconds: float) -> float:
        """Duration-weighted mean probability over the last `smooth_s` seconds.

        Measured in seconds, not windows, so a long frame is not averaged with
        the frames before it: with 1 s windows this is the usual 3-window mean,
        with 5 s frames each frame decides for itself.
        """
        self._probs.append((p, max(seconds, 1e-6)))
        while len(self._probs) > 1 and sum(s for _, s in self._probs) - self._probs[0][1] >= self.smooth_s:
            self._probs.popleft()
        total = sum(s for _, s in self._probs)
        return float(sum(q * s for q, s in self._probs) / total)

    def analyse(self, audio: np.ndarray, skipped: list[np.ndarray] | None = None) -> Analysis:
        skipped_s = 0.0
        for old in skipped or ():
            self.absorb(old)
            skipped_s += len(old) / self.sr
        audio = np.asarray(audio, dtype=np.float32)
        self._t += len(audio) / self.sr
        self._recent.append(audio)
        feats = extract(audio, self.sr)
        p = self.detector.cry_probability(audio, self.sr, feats)
        # the score stands for the window and the skipped audio before it
        p_smooth = self._smoothed(p, len(audio) / self.sr + skipped_s)
        crying = p_smooth >= self.cry_threshold
        rough = None
        if crying:
            rough = {"entropy": measure(audio, self.sr).entropy, "am": am_roughness(audio, self.sr)}
        stress, mood = self.stress.update(crying, feats, getattr(self.detector, "last_arousal", None),
                                          rough, getattr(self.detector, "last_pairs", None))
        if crying:
            dist = self.reasons.distribution(audio, self.sr, self.context.features(),
                                             getattr(self.detector, "last_embedding", None))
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
            learning=self.reasons.status() if hasattr(self.reasons, "status") else {},
        )


def _sigmoid(z: float) -> float:
    return float(1.0 / (1.0 + np.exp(-z)))


def _clip01(v: float) -> float:
    return float(min(1.0, max(0.0, v)))
