"""Cry detectors.

ClapDetector scores a rolling window of recent audio with the CLAP model
(laion/clap-htsat-unfused) zero-shot: the probability that the window sounds
like a crying baby rather than any of the other prompts. In the evaluation it
reached AUC 0.99 to 1.00 against hard negatives at 0.3 s per 5 s clip on CPU.

The weights are shared by every connection and loaded once (at server start,
or on first use); the rolling buffer is per connection, so `fresh()` gives a
detector for a new connection that shares the weights but hears only its own
audio. Inference runs behind a lock, one window at a time, with BT_THREADS
torch threads (default 2) so the machine stays usable.
"""

from __future__ import annotations

import os
import threading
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
DEFAULT_THREADS = 2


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
        self.error: str | None = None
        self.lock = threading.Lock()

    @property
    def ready(self) -> bool:
        return self.model is not None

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
                with torch.no_grad():
                    text = processor(text=list(CRY_PROMPTS + OTHER_PROMPTS), return_tensors="pt", padding=True)
                    embeds = _tensor(model.get_text_features(**text))
                self.text_embeds = embeds / embeds.norm(dim=-1, keepdim=True)
                self.processor, self.model = processor, model
                self.error = None
            except Exception as exc:  # noqa: BLE001 - any failure here is "detector unavailable"
                self.error = _describe_load_failure(exc)
                raise RuntimeError(self.error) from exc

    def score(self, window: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Audio embedding and prompt probabilities for one 48 kHz window."""
        import torch

        with self.lock:
            inputs = self.processor(audio=window, sampling_rate=CLAP_SR, return_tensors="pt")
            with torch.no_grad():
                audio_embed = _tensor(self.model.get_audio_features(**inputs))
                embedding = audio_embed.squeeze(0).numpy().copy()
                audio_embed = audio_embed / audio_embed.norm(dim=-1, keepdim=True)
                logits = (audio_embed @ self.text_embeds.T) * self.model.logit_scale_a.exp()
                probs = logits.softmax(dim=-1).squeeze(0).numpy()
        return embedding, probs


class ClapDetector:
    """Zero-shot cry probability over the last `window_s` seconds of one connection."""

    def __init__(self, window_s: float = 5.0, threshold: float = 0.5, device: str = "cpu",
                 weights: ClapWeights | None = None):
        self.window_s = window_s
        self.threshold = threshold
        self.device = device
        self.weights = weights or ClapWeights(device)
        self._buffer: deque = deque()
        self._buffered = 0
        self.last_arousal: float | None = None   # 0..1 from the fuss/cry/scream mix
        self.last_embedding: np.ndarray | None = None   # CLAP audio embedding of the window

    # --- shared weights -----------------------------------------------------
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
        return ClapDetector(self.window_s, self.threshold, self.device, weights=self.weights)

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
        from scipy.signal import resample_poly

        if not self.weights.ready:
            self.weights.load()
        window = self._push(audio, sr)
        if feats.rms_db < -55 and len(self._buffer) == 1:
            return 0.0
        if sr != CLAP_SR:
            window = resample_poly(window, CLAP_SR, sr).astype(np.float32)
        self.last_embedding, probs = self.weights.score(window)
        cry_mass = float(probs[: len(CRY_PROMPTS)].sum())
        if cry_mass > 1e-6:
            i = 0
            weighted = 0.0
            for weight, prompts in LEVELS:
                weighted += weight * float(probs[i : i + len(prompts)].sum())
                i += len(prompts)
            self.last_arousal = weighted / cry_mass
        return cry_mass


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
