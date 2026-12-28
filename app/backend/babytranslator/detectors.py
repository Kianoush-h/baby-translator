"""Cry detectors.

ClapDetector scores a rolling window of recent audio with the CLAP model
(laion/clap-htsat-unfused) zero-shot: the probability that the window sounds
like a crying baby rather than any of the other prompts. In the evaluation it
reached AUC 0.99 to 1.00 against hard negatives at 0.3 s per 5 s clip on CPU.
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
    (0.3, ("a baby fussing and whimpering", "a baby whining softly")),
    (0.65, ("a baby crying", "an infant crying loudly")),
    (1.0, ("a baby screaming and crying", "a baby screaming hysterically")),
)
CRY_PROMPTS = tuple(p for _, prompts in LEVELS for p in prompts)
OTHER_PROMPTS = (
    "silence", "a quiet room", "people talking", "a television playing",
    "a dog barking", "a cat meowing", "a baby laughing", "a baby babbling happily",
    "music playing", "white noise", "a person coughing", "a door closing",
    "a vacuum cleaner running", "a hair dryer blowing", "an engine running",
    "a washing machine", "rain and wind", "a kettle whistling",
)
CLAP_SR = 48000


class ClapDetector:
    """Zero-shot cry probability over the last `window_s` seconds."""

    def __init__(self, window_s: float = 5.0, threshold: float = 0.5, device: str = "cpu"):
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
        with torch.no_grad():
            text = self._processor(text=list(CRY_PROMPTS + OTHER_PROMPTS), return_tensors="pt", padding=True)
            embeds = _tensor(self._model.get_text_features(**text))
        self._text_embeds = embeds / embeds.norm(dim=-1, keepdim=True)

    def _push(self, audio: np.ndarray, sr: int) -> np.ndarray:
        self._buffer.append(np.asarray(audio, dtype=np.float32))
        self._buffered += len(audio)
        limit = int(self.window_s * sr)
        while self._buffered - len(self._buffer[0]) >= limit and len(self._buffer) > 1:
            self._buffered -= len(self._buffer.popleft())
        return np.concatenate(list(self._buffer))[-limit:]

    def cry_probability(self, audio: np.ndarray, sr: int, feats: WindowFeatures) -> float:
        import torch
        from scipy.signal import resample_poly

        if self._model is None:
            self._load()
        window = self._push(audio, sr)
        if feats.rms_db < -55 and len(self._buffer) == 1:
            return 0.0
        if sr != CLAP_SR:
            window = resample_poly(window, CLAP_SR, sr).astype(np.float32)
        inputs = self._processor(audio=window, sampling_rate=CLAP_SR, return_tensors="pt")
        with torch.no_grad():
            audio_embed = _tensor(self._model.get_audio_features(**inputs))
        self.last_embedding = audio_embed.squeeze(0).numpy().copy()
        audio_embed = audio_embed / audio_embed.norm(dim=-1, keepdim=True)
        logits = (audio_embed @ self._text_embeds.T) * self._model.logit_scale_a.exp()
        probs = logits.softmax(dim=-1).squeeze(0)
        cry_mass = float(probs[: len(CRY_PROMPTS)].sum().item())
        if cry_mass > 1e-6:
            i = 0
            weighted = 0.0
            for weight, prompts in LEVELS:
                weighted += weight * float(probs[i : i + len(prompts)].sum().item())
                i += len(prompts)
            self.last_arousal = weighted / cry_mass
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
