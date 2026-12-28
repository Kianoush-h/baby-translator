"""FastAPI server: serves the browser client and analyses audio over a WebSocket.

Protocol
- The client connects to /ws and sends binary frames: little-endian float32 PCM,
  mono, 16 kHz, one second per frame.
- The server answers each frame with one JSON object (see pipeline.Analysis).
- A text frame "reset" clears the history for that connection.
- A text frame "context <json>" sets the parent context (see context.Context).
- A text frame "feedback <reason> [episode_id]" stores what the baby actually
  wanted. With an episode id the record carries that episode's context, its
  mean distribution and the last seconds of that cry (held in memory for the
  parent's answer); without one, the connection's current values are used.
- Each analysis carries "episode": the open cry episode (id, seconds) or null.
  When an episode closes the server sends {"episodes": [...], "closed": {...},
  "summary": {...}}; GET /api/episodes returns the same for today and
  GET /api/episodes.csv downloads today's episodes and confirmations.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__
from .context import Context
from .detectors import make_detector
from .episodes import EpisodeStore, EpisodeTracker
from .feedback import FeedbackStore
from .pipeline import Pipeline
from .reasons import PersonalReasonModel

SAMPLE_RATE = 16000
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
ROOT = Path(__file__).resolve().parents[3]
FEEDBACK = FeedbackStore(ROOT / "data" / "feedback")
REASONS = PersonalReasonModel(FEEDBACK, ROOT / "models" / "reason" / "reason_head.joblib")
EPISODES = EpisodeStore()               # closed cry episodes of this process

app = FastAPI(title="Baby Translator", version=__version__)
DETECTOR = make_detector()          # shared across connections, loaded once


def new_pipeline() -> Pipeline:
    return Pipeline(detector=DETECTOR, reasons=REASONS, sr=SAMPLE_RATE)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "version": __version__, "sample_rate": SAMPLE_RATE,
            "detector": type(DETECTOR).__name__, "learning": REASONS.status()}


@app.get("/api/episodes")
def episodes() -> dict:
    return {"day": EPISODES.summary()["day"], "episodes": EPISODES.today(), "summary": EPISODES.summary()}


@app.get("/api/episodes.csv")
def episodes_csv() -> Response:
    """Today's episodes and confirmations as one CSV file (download)."""
    day = EPISODES.summary()["day"]
    text = EPISODES.csv(FEEDBACK.records(day.replace("-", "")), day)
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="baby-translator-{day}.csv"'})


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


@app.websocket("/ws")
async def analyse(ws: WebSocket) -> None:
    await ws.accept()
    pipeline = new_pipeline()
    tracker = EpisodeTracker(EPISODES)
    last_dist: dict[str, float] = {}
    try:
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if (text := message.get("text")) is not None:
                if text == "reset":
                    tracker.flush()
                    pipeline = new_pipeline()
                    tracker = EpisodeTracker(EPISODES)
                elif text.startswith("context "):
                    try:
                        pipeline.set_context(json.loads(text[8:]))
                    except json.JSONDecodeError:
                        pass
                elif text.startswith("feedback "):
                    answer, _, episode_id = text[9:].strip().partition(" ")
                    episode_id = episode_id.strip() or None
                    try:
                        ctx, dist, clip_audio, emb = confirmation_source(episode_id, tracker, pipeline, last_dist)
                        FEEDBACK.save(answer, ctx, dist, clip_audio, SAMPLE_RATE, emb, episode_id=episode_id)
                        if episode_id:
                            EPISODES.confirm(episode_id, answer)
                        REASONS.refresh()
                        await ws.send_json({"feedback": "saved", "count": FEEDBACK.count(),
                                            "learning": REASONS.status(), "episode_id": episode_id,
                                            "episodes": EPISODES.today(), "summary": EPISODES.summary()})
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
            closed = tracker.update(result, pipeline.context, audio.size / SAMPLE_RATE,
                                    audio, pipeline.last_embedding())
            await ws.send_json(result.to_dict() | {"episode": tracker.current()})
            if closed is not None:
                await ws.send_json(episodes_message(closed))
    except WebSocketDisconnect:
        pass
    finally:
        tracker.flush()


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


app.mount("/", StaticFiles(directory=FRONTEND), name="frontend")
