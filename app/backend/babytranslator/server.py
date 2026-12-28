"""FastAPI server: serves the browser client and analyses audio over a WebSocket.

Protocol
- The client connects to /ws and sends binary frames: little-endian float32 PCM,
  mono, 16 kHz, one second per frame (at most MAX_FRAME_S seconds).
- The server answers each analysed frame with one JSON object (see
  pipeline.Analysis). When frames arrive faster than they can be analysed the
  newest one is analysed and the stale ones are skipped; `frame` and `dropped`
  in the answer say which window it describes and how many were skipped so far.
- A text frame "reset" clears the history for that connection.
- A text frame "context <json>" sets the parent context (see context.Context).
- A text frame "feedback <reason>" stores what the baby actually wanted, with
  the context, the last distribution and the last few seconds of audio.
- Problems are reported as {"error": <code>, "message": <text>}; the connection
  stays open.

Model inference runs in a worker thread so the event loop keeps reading frames;
the CLAP weights are loaded once at startup, in the background.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .detectors import make_detector, torch_threads
from .feedback import ANSWERS, FeedbackStore
from .pipeline import Pipeline
from .reasons import PersonalReasonModel
from .security import POLICY_VIOLATION, accept_subprotocol, allowed_hosts, guard_request, websocket_allowed

log = logging.getLogger("babytranslator")

SAMPLE_RATE = 16000
MAX_FRAME_S = 10                      # longest audio frame accepted
MAX_FRAME_BYTES = MAX_FRAME_S * SAMPLE_RATE * 4
MAX_SKIPPED = 5                       # stale windows still fed to the history when behind
FEEDBACK_INTERVAL_S = 5.0             # one confirmation per connection per 5 s
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
ROOT = Path(__file__).resolve().parents[3]
FEEDBACK = FeedbackStore(ROOT / "data" / "feedback")
REASONS = PersonalReasonModel(FEEDBACK, ROOT / "models" / "reason" / "reason_head.joblib")
DETECTOR = make_detector()            # weights shared across connections, loaded once


def new_pipeline() -> Pipeline:
    detector = DETECTOR.fresh() if hasattr(DETECTOR, "fresh") else DETECTOR
    return Pipeline(detector=detector, reasons=REASONS, sr=SAMPLE_RATE)


def detector_status() -> dict:
    """Readiness of the shared detector; heuristic detectors are always ready."""
    ready = getattr(DETECTOR, "ready", True)
    error = getattr(DETECTOR, "error", None)
    return {"detector": type(DETECTOR).__name__, "detector_ready": bool(ready),
            "detector_error": error, "threads": torch_threads()}


def _preload() -> None:
    try:
        DETECTOR.load()
        log.info("detector ready: %s", type(DETECTOR).__name__)
    except Exception as exc:  # noqa: BLE001 - reported through /api/health
        log.error("detector failed to load: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if hasattr(DETECTOR, "load") and not getattr(DETECTOR, "ready", True):
        asyncio.get_running_loop().run_in_executor(None, _preload)
    yield


app = FastAPI(title="Baby Translator", version=__version__, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(allowed_hosts()) + ["testserver"])


@app.get("/api/health")
def health() -> dict:
    status = detector_status()
    return {"ok": status["detector_error"] is None, "version": __version__,
            "sample_rate": SAMPLE_RATE, "max_frame_s": MAX_FRAME_S,
            **status, "learning": REASONS.status()}


@app.get("/api/access", dependencies=[Depends(guard_request)])
def access() -> dict:
    """200 when this browser may open the stream: same origin and, if set, the right token.

    A WebSocket refused before the handshake looks like a plain network error
    in the browser, so the page asks here first and can explain a missing token.
    """
    return {"ok": True}


@app.get("/api/feedback", dependencies=[Depends(guard_request)])
def feedback_summary() -> dict:
    """What is stored locally: count and size, never the content."""
    return {"count": FEEDBACK.count(), "bytes": FEEDBACK.size_bytes(), "folder": str(FEEDBACK.root)}


@app.delete("/api/feedback", dependencies=[Depends(guard_request)])
def delete_feedback() -> dict:
    """Remove every confirmation record and audio clip and forget the personal model."""
    removed = FEEDBACK.delete_all()
    REASONS.refresh()
    return {"deleted": removed, "count": FEEDBACK.count(), "learning": REASONS.status()}


class Session:
    """Per-connection state shared by the reader and the worker task."""

    def __init__(self) -> None:
        self.pipeline = new_pipeline()
        self.last_dist: dict[str, float] = {}
        self.pending: list[tuple[int, np.ndarray]] = []   # (frame number, audio), oldest first
        self.frames = 0
        self.dropped = 0
        self.wake = asyncio.Event()
        self.send_lock = asyncio.Lock()
        self.last_feedback = -1e9

    def push(self, audio: np.ndarray) -> None:
        self.frames += 1
        self.pending.append((self.frames, audio))
        if len(self.pending) > MAX_SKIPPED + 1:
            del self.pending[0]
        self.wake.set()

    def take(self) -> tuple[int, np.ndarray, list[np.ndarray]] | None:
        """The newest pending window plus the stale ones to absorb; counts the drops."""
        if not self.pending:
            return None
        items, self.pending = self.pending, []
        frame, audio = items[-1]
        stale = [a for _, a in items[:-1]]
        self.dropped += len(items) - 1
        return frame, audio, stale


async def _send(ws: WebSocket, session: Session, payload: dict) -> None:
    async with session.send_lock:
        await ws.send_json(payload)


async def _worker(ws: WebSocket, session: Session) -> None:
    while True:
        await session.wake.wait()
        session.wake.clear()
        while (item := session.take()) is not None:
            frame, audio, stale = item
            pipeline = session.pipeline
            try:
                result = await asyncio.to_thread(pipeline.analyse, audio, stale)
            except RuntimeError as exc:
                await _send(ws, session, {"error": "detector_unavailable", "message": str(exc),
                                          "frame": frame})
                continue
            result.frame, result.dropped = frame, session.dropped
            if result.need_dist:
                session.last_dist = result.need_dist
            await _send(ws, session, result.to_dict())


@app.websocket("/ws")
async def analyse(ws: WebSocket) -> None:
    if (reason := await websocket_allowed(ws)) is not None:
        await ws.close(code=POLICY_VIOLATION, reason=reason)
        return
    await ws.accept(subprotocol=accept_subprotocol(ws))
    session = Session()
    worker = asyncio.create_task(_worker(ws, session))
    try:
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if (text := message.get("text")) is not None:
                await _handle_text(ws, session, text)
                continue
            data = message.get("bytes")
            if not data:
                continue
            if len(data) > MAX_FRAME_BYTES:
                await _send(ws, session, {"error": "frame_too_long",
                                          "message": f"Audio frames are capped at {MAX_FRAME_S} s"})
                continue
            if len(data) % 4:
                await _send(ws, session, {"error": "bad_frame",
                                          "message": "Expected little-endian float32 samples"})
                continue
            audio = np.frombuffer(data, dtype="<f4")
            if audio.size < SAMPLE_RATE // 4:
                continue
            if not np.all(np.isfinite(audio)):
                audio = np.nan_to_num(audio, nan=0.0, posinf=1.0, neginf=-1.0)
            session.push(np.clip(audio, -1.0, 1.0))
    except WebSocketDisconnect:
        pass
    finally:
        worker.cancel()


async def _handle_text(ws: WebSocket, session: Session, text: str) -> None:
    if text == "reset":
        session.pipeline = new_pipeline()
    elif text.startswith("context "):
        try:
            data = json.loads(text[8:])
            if not isinstance(data, dict):
                raise ValueError("context must be an object")
            session.pipeline.set_context(data)
        except (ValueError, TypeError):
            await _send(ws, session, {"error": "bad_context", "message": "Context must be a JSON object"})
    elif text.startswith("feedback "):
        answer = text[9:].strip()
        if answer not in ANSWERS:
            await _send(ws, session, {"feedback": "rejected"})
            return
        now = time.monotonic()
        if now - session.last_feedback < FEEDBACK_INTERVAL_S:
            await _send(ws, session, {"feedback": "too_soon"})
            return
        pipeline = session.pipeline
        try:
            FEEDBACK.save(answer, pipeline.context, session.last_dist,
                          pipeline.recent_audio(), SAMPLE_RATE, pipeline.last_embedding())
            REASONS.refresh()
            session.last_feedback = now
            await _send(ws, session, {"feedback": "saved", "count": FEEDBACK.count(),
                                      "learning": REASONS.status()})
        except ValueError:
            await _send(ws, session, {"feedback": "rejected"})
    else:
        await _send(ws, session, {"error": "unknown_frame", "message": "Unknown text frame"})


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


app.mount("/", StaticFiles(directory=FRONTEND), name="frontend")
