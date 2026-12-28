"""FastAPI server: serves the browser client and analyses audio over a WebSocket.

Protocol
- The client connects to /ws and sends binary frames: little-endian float32 PCM,
  mono, 16 kHz, one second per frame (at most MAX_FRAME_S seconds). A text
  frame "format int16" switches the connection to little-endian int16 samples
  (half the bytes; what the phone sends); "format float32" switches back.
- The server answers each analysed frame with one JSON object (see
  pipeline.Analysis) plus "episode": the open cry episode (id, seconds) or
  null. When frames arrive faster than they can be analysed the newest one is
  analysed and the stale ones are skipped; `frame` and `dropped` in the answer
  say which window it describes and how many were skipped so far.
- A text frame "reset" clears the history for that connection.
- A text frame "context <json>" sets the parent context (see context.Context).
- A text frame "feedback <reason> [episode_id]" stores what the baby actually
  wanted. With an episode id the record carries that episode's context, its
  mean distribution and the last seconds of that cry (held in memory for the
  parent's answer); without one, the connection's current values are used.
  One confirmation per connection per FEEDBACK_INTERVAL_S seconds.
- When an episode closes the server sends {"episodes": [...], "closed": {...},
  "summary": {...}}; GET /api/episodes returns the same for today and
  GET /api/episodes.csv downloads today's episodes and confirmations.
  GET /api/today aggregates the day for the charts (hours, reasons, episodes
  with their hour of the day) and GET /api/week the last seven days.
- DELETE /api/feedback/last undoes the most recent confirmation (record, clip
  and the episode's answer) and refits the personal model; DELETE /api/feedback
  removes them all.
- Problems are reported as {"error": <code>, "message": <text>}; the connection
  stays open.

Model inference runs in a worker thread so the event loop keeps reading frames;
the CLAP weights are loaded once at startup, in the background. Who may connect
is decided in security.py (origin, host, optional token).
"""

from __future__ import annotations

import asyncio
import json
import logging
import mimetypes
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .context import Context
from .detectors import make_detector, torch_threads
from .episodes import EpisodeStore, EpisodeTracker
from .feedback import ANSWERS, FeedbackStore
from .pipeline import Pipeline
from .reasons import PersonalReasonModel
from .samples import list_samples, sample_path
from .stats import today_payload, week_payload
from .security import POLICY_VIOLATION, accept_subprotocol, allowed_hosts, guard_request, websocket_allowed

log = logging.getLogger("babytranslator")

SAMPLE_RATE = 16000
MAX_FRAME_S = 10                      # longest audio frame accepted
MAX_FRAME_BYTES = MAX_FRAME_S * SAMPLE_RATE * 4
FORMATS = {"float32": ("<f4", 4), "int16": ("<i2", 2)}   # sample dtype and width per `format` frame
MAX_SKIPPED = 5                       # stale windows still fed to the history when behind
FEEDBACK_INTERVAL_S = 5.0             # one confirmation per connection per 5 s
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
ROOT = Path(__file__).resolve().parents[3]
FEEDBACK = FeedbackStore(ROOT / "data" / "feedback")
REASONS = PersonalReasonModel(FEEDBACK, ROOT / "models" / "reason" / "reason_head.joblib")
EPISODES = EpisodeStore()             # closed cry episodes of this process
DETECTOR = make_detector()            # weights shared across connections, loaded once


def new_pipeline() -> Pipeline:
    detector = DETECTOR.fresh() if hasattr(DETECTOR, "fresh") else DETECTOR
    return Pipeline(detector=detector, reasons=REASONS, sr=SAMPLE_RATE)


def detector_status() -> dict:
    """Readiness of the shared detector; heuristic detectors are always ready."""
    ready = getattr(DETECTOR, "ready", True)
    error = getattr(DETECTOR, "error", None)
    weights = getattr(DETECTOR, "weights", None)
    head = getattr(weights, "head", None)
    return {"detector": type(DETECTOR).__name__, "detector_ready": bool(ready),
            "detector_error": error, "threads": torch_threads(),
            "detector_head": {"threshold": head[1]} if head else None}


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


@app.get("/api/episodes", dependencies=[Depends(guard_request)])
def episodes() -> dict:
    return {"day": EPISODES.summary()["day"], "episodes": EPISODES.today(), "summary": EPISODES.summary()}


@app.get("/api/episodes.csv", dependencies=[Depends(guard_request)])
def episodes_csv() -> Response:
    """Today's episodes and confirmations as one CSV file (download)."""
    day = EPISODES.summary()["day"]
    text = EPISODES.csv(FEEDBACK.records(day.replace("-", "")), day)
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="baby-translator-{day}.csv"'})


@app.get("/api/today", dependencies=[Depends(guard_request)])
def today() -> dict:
    """Today's cries aggregated for the charts: per hour, per reason, and each cry with its hour of the day."""
    day = EPISODES.summary()["day"]
    try:
        records = FEEDBACK.records(day.replace("-", ""))
    except (OSError, ValueError):                   # an unreadable line must not take the charts down
        records = []
    return today_payload(EPISODES, records, day)


@app.get("/api/week", dependencies=[Depends(guard_request)])
def week() -> dict:
    """Cries, minutes and average intensity per day for the seven days ending today."""
    return week_payload(EPISODES)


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


@app.delete("/api/feedback/last", dependencies=[Depends(guard_request)])
def delete_last_feedback() -> dict:
    """Undo the most recent confirmation: its record and clip go, the episode loses its answer, the model refits."""
    record = FEEDBACK.delete_last()
    if record is None:
        raise HTTPException(status_code=404, detail={"error": "nothing_to_undo", "message": "No confirmation to undo"})
    if record.get("episode_id"):
        EPISODES.confirm(record["episode_id"], None)
    REASONS.refresh()
    return {"undone": {"time": record.get("time"), "answer": record.get("answer"),
                       "episode_id": record.get("episode_id")},
            "count": FEEDBACK.count(), "learning": REASONS.status(),
            "episodes": EPISODES.today(), "summary": EPISODES.summary()}


def episodes_message(closed) -> dict:
    return {"episodes": EPISODES.today(), "closed": closed.to_dict(), "summary": EPISODES.summary()}


def confirmation_source(episode_id: str | None, tracker: EpisodeTracker, pipeline: Pipeline,
                        last_dist: dict) -> tuple:
    """(context, distribution, audio, embedding) a confirmation is stored with.

    For an episode the cry itself is used, not the silence after it. If the
    clip has already been dropped the answer is kept without audio.
    """
    if episode_id is None:
        return pipeline.context, last_dist, pipeline.recent_audio(), pipeline.last_embedding()
    clip = tracker.clip(episode_id)
    if clip is not None:
        return clip.context, clip.need_dist, clip.audio, clip.embedding
    episode = EPISODES.get(episode_id)
    if episode is not None:
        return Context.from_dict(episode.context), episode.need_dist, None, None
    return pipeline.context, last_dist, None, None


class Session:
    """Per-connection state shared by the reader and the worker task."""

    def __init__(self) -> None:
        self.pipeline = new_pipeline()
        self.tracker = EpisodeTracker(EPISODES)
        self.last_dist: dict[str, float] = {}
        self.pending: list[tuple[int, np.ndarray]] = []   # (frame number, audio), oldest first
        self.frames = 0
        self.dropped = 0
        self.wake = asyncio.Event()
        self.send_lock = asyncio.Lock()
        self.last_feedback = -1e9
        self.format = "float32"

    def decode(self, data: bytes) -> np.ndarray | str:
        """Samples in [-1, 1] as float32, or the error code when the frame is malformed."""
        dtype, width = FORMATS[self.format]
        if len(data) > MAX_FRAME_S * SAMPLE_RATE * width:
            return "frame_too_long"
        if len(data) % width:
            return "bad_frame"
        audio = np.frombuffer(data, dtype=dtype)
        if width == 2:
            return audio.astype(np.float32) / 32768.0
        if not np.all(np.isfinite(audio)):
            audio = np.nan_to_num(audio, nan=0.0, posinf=1.0, neginf=-1.0)
        return np.clip(audio, -1.0, 1.0)

    def reset(self) -> None:
        self.tracker.flush()
        self.pipeline = new_pipeline()
        self.tracker = EpisodeTracker(EPISODES)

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
            pipeline, tracker = session.pipeline, session.tracker
            try:
                result = await asyncio.to_thread(pipeline.analyse, audio, stale)
            except RuntimeError as exc:
                await _send(ws, session, {"error": "detector_unavailable", "message": str(exc),
                                          "frame": frame})
                continue
            result.frame, result.dropped = frame, session.dropped
            if result.need_dist:
                session.last_dist = result.need_dist
            closed = tracker.update(result, pipeline.context, audio.size / SAMPLE_RATE, audio,
                                    pipeline.last_embedding(),
                                    skipped_s=sum(a.size for a in stale) / SAMPLE_RATE)
            await _send(ws, session, result.to_dict() | {"episode": tracker.current()})
            if closed is not None:
                await _send(ws, session, episodes_message(closed))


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
            audio = session.decode(data)
            if isinstance(audio, str):
                message = (f"Audio frames are capped at {MAX_FRAME_S} s" if audio == "frame_too_long"
                           else f"Expected little-endian {session.format} samples")
                await _send(ws, session, {"error": audio, "message": message})
                continue
            if audio.size < SAMPLE_RATE // 4:
                continue
            session.push(audio)
    except WebSocketDisconnect:
        pass
    finally:
        worker.cancel()
        session.tracker.flush()


async def _handle_text(ws: WebSocket, session: Session, text: str) -> None:
    if text == "reset":
        session.reset()
    elif text.startswith("format "):
        wanted = text[7:].strip()
        if wanted in FORMATS:
            session.format = wanted
        else:
            await _send(ws, session, {"error": "bad_format", "message": "Formats: " + ", ".join(FORMATS)})
    elif text.startswith("context "):
        try:
            data = json.loads(text[8:])
            if not isinstance(data, dict):
                raise ValueError("context must be an object")
            session.pipeline.set_context(data)
        except (ValueError, TypeError):
            await _send(ws, session, {"error": "bad_context", "message": "Context must be a JSON object"})
    elif text.startswith("feedback "):
        answer, _, episode_id = text[9:].strip().partition(" ")
        episode_id = episode_id.strip() or None
        if answer not in ANSWERS:
            await _send(ws, session, {"feedback": "rejected"})
            return
        now = time.monotonic()
        if now - session.last_feedback < FEEDBACK_INTERVAL_S:
            await _send(ws, session, {"feedback": "too_soon"})
            return
        pipeline, tracker = session.pipeline, session.tracker
        try:
            ctx, dist, clip_audio, emb = confirmation_source(episode_id, tracker, pipeline, session.last_dist)
            FEEDBACK.save(answer, ctx, dist, clip_audio, SAMPLE_RATE, emb, episode_id=episode_id)
            if episode_id:
                EPISODES.confirm(episode_id, answer)
            REASONS.refresh()
            session.last_feedback = now
            await _send(ws, session, {"feedback": "saved", "count": FEEDBACK.count(),
                                      "learning": REASONS.status(), "episode_id": episode_id,
                                      "episodes": EPISODES.today(), "summary": EPISODES.summary()})
        except ValueError:
            await _send(ws, session, {"feedback": "rejected"})
    else:
        await _send(ws, session, {"error": "unknown_frame", "message": "Unknown text frame"})


@app.get("/baby-translator.crt")
def certificate() -> Response:
    """The server's own TLS certificate (run.py --https), for the phone to install once.

    Public by design: a certificate holds no secret, and the phone needs it
    before it can trust anything else from this server. Served inline with the
    certificate media type, which is what makes iOS offer it as a profile;
    Android saves it under the file name in the path. 404 without --https.
    """
    path = os.environ.get("BT_TLS_CERT", "")
    if not path or not Path(path).is_file():
        return PlainTextResponse("No certificate: the server is not running with --https.", status_code=404)
    return Response(Path(path).read_bytes(), media_type="application/x-x509-ca-cert")


@app.get("/api/samples")
def samples() -> dict:
    """Test sounds (CC licensed clips) the page can play or feed to the analysis."""
    return {"samples": list_samples()}


@app.get("/samples/{name}")
def sample(name: str) -> FileResponse:
    path = sample_path(name)
    if path is None:
        raise HTTPException(status_code=404, detail="no such sample")
    return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


mimetypes.add_type("application/manifest+json", ".webmanifest")   # not registered on every OS
mimetypes.add_type("text/javascript", ".js")                       # Windows may say text/plain
app.mount("/", StaticFiles(directory=FRONTEND), name="frontend")
