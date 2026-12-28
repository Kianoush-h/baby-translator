"""FastAPI server: serves the browser client and analyses audio over a WebSocket.

Protocol
- The client connects to /ws and sends binary frames: little-endian float32 PCM,
  mono, 16 kHz, one second per frame.
- The server answers each frame with one JSON object (see pipeline.Analysis).
- A text frame "reset" clears the history for that connection.
- A text frame "context <json>" sets the parent context (see context.Context).
- A text frame "feedback <reason>" stores what the baby actually wanted, with
  the context, the last distribution and the last few seconds of audio.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .detectors import make_detector
from .feedback import FeedbackStore
from .pipeline import Pipeline
from .reasons import PersonalReasonModel

SAMPLE_RATE = 16000
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
ROOT = Path(__file__).resolve().parents[3]
FEEDBACK = FeedbackStore(ROOT / "data" / "feedback")
REASONS = PersonalReasonModel(FEEDBACK, ROOT / "models" / "reason" / "reason_head.joblib")

app = FastAPI(title="Baby Translator", version=__version__)
DETECTOR = make_detector()          # shared across connections, loaded once


def new_pipeline() -> Pipeline:
    return Pipeline(detector=DETECTOR, reasons=REASONS, sr=SAMPLE_RATE)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "version": __version__, "sample_rate": SAMPLE_RATE,
            "detector": type(DETECTOR).__name__, "learning": REASONS.status()}


@app.websocket("/ws")
async def analyse(ws: WebSocket) -> None:
    await ws.accept()
    pipeline = new_pipeline()
    last_dist: dict[str, float] = {}
    try:
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if (text := message.get("text")) is not None:
                if text == "reset":
                    pipeline = new_pipeline()
                elif text.startswith("context "):
                    try:
                        pipeline.set_context(json.loads(text[8:]))
                    except json.JSONDecodeError:
                        pass
                elif text.startswith("feedback "):
                    try:
                        FEEDBACK.save(text[9:].strip(), pipeline.context, last_dist,
                                      pipeline.recent_audio(), SAMPLE_RATE, pipeline.last_embedding())
                        REASONS.refresh()
                        await ws.send_json({"feedback": "saved", "count": FEEDBACK.count(),
                                            "learning": REASONS.status()})
                    except ValueError:
                        await ws.send_json({"feedback": "rejected"})
                continue
            data = message.get("bytes")
            if not data:
                continue
            audio = np.frombuffer(data, dtype="<f4")
            if audio.size < SAMPLE_RATE // 4:
                continue
            result = pipeline.analyse(audio)
            if result.need_dist:
                last_dist = result.need_dist
            await ws.send_json(result.to_dict())
    except WebSocketDisconnect:
        pass


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


app.mount("/", StaticFiles(directory=FRONTEND), name="frontend")
