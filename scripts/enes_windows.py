"""Cut EnesBabyCries1 bouts into fixed windows and keep the ones with cry energy.

Reads the bout manifest from enes_manifest.py, slides a window over each bout and
writes one row per kept window: file, start, end, cause, split, baby, rms_db.
Audio is not copied; training code reads the bout and slices by start and end.

Usage: python scripts/enes_windows.py <bouts-dir> <bouts.csv> <windows.csv>
       [--window 3.0] [--hop 1.5] [--min-db -40]
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf


def rms_db(x: np.ndarray) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(x * x) + 1e-12) + 1e-12))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("bouts")
    ap.add_argument("manifest")
    ap.add_argument("out")
    ap.add_argument("--window", type=float, default=3.0)
    ap.add_argument("--hop", type=float, default=1.5)
    ap.add_argument("--min-db", type=float, default=-40.0)
    args = ap.parse_args()

    with open(args.manifest, encoding="utf-8") as fh:
        bouts = list(csv.DictReader(fh))

    kept: list[dict] = []
    dropped = 0
    for row in bouts:
        audio, sr = sf.read(Path(args.bouts) / row["file"], dtype="float32")
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        win, hop = int(sr * args.window), int(sr * args.hop)
        for start in range(0, max(1, len(audio) - win + 1), hop):
            level = rms_db(audio[start : start + win])
            if level < args.min_db:
                dropped += 1
                continue
            kept.append({
                "file": row["file"], "start": round(start / sr, 3),
                "end": round((start + win) / sr, 3), "cause": row["cause"],
                "split": row["split"], "baby": row["baby"], "rms_db": round(level, 1),
            })

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(kept[0]))
        writer.writeheader()
        writer.writerows(kept)

    per_split: dict[str, Counter] = defaultdict(Counter)
    for r in kept:
        per_split[r["split"]][r["cause"]] += 1
    print(f"{len(kept)} windows kept, {dropped} quiet windows dropped -> {args.out}")
    for split in ("train", "val", "test"):
        print(f"  {split:5s} " + "  ".join(f"{k} {v}" for k, v in sorted(per_split[split].items())))


if __name__ == "__main__":
    main()
