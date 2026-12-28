"""Cry detectors.

ClapDetector scores a rolling window of recent audio with the CLAP model
(laion/clap-htsat-unfused): zero-shot, the probability that the window sounds
like a crying baby rather than any of the other prompts; with the shipped
head (models/detector, built by scripts/detector_round2.py), a logistic
layer on the same embedding plus that zero-shot mass, trained with
band-limited copies and FSD50K animal and outdoor negatives so 8 kHz phone
recordings are heard too. On hoyyu1 household negatives it reaches AUC 0.99
(research/detection-eval.md) at 0.3 s per 5 s clip on CPU.

The weights are shared by every connection and loaded once (at server start,
or on first use); the rolling buffer is per connection, so `fresh()` gives a
detector for a new connection that shares the weights but hears only its own
audio. Inference runs behind a lock, one window at a time, with BT_THREADS
torch threads (default 2) so the machine stays usable. The evaluation
scripts use the same `embed`, `score` and `text_embeddings` methods, so there
is one code path from audio to probability.
"""

from __future__ import annotations

import os
import threading
from collections import deque
from pathlib import Path

import numpy as np

from .features import WindowFeatures, rms_db

MODEL_ID = "laion/clap-htsat-unfused"
# Cry prompts by intensity; their share of the softmax mass is the cry probability
# and their mix gives a model-based arousal level for the stress estimate.
LEVELS = (
    (0.3, ("an infant fussing and whimpering", "a newborn baby whining softly")),
    (0.65, ("an infant crying", "a newborn baby crying loudly")),
    (1.0, ("an infant screaming and crying", "a newborn baby screaming hysterically")),
)
CRY_PROMPTS = tuple(p for _, prompts in LEVELS for p in prompts)
# Contrastive prompt pairs for the arousal estimate (docs/STRESS.md): the
# probability of the second prompt against the first, from the same audio
# embedding, is one component of the cry intensity. Fixed before the Fauchon
# evaluation; scaled with EnesBabyCries1 percentiles in roughness.py.
AROUSAL_PAIRS = {
    "rough_prompt": ("a clear, smooth, melodic baby cry", "a harsh, hoarse, rough baby cry"),
    "distress_prompt": ("a baby crying calmly", "a baby crying in extreme distress"),
}
# Everything a home microphone hears that is not the baby. Cats, laughter,
# coughing and adult voices need their own prompts or they take the cry mass
# (research/detection-eval.md).
OTHER_PROMPTS = (
    "silence", "a quiet room", "people talking", "a television playing",
    "a dog barking", "a cat meowing", "a baby laughing", "a baby babbling happily",
    "music playing", "white noise", "a person coughing", "a door closing",
    "a vacuum cleaner running", "a hair dryer blowing", "an engine running",
    "a washing machine", "rain and wind", "a kettle whistling",
    "a cat meowing loudly", "a kitten mewing", "a cat yowling", "a person laughing", "a child laughing",
    "a person coughing and sneezing", "a person breathing heavily", "a person snoring", "an adult crying",
    "a woman screaming", "a child talking", "a baby cooing", "footsteps", "birds chirping", "a car horn",
    "a phone ringing", "an alarm beeping", "a toilet flushing", "a blender running", "brushing teeth",
    "a person drinking", "clapping hands",
)
CLAP_SR = 48000
# Decision threshold on the smoothed cry probability and the level below which
# a window counts as silence without asking the model; both set from the
# hoyyu1 evaluation in research/detection-eval.md.
THRESHOLD = 0.5
SILENCE_DB = -55.0
# Windows above the gate can be scaled to this RMS level before CLAP so quiet
# phone recordings are heard like close ones; None leaves the level alone.
TARGET_DB: float | None = None
# Supervised head on [embedding, zero-shot cry mass], built by
# scripts/detector_round2.py (`ship`); used only when its metrics.json says it
# passed the ship rule. BT_DETECTOR_HEAD=off disables it, or points elsewhere.
HEAD_PATH = Path(__file__).resolve().parents[3] / "models" / "detector" / "head.joblib"
HEAD_FEATURES = "embedding+mass"
DEFAULT_THREADS = 2


def level_normalise(window: np.ndarray, target_db: float | None) -> np.ndarray:
    """Scale a window to `target_db` RMS (clipped to full scale); unchanged when None."""
    if target_db is None:
        return window
    level = rms_db(window)
    if level < SILENCE_DB:
        return window
    gain = 10 ** ((target_db - level) / 20.0)
    return np.clip(window * gain, -1.0, 1.0).astype(np.float32)


def torch_threads() -> int:
    """Torch CPU threads for inference, from BT_THREADS (default 2)."""
    try:
        return max(1, int(os.environ.get("BT_THREADS", DEFAULT_THREADS)))
    except ValueError:
        return DEFAULT_THREADS


class ClapWeights:
    """The CLAP model, processor and prompt embeddings, shared and loaded once."""

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        self.processor = None
        self.text_embeds = None
        self.pair_embeds = None          # {name: (2, dim) tensor} for AROUSAL_PAIRS
        self._head = None                # (sklearn pipeline, threshold) when a head ships
        self._head_checked = False
        self.error: str | None = None
        self.lock = threading.Lock()

    @property
    def ready(self) -> bool:
        return self.model is not None

    @property
    def head(self):
        """The shipped head, read from disk on first use so the threshold is known before the weights load."""
        if not self._head_checked:
            self._head = load_head()
            self._head_checked = True
        return self._head

    @head.setter
    def head(self, value) -> None:
        self._head = value
        self._head_checked = True

    def load(self) -> None:
        """Load the weights; safe to call from several threads, loads once.

        Raises RuntimeError with a plain message when the weights cannot be
        loaded (not downloaded, no network, broken cache); the message is also
        kept in `error` for /api/health.
        """
        with self.lock:
            if self.model is not None:
                return
            try:
                import torch
                from transformers import ClapModel, ClapProcessor

                torch.set_num_threads(torch_threads())
                processor = ClapProcessor.from_pretrained(MODEL_ID)
                model = ClapModel.from_pretrained(MODEL_ID).eval().to(self.device)
                self.text_embeds = self._text_embeddings(processor, model, CRY_PROMPTS + OTHER_PROMPTS)
                self.pair_embeds = {name: self._text_embeddings(processor, model, pair)
                                    for name, pair in AROUSAL_PAIRS.items()}
                self.processor, self.model = processor, model
                self.error = None
            except Exception as exc:  # noqa: BLE001 - any failure here is "detector unavailable"
                self.error = _describe_load_failure(exc)
                raise RuntimeError(self.error) from exc

    @staticmethod
    def _text_embeddings(processor, model, prompts: tuple[str, ...]):
        import torch

        with torch.no_grad():
            text = processor(text=list(prompts), return_tensors="pt", padding=True)
            embeds = _tensor(model.get_text_features(**text))
        return embeds / embeds.norm(dim=-1, keepdim=True)

    def text_embeddings(self, prompts: tuple[str, ...]):
        """Unit-norm CLAP text embeddings, one row per prompt."""
        self.load()
        with self.lock:
            return self._text_embeddings(self.processor, self.model, prompts)

    def embed(self, window: np.ndarray) -> np.ndarray:
        """CLAP audio embedding of one 48 kHz window."""
        import torch

        self.load()
        with self.lock:
            inputs = self.processor(audio=window, sampling_rate=CLAP_SR, return_tensors="pt")
            with torch.no_grad():
                audio_embed = _tensor(self.model.get_audio_features(**inputs))
            return audio_embed.squeeze(0).numpy().copy()

    def score(self, embedding: np.ndarray, text_embeds=None, levels=LEVELS) -> tuple[float, float | None]:
        """Cry probability and arousal (fuss / cry / scream mix) from an audio embedding.

        `text_embeds` rows must be the level prompts in order, then the other
        prompts; the default is the shipped prompt set.
        """
        import torch

        self.load()
        text_embeds = self.text_embeds if text_embeds is None else text_embeds
        audio = torch.as_tensor(np.asarray(embedding, dtype=np.float32))[None, :]
        audio = audio / audio.norm(dim=-1, keepdim=True)
        with torch.no_grad():
            logits = (audio @ text_embeds.T) * self.model.logit_scale_a.exp()
            probs = logits.softmax(dim=-1).squeeze(0).numpy()
        n_cry = sum(len(prompts) for _, prompts in levels)
        cry_mass = float(probs[:n_cry].sum())
        arousal = None
        if cry_mass > 1e-6:
            i = 0
            weighted = 0.0
            for weight, prompts in levels:
                weighted += weight * float(probs[i : i + len(prompts)].sum())
                i += len(prompts)
            arousal = weighted / cry_mass
        return cry_mass, arousal

    def pair_scores(self, embedding: np.ndarray, pairs=None) -> dict[str, float]:
        """Probability of the second prompt of each arousal pair, 0..1, from an audio embedding.

        A two-way softmax at the model's own temperature, so the number is the
        same whatever other prompts the detector carries.
        """
        import torch

        self.load()
        pairs = self.pair_embeds if pairs is None else pairs
        audio = torch.as_tensor(np.asarray(embedding, dtype=np.float32))[None, :]
        audio = audio / audio.norm(dim=-1, keepdim=True)
        out = {}
        with torch.no_grad():
            scale = self.model.logit_scale_a.exp()
            for name, text in pairs.items():
                logits = (audio @ text.T) * scale
                out[name] = float(logits.softmax(dim=-1)[0, 1])
        return out

    def probability(self, embedding: np.ndarray) -> tuple[float, float | None]:
        """Cry probability as the app reports it: the head when one ships, else the zero-shot mass."""
        cry_mass, arousal = self.score(embedding)
        if self.head is None:
            return cry_mass, arousal
        pipeline, _ = self.head
        x = np.concatenate([np.asarray(embedding, dtype=np.float32), [cry_mass]])[None, :]
        return float(pipeline.predict_proba(x)[0, 1]), arousal


def load_head(path: Path | None = None):
    """The shipped detection head and its threshold, or None.

    Reads metrics.json next to the weights and refuses a head whose "ships"
    flag is false, so an experiment left in models/ cannot change the app.
    The bundle must be built on the features `probability` computes
    (`HEAD_FEATURES`); any other kind is refused for the same reason.
    """
    setting = os.environ.get("BT_DETECTOR_HEAD", "")
    if setting.lower() == "off":
        return None
    path = Path(setting) if setting and path is None else (path or HEAD_PATH)
    metrics = path.with_name("metrics.json")
    if not path.exists() or not metrics.exists():
        return None
    import json

    info = json.loads(metrics.read_text(encoding="utf-8"))
    if not info.get("ships"):
        return None
    import joblib

    # The bundle is written locally by scripts/detector_round2.py under models/,
    # which is outside git; it is not fetched from anywhere.
    bundle = joblib.load(path)
    if bundle.get("features") != HEAD_FEATURES:
        return None
    return bundle["head"], float(bundle.get("threshold", info.get("threshold", THRESHOLD)))


class ClapDetector:
    """Zero-shot cry probability over the last `window_s` seconds of one connection."""

    def __init__(self, window_s: float = 5.0, threshold: float | None = None, device: str = "cpu",
                 weights: ClapWeights | None = None):
        self.window_s = window_s
        self._threshold = threshold
        self.device = device
        self.weights = weights or ClapWeights(device)
        self._buffer: deque = deque()
        self._buffered = 0
        self.last_arousal: float | None = None   # 0..1 from the fuss/cry/scream mix
        self.last_pairs: dict[str, float] | None = None   # AROUSAL_PAIRS scores of the window
        self.last_embedding: np.ndarray | None = None   # CLAP audio embedding of the window

    # --- shared weights -----------------------------------------------------
    @property
    def threshold(self) -> float:
        """Explicit value if given, else the shipped head's, else THRESHOLD."""
        if self._threshold is not None:
            return self._threshold
        if self.weights.head is not None:
            return self.weights.head[1]
        return THRESHOLD

    @property
    def ready(self) -> bool:
        return self.weights.ready

    @property
    def error(self) -> str | None:
        return self.weights.error

    def load(self) -> None:
        self.weights.load()

    def fresh(self) -> "ClapDetector":
        """A detector for a new connection: same weights, empty rolling buffer."""
        return ClapDetector(self.window_s, self._threshold, self.device, weights=self.weights)

    def text_embeddings(self, prompts: tuple[str, ...]):
        return self.weights.text_embeddings(prompts)

    def embed(self, window: np.ndarray, sr: int) -> np.ndarray:
        """CLAP audio embedding of one window at any sample rate."""
        from scipy.signal import resample_poly

        if sr != CLAP_SR:
            window = resample_poly(window, CLAP_SR, sr).astype(np.float32)
        return self.weights.embed(window)

    def score(self, embedding: np.ndarray, text_embeds=None, levels=LEVELS) -> tuple[float, float | None]:
        return self.weights.score(embedding, text_embeds, levels)

    # --- per-connection state -----------------------------------------------
    def _push(self, audio: np.ndarray, sr: int) -> np.ndarray:
        self._buffer.append(np.asarray(audio, dtype=np.float32))
        self._buffered += len(audio)
        limit = int(self.window_s * sr)
        while self._buffered - len(self._buffer[0]) >= limit and len(self._buffer) > 1:
            self._buffered -= len(self._buffer.popleft())
        return np.concatenate(list(self._buffer))[-limit:]

    def absorb(self, audio: np.ndarray, sr: int) -> None:
        """Add audio to the rolling window without scoring it (a skipped window)."""
        self._push(audio, sr)

    def cry_probability(self, audio: np.ndarray, sr: int, feats: WindowFeatures) -> float:
        if not self.weights.ready:
            self.weights.load()
        window = self._push(audio, sr)
        # Gate on the current second as well as the rolling window: once the
        # room is quiet the window still holds the cry for up to 5 s, and that
        # overhang would be shown and counted as crying.
        if feats.rms_db < SILENCE_DB or rms_db(window) < SILENCE_DB:
            self.last_embedding = None
            return 0.0
        self.last_embedding = self.embed(level_normalise(window, TARGET_DB), sr)
        probability, arousal = self.weights.probability(self.last_embedding)
        if arousal is not None:
            self.last_arousal = arousal
        self.last_pairs = self.weights.pair_scores(self.last_embedding)
        return probability


def _describe_load_failure(exc: Exception) -> str:
    text = f"{type(exc).__name__}: {exc}".splitlines()[0][:300]
    if "offline" in text.lower() or "connect" in text.lower() or "not found" in text.lower() \
            or "does not appear" in text.lower() or "HF_HOME" in text or "cache" in text.lower():
        hint = (f" The CLAP weights ({MODEL_ID}) are not in the local cache and could not be downloaded. "
                "Point HF_HOME at a folder that holds them, or run once with network access.")
    else:
        hint = ""
    return f"Cry detector unavailable. {text}.{hint}"


def _tensor(out):
    """Transformers 5 returns an output object from the CLAP feature functions."""
    if hasattr(out, "pooler_output") and out.pooler_output is not None:
        return out.pooler_output
    if hasattr(out, "last_hidden_state"):
        return out.last_hidden_state
    return out


def make_detector(name: str | None = None):
    """Detector by name: "clap" or "heuristic" (default from BT_DETECTOR)."""
    from .pipeline import HeuristicDetector

    name = (name or os.environ.get("BT_DETECTOR", "heuristic")).lower()
    if name == "clap":
        return ClapDetector()
    return HeuristicDetector()
