"""Build the detector regression fixtures in tests/fixtures from ESC-10.

ESC-10 (the ten-class subset of ESC-50) is CC BY 3.0, so short excerpts can be
kept in the repository. Each clip is cut to its loudest 3 s, resampled to
16 kHz mono 16-bit, and listed in tests/fixtures/README.md with the original
attribution line from the ESC-50 LICENSE file.

Usage:
  python -X utf8 scripts/make_fixtures.py
"""

from __future__ import annotations

import csv
import os
import re
from pathlib import Path

import numpy as np

LAB = Path(os.environ.get("BABY_LAB", "C:/Users/ASUS/Desktop/baby-lab"))
ESC = LAB / "data" / "ESC-50" / "ESC-50-master"
OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SR = 16000
SECONDS = 3
# (category, how many clips, label for the test); first clips of fold 1 by file name
PICKS = (("crying_baby", 4, "cry"), ("dog", 1, "not"), ("rain", 1, "not"), ("sneezing", 1, "not"), ("clock_tick", 1, "not"),
         ("rooster", 1, "not"))


def loudest(audio: np.ndarray, sr: int) -> np.ndarray:
    n = SECONDS * sr
    if len(audio) <= n:
        return np.pad(audio, (0, n - len(audio)))
    hop = sr // 4
    energies = [(float(np.mean(audio[s : s + n] ** 2)), s) for s in range(0, len(audio) - n + 1, hop)]
    start = max(energies)[1]
    return audio[start : start + n]


def main() -> None:
    import soundfile as sf
    from scipy.signal import resample_poly

    OUT.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(open(ESC / "meta" / "esc50.csv", encoding="utf-8")))
    licence = (ESC / "LICENSE").read_text(encoding="utf-8", errors="replace")
    lines = ["# Detector regression fixtures", "",
             "Three-second excerpts from the ESC-10 subset of ESC-50 (K. J. Piczak, ESC: Dataset for",
             "Environmental Sound Classification, ACM Multimedia 2015), licensed CC BY 3.0, resampled to",
             "16 kHz mono. Rebuilt by `python -X utf8 scripts/make_fixtures.py`.", "",
             "| File | Label | Source clip |", "| --- | --- | --- |"]
    for category, count, label in PICKS:
        picked, seen = [], set()
        for r in sorted(rows, key=lambda r: r["filename"]):
            if r["category"] == category and r["esc10"] == "True" and r["fold"] == "1" and r["src_file"] not in seen:
                seen.add(r["src_file"])
                picked.append(r)
        for r in picked[:count]:
            name = r["filename"]
            audio, sr = sf.read(ESC / "audio" / name, dtype="float32")
            if audio.ndim > 1:
                audio = audio.mean(axis=1)
            audio = loudest(audio, sr)
            from math import gcd
            g = gcd(SR, sr)
            audio = resample_poly(audio, SR // g, sr // g).astype(np.float32)
            target = OUT / f"{label}_{category}_{r['src_file']}.wav"
            sf.write(target, np.clip(audio, -1, 1), SR, subtype="PCM_16")
            stem = re.escape(f"{r['fold']}-{r['src_file']}-{r['take']}.ogg")
            m = re.search(rf"\[{stem}\]: (.*)", licence)
            lines.append(f"| `{target.name}` | {label} | {name}: {m.group(1).strip() if m else 'see ESC-50 LICENSE'} |")
            print(target.name, f"{target.stat().st_size / 1024:.0f} KB")
    (OUT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
