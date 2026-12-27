"""FastAPI server: serves the browser client and analyses audio over a WebSocket.

Protocol
- The client connects to /ws and sends binary frames: little-endian float32 PCM,
  mono, 16 kHz, one second per frame.
- The server answers each frame with one JSON object (see pipeline.Analysis).
- A text frame "reset" clears the history for that connection.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .pipeline import Pipeline

SAMPLE_RATE = 16000
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"

app = FastAPI(title="Baby Translator", version=__version__)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "version": __version__, "sample_rate": SAMPLE_RATE}


@app.websocket("/ws")
async def analyse(ws: WebSocket) -> None:
    await ws.accept()
    pipeline = Pipeline(sr=SAMPLE_RATE)
    try:
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if (text := message.get("text")) is not None:
                if text == "reset":
                    pipeline = Pipeline(sr=SAMPLE_RATE)
                continue
            data = message.get("bytes")
            if not data:
                continue
            audio = np.frombuffer(data, dtype="<f4")
            if audio.size < SAMPLE_RATE // 4:
                continue
            await ws.send_json(pipeline.analyse(audio).to_dict())
    except WebSocketDisconnect:
        pass


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


app.mount("/", StaticFiles(directory=FRONTEND), name="frontend")
