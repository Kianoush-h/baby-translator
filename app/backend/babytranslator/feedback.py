"""Parent confirmations, the training data for the context-aware reason model.

After a cry the screen asks "What did your baby want?". The answer is stored
with the context the parent had entered, the model's own distribution and the
last few seconds of cry audio, as one JSON line plus one WAV per confirmation.
Audio is written only when the parent answers; nothing is stored otherwise.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from .context import REASONS, Context


class FeedbackStore:
    def __init__(self, root: Path):
        self.root = Path(root)

    def save(self, answer: str, context: Context, model_dist: dict[str, float],
             audio: np.ndarray | None, sr: int, embedding: np.ndarray | None = None,
             episode_id: str | None = None) -> dict:
        if answer not in REASONS and answer != "unknown":
            raise ValueError(f"unknown answer {answer!r}")
        self.root.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        record = {
            "time": stamp, "answer": answer, "context": context.to_dict(),
            "model_dist": model_dist, "audio": None,
            "context_features": [float(v) for v in context.features()],
            "embedding": [float(v) for v in embedding] if embedding is not None else None,
            "episode_id": episode_id,
        }
        if audio is not None and audio.size:
            wav = self.root / f"{stamp}-{answer}.wav"
            sf.write(wav, np.asarray(audio, dtype=np.float32), sr)
            record["audio"] = wav.name
        with open(self.root / f"{stamp[:8]}.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
        return record

    def records(self, day: str | None = None) -> list[dict]:
        """Confirmations of one day (YYYYMMDD, default today), oldest first."""
        day = day or time.strftime("%Y%m%d")
        path = self.root / f"{day}.jsonl"
        if not path.exists():
            return []
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def count(self) -> int:
        return sum(1 for f in self.root.glob("*.jsonl") for _ in open(f, encoding="utf-8")) \
            if self.root.exists() else 0
