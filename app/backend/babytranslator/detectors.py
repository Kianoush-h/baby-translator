"""Cry detectors.

ClapDetector scores a rolling window of recent audio with the CLAP model
(laion/clap-htsat-unfused) zero-shot: the probability that the window sounds
like a crying baby rather than any of the other prompts. On hoyyu1 household
negatives it reaches AUC 0.99 (research/detection-eval.md) at 0.3 s per 5 s
clip on CPU.
The model is loaded on first use so the server starts fast and tests do not
need it.
"""

from __future__ import annotations

import os
from collections import deque

import numpy as np

from .features import WindowFeatures

MODEL_ID = "laion/clap-htsat-unfused"
# Cry prompts by intensity; their share of the softmax mass is the cry probability
# and their mix gives a model-based arousal level for the stress estimate.
LEVELS = (
    (0.3, ("an infant fussing and whimpering", "a newborn baby whining softly")),
    (0.65, ("an infant crying", "a newborn baby crying loudly")),
    (1.0, ("an infant screaming and crying", "a newborn baby screaming hysterically")),
)
CRY_PROMPTS = tuple(p for _, prompts in LEVELS for p in prompts)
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


class ClapDetector:
    """Zero-shot cry probability over the last `window_s` seconds."""

    def __init__(self, window_s: float = 5.0, threshold: float = THRESHOLD, device: str = "cpu"):
        self.window_s = window_s
        self.threshold = threshold
        self.device = device
        self._buffer: deque = deque()
        self._buffered = 0
        self._model = None
        self._processor = None
        self._text_embeds = None
        self.last_arousal: float | None = None   # 0..1 from the fuss/cry/scream mix
        self.last_embedding: np.ndarray | None = None   # CLAP audio embedding of the window

    def _load(self) -> None:
        import torch
        from transformers import ClapModel, ClapProcessor

        torch.set_num_threads(int(os.environ.get("BT_THREADS", "2")))
        self._processor = ClapProcessor.from_pretrained(MODEL_ID)
        self._model = ClapModel.from_pretrained(MODEL_ID).eval().to(self.device)
        self._text_embeds = self.text_embeddings(CRY_PROMPTS + OTHER_PROMPTS)

    def text_embeddings(self, prompts: tuple[str, ...]):
        """Unit-norm CLAP text embeddings, one row per prompt."""
        import torch

        if self._model is None:
            self._load()
        with torch.no_grad():
            text = self._processor(text=list(prompts), return_tensors="pt", padding=True)
            embeds = _tensor(self._model.get_text_features(**text))
        return embeds / embeds.norm(dim=-1, keepdim=True)

    def _push(self, audio: np.ndarray, sr: int) -> np.ndarray:
        self._buffer.append(np.asarray(audio, dtype=np.float32))
        self._buffered += len(audio)
        limit = int(self.window_s * sr)
        while self._buffered - len(self._buffer[0]) >= limit and len(self._buffer) > 1:
            self._buffered -= len(self._buffer.popleft())
        return np.concatenate(list(self._buffer))[-limit:]

    def embed(self, window: np.ndarray, sr: int) -> np.ndarray:
        """CLAP audio embedding of one window (any sample rate)."""
        import torch
        from scipy.signal import resample_poly

        if self._model is None:
            self._load()
        if sr != CLAP_SR:
            window = resample_poly(window, CLAP_SR, sr).astype(np.float32)
        inputs = self._processor(audio=window, sampling_rate=CLAP_SR, return_tensors="pt")
        with torch.no_grad():
            audio_embed = _tensor(self._model.get_audio_features(**inputs))
        return audio_embed.squeeze(0).numpy().copy()

    def score(self, embedding: np.ndarray, text_embeds=None, levels=LEVELS) -> tuple[float, float | None]:
        """Cry probability and arousal (fuss / cry / scream mix) from an audio embedding.

        `text_embeds` rows must be the level prompts in order, then the other
        prompts; the default is the detector's own prompt set.
        """
        import torch

        if self._model is None:
            self._load()
        text_embeds = self._text_embeds if text_embeds is None else text_embeds
        audio = torch.as_tensor(np.asarray(embedding, dtype=np.float32))[None, :]
        audio = audio / audio.norm(dim=-1, keepdim=True)
        logits = (audio @ text_embeds.T) * self._model.logit_scale_a.exp()
        probs = logits.softmax(dim=-1).squeeze(0)
        n_cry = sum(len(prompts) for _, prompts in levels)
        cry_mass = float(probs[:n_cry].sum().item())
        arousal = None
        if cry_mass > 1e-6:
            i = 0
            weighted = 0.0
            for weight, prompts in levels:
                weighted += weight * float(probs[i : i + len(prompts)].sum().item())
                i += len(prompts)
            arousal = weighted / cry_mass
        return cry_mass, arousal

    def cry_probability(self, audio: np.ndarray, sr: int, feats: WindowFeatures) -> float:
        from .features import rms_db

        window = self._push(audio, sr)
        if rms_db(window) < SILENCE_DB:
            self.last_embedding = None
            return 0.0
        self.last_embedding = self.embed(window, sr)
        cry_mass, arousal = self.score(self.last_embedding)
        if arousal is not None:
            self.last_arousal = arousal
        return cry_mass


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
