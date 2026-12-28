"""Parent confirmations, the training data for the context-aware reason model.

After a cry the screen asks "What did your baby want?". The answer is stored
with the context the parent had entered, the model's own distribution and the
last few seconds of cry audio, as one JSON line plus one WAV per confirmation.
Audio is written only when the parent answers; nothing is stored otherwise.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from .context import REASONS, Context


ANSWERS = frozenset(REASONS) | {"unknown"}
SAFE_NAME = re.compile(r"^[a-z]+$")
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")   # episode ids like e12
SAFE_CLIP = re.compile(r"^[0-9]{8}-[0-9]{6}-[a-z]+(-[0-9]+)?\.wav$")   # clip names this store writes
MAX_CLIP_S = 10.0            # longest audio kept with one confirmation
MAX_EMBEDDING = 2048         # longest embedding stored
MAX_DIST_KEYS = 16


class FeedbackStore:
    def __init__(self, root: Path, max_clip_s: float = MAX_CLIP_S):
        self.root = Path(root)
        self.max_clip_s = max_clip_s

    def save(self, answer: str, context: Context, model_dist: dict[str, float],
             audio: np.ndarray | None, sr: int, embedding: np.ndarray | None = None,
             episode_id: str | None = None) -> dict:
        if not isinstance(answer, str) or answer not in ANSWERS or not SAFE_NAME.match(answer):
            raise ValueError("unknown answer")
        if embedding is not None and len(embedding) > MAX_EMBEDDING:
            raise ValueError("embedding too long")
        if episode_id is not None and not SAFE_ID.match(episode_id):
            raise ValueError("bad episode id")
        dist = {str(k)[:32]: round(float(v), 4) for k, v in list((model_dist or {}).items())[:MAX_DIST_KEYS]}
        self.root.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        record = {
            "time": stamp, "answer": answer, "context": context.to_dict(),
            "model_dist": dist, "audio": None,
            "context_features": [float(v) for v in context.features()],
            "embedding": [float(v) for v in embedding] if embedding is not None else None,
            "episode_id": episode_id,
        }
        if audio is not None and audio.size:
            clip = np.asarray(audio, dtype=np.float32)[-int(self.max_clip_s * sr):]
            wav = self.root / f"{stamp}-{answer}.wav"
            n = 1
            while wav.exists():                       # two confirmations in the same second
                n += 1
                wav = self.root / f"{stamp}-{answer}-{n}.wav"
            sf.write(wav, np.clip(np.nan_to_num(clip), -1.0, 1.0), sr)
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

    def last(self) -> dict | None:
        """The most recent confirmation, or None."""
        for path in sorted(self.root.glob("*.jsonl"), reverse=True) if self.root.exists() else []:
            lines = [line for line in open(path, encoding="utf-8") if line.strip()]
            if lines:
                return json.loads(lines[-1])
        return None

    def delete_last(self) -> dict | None:
        """Remove the most recent confirmation and its clip; returns the record or None."""
        if not self.root.exists():
            return None
        for path in sorted(self.root.glob("*.jsonl"), reverse=True):
            lines = [line for line in open(path, encoding="utf-8") if line.strip()]
            if not lines:
                path.unlink()
                continue
            record = json.loads(lines[-1])
            if len(lines) > 1:
                path.write_text("".join(lines[:-1]), encoding="utf-8")
            else:
                path.unlink()
            clip = record.get("audio")
            if clip and SAFE_CLIP.match(clip) and (self.root / clip).exists():
                (self.root / clip).unlink()
            return record
        return None

    def delete_all(self) -> dict:
        """Remove every confirmation record and clip. Returns what was removed."""
        removed = {"records": 0, "clips": 0}
        if not self.root.exists():
            return removed
        for path in self.root.glob("*.jsonl"):
            removed["records"] += sum(1 for line in open(path, encoding="utf-8") if line.strip())
            path.unlink()
        for path in self.root.glob("*.wav"):
            path.unlink()
            removed["clips"] += 1
        return removed

    def size_bytes(self) -> int:
        return sum(p.stat().st_size for p in self.root.glob("*") if p.is_file()) if self.root.exists() else 0

    def count(self) -> int:
        return sum(1 for f in self.root.glob("*.jsonl") for _ in open(f, encoding="utf-8")) \
            if self.root.exists() else 0
