"""Measure end-to-end latency of the live WebSocket path.

Sends one-second windows of real cry audio at one-second intervals, exactly as
the browser does, and times every answer. Latency is measured per analysed
window (answer received minus window sent); the gap between windows sent and
answers received shows whether the server keeps up.

    python scripts/ws_latency.py --port 8783 --windows 60
    python scripts/ws_latency.py --port 8783 --clips "C:/path/to/ESC-50-master"

Needs the `websockets`, `soundfile` and `scipy` packages (all in the app venv).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np

SR = 16000
DEFAULT_ESC50 = Path("C:/Users/ASUS/Desktop/baby-lab/data/ESC-50/ESC-50-master")


def cry_windows(esc50: Path, n: int) -> list[np.ndarray]:
    """n one-second windows at 16 kHz cut from the ESC-50 crying_baby clips."""
    import soundfile as sf
    from scipy.signal import resample_poly

    with open(esc50 / "meta" / "esc50.csv", newline="") as fh:
        files = [r["filename"] for r in csv.DictReader(fh) if r["category"] == "crying_baby"]
    windows: list[np.ndarray] = []
    for name in sorted(files):
        audio, sr = sf.read(esc50 / "audio" / name, dtype="float32")
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        if sr != SR:
            audio = resample_poly(audio, SR, sr).astype(np.float32)
        for i in range(0, len(audio) - SR + 1, SR):
            windows.append(audio[i : i + SR])
            if len(windows) == n:
                return windows
    return windows


async def run(url: str, windows: list[np.ndarray], interval: float, settle: float) -> dict:
    import websockets

    sent: list[float] = []
    answers: list[dict] = []
    async with websockets.connect(url, max_size=None) as ws:
        async def receiver() -> None:
            async for message in ws:
                data = json.loads(message)
                data["_recv"] = time.perf_counter()
                answers.append(data)

        rx = asyncio.create_task(receiver())
        t0 = time.perf_counter()
        for i, window in enumerate(windows):
            await asyncio.sleep(max(0.0, t0 + i * interval - time.perf_counter()))
            sent.append(time.perf_counter())
            await ws.send(window.astype("<f4").tobytes())
        deadline = time.perf_counter() + settle
        while time.perf_counter() < deadline and len(answers) < len(windows):
            await asyncio.sleep(0.1)
        rx.cancel()
    return summarise(sent, answers)


def summarise(sent: list[float], answers: list[dict]) -> dict:
    latencies = []
    dropped = 0
    for i, a in enumerate(answers):
        frame = a.get("frame")            # 1-based index of the window analysed, when the server reports it
        idx = frame - 1 if frame else i
        if 0 <= idx < len(sent):
            latencies.append(a["_recv"] - sent[idx])
        dropped = a.get("dropped", dropped)
    out = {"sent": len(sent), "answered": len(answers), "dropped": dropped}
    if latencies:
        out.update(
            mean_s=round(statistics.mean(latencies), 3),
            p50_s=round(statistics.median(latencies), 3),
            p95_s=round(float(np.percentile(latencies, 95)), 3),
            max_s=round(max(latencies), 3),
            last_s=round(latencies[-1], 3),
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--windows", type=int, default=60)
    parser.add_argument("--interval", type=float, default=1.0, help="seconds between windows")
    parser.add_argument("--settle", type=float, default=30.0, help="seconds to wait for late answers")
    parser.add_argument("--clips", type=Path, default=DEFAULT_ESC50, help="ESC-50-master folder")
    args = parser.parse_args()
    windows = cry_windows(args.clips, args.windows)
    if not windows:
        sys.exit("no crying_baby clips found")
    result = asyncio.run(run(f"ws://{args.host}:{args.port}/ws", windows, args.interval, args.settle))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
