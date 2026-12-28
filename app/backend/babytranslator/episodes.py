"""Cry episodes assembled from the per-second analysis stream.

The pipeline answers once a second; the parent thinks in cries. An episode
opens on the first window flagged as crying and closes once the crying has
stopped for `gap_s` seconds of stream time. It records when the cry started,
how long it lasted, how stressed it sounded, what the model guessed and what
the parent had told the app at the time.

EpisodeTracker is per connection and turns windows into episodes. EpisodeStore
is per process and keeps every closed episode, so the Today list and the CSV
export survive a page reload while the server runs. Only the tracker holds a
few seconds of cry audio, in memory, for the one confirmation the parent may
give after the cry; nothing is written to disk here.
"""

from __future__ import annotations

import csv
import io
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime

import numpy as np

from .context import FIELDS, REASONS, Context
from .pipeline import Analysis

NEED_MIN_CONF = 0.3          # same rule as the pipeline: below this the need is "unclear"
CLIP_TTL_S = 150.0           # how long the cry clip waits for a confirmation after the episode


@dataclass
class Episode:
    id: str
    start: str                       # local time, ISO 8601 with offset
    end: str
    duration_s: float
    peak_stress: int
    mean_stress: int
    mood: str                        # mood at the most stressed moment
    need: str | None
    need_conf: float
    need_dist: dict[str, float]
    context: dict
    context_known: list[str]
    confirmed: str | None = None     # the parent's answer, once given

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Clip:
    """What a confirmation needs from the cry itself, kept in memory only."""
    episode_id: str
    audio: np.ndarray
    embedding: np.ndarray | None
    need_dist: dict[str, float]
    context: Context
    closed_at: float


@dataclass
class _Open:
    id: str
    start_wall: float
    start_t: float
    last_cry_t: float
    context: Context
    windows: int = 0
    stress: list[int] = field(default_factory=list)
    dist_sum: dict[str, float] = field(default_factory=lambda: {r: 0.0 for r in REASONS})
    dist_n: int = 0
    peak_stress: int = -1
    peak_mood: str = "calm"
    audio: deque = field(default_factory=lambda: deque(maxlen=5))
    embedding: np.ndarray | None = None


class EpisodeStore:
    """Closed episodes of this process, oldest first; ids are sequential."""

    def __init__(self) -> None:
        self._episodes: list[Episode] = []
        self._n = 0

    def next_id(self) -> str:
        self._n += 1
        return f"e{self._n}"

    def add(self, episode: Episode) -> None:
        self._episodes.append(episode)

    def get(self, episode_id: str) -> Episode | None:
        return next((e for e in self._episodes if e.id == episode_id), None)

    def confirm(self, episode_id: str, answer: str | None) -> bool:
        """Set the parent's answer on an episode; None removes it (undo)."""
        episode = self.get(episode_id)
        if episode is None:
            return False
        episode.confirmed = answer
        return True

    def today(self, day: str | None = None) -> list[dict]:
        """Episodes of one local day (default today), newest first."""
        day = day or local_day()
        return [e.to_dict() for e in reversed(self._episodes) if e.start[:10] == day]

    def summary(self, day: str | None = None) -> dict:
        day = day or local_day()
        episodes = [e for e in self._episodes if e.start[:10] == day]
        seconds = sum(e.duration_s for e in episodes)
        return {
            "day": day,
            "count": len(episodes),
            "crying_minutes": round(seconds / 60.0, 1),
            "avg_stress": int(round(np.mean([e.peak_stress for e in episodes]))) if episodes else 0,
        }

    def csv(self, confirmations: list[dict] | None = None, day: str | None = None) -> str:
        """One table for the day: episode rows, then confirmation rows."""
        day = day or local_day()
        columns = ["kind", "id", "start", "end", "duration_s", "peak_stress", "mean_stress",
                   "mood", "need", "need_conf", "confirmed", *FIELDS, "teething_or_vaccine"]
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for e in self._episodes:
            if e.start[:10] != day:
                continue
            row = {"kind": "episode", "id": e.id, "start": e.start, "end": e.end,
                   "duration_s": e.duration_s, "peak_stress": e.peak_stress,
                   "mean_stress": e.mean_stress, "mood": e.mood, "need": e.need or "",
                   "need_conf": e.need_conf, "confirmed": e.confirmed or ""}
            row.update(_context_columns(e.context))
            writer.writerow(row)
        for r in confirmations or []:
            dist = r.get("model_dist") or {}
            need = max(dist, key=dist.get) if dist else ""
            row = {"kind": "confirmation", "id": r.get("episode_id") or "",
                   "start": _stamp_to_iso(r.get("time", "")), "end": "", "duration_s": "",
                   "peak_stress": "", "mean_stress": "", "mood": "", "need": need,
                   "need_conf": round(dist[need], 3) if need else "", "confirmed": r.get("answer", "")}
            row.update(_context_columns(r.get("context") or {}))
            writer.writerow(row)
        return out.getvalue()


class EpisodeTracker:
    """Turns the crying flag of each window into episodes, for one connection.

    Gaps and durations are measured in stream time (the sum of window lengths),
    so a replayed or buffered stream gives the same episodes as a live one; the
    wall clock only anchors the start time.
    """

    def __init__(self, store: EpisodeStore, gap_s: float = 10.0, min_s: float = 2.0,
                 clock=time.time) -> None:
        self.store = store
        self.gap_s = gap_s
        self.min_s = min_s
        self.clock = clock
        self._t = 0.0
        self._open: _Open | None = None
        self._clip: Clip | None = None

    def update(self, a: Analysis, context: Context, window_s: float = 1.0,
               audio: np.ndarray | None = None,
               embedding: np.ndarray | None = None, skipped_s: float = 0.0) -> Episode | None:
        """Feed one analysed window; returns the episode if this window closed one.

        `window_s` is the scored window; `skipped_s` is audio heard before it
        that was not scored (the server was behind). Skipped time moves the
        clock but is never counted as crying at the edges of an episode, so a
        backlog cannot stretch a cry.
        """
        self._t += skipped_s + window_s
        if a.crying:
            if self._open is None:
                self._open = _Open(id=self.store.next_id(), start_wall=self.clock(),
                                   start_t=self._t - window_s, last_cry_t=self._t, context=context)
            o = self._open
            o.last_cry_t = self._t
            o.windows += 1
            o.stress.append(a.stress)
            if a.stress > o.peak_stress:
                o.peak_stress, o.peak_mood = a.stress, a.mood
            if a.need_dist:
                for k, v in a.need_dist.items():
                    o.dist_sum[k] = o.dist_sum.get(k, 0.0) + v
                o.dist_n += 1
            if audio is not None:
                o.audio.append(np.asarray(audio, dtype=np.float32))
            if embedding is not None:
                o.embedding = np.asarray(embedding)
            return None
        if self._open is not None and self._t - self._open.last_cry_t >= self.gap_s:
            return self._close()
        return None

    def current(self) -> dict | None:
        """The open episode for the live screen: id and seconds since it began."""
        if self._open is None:
            return None
        return {"id": self._open.id, "seconds": round(self._open.last_cry_t - self._open.start_t, 1)}

    def flush(self) -> Episode | None:
        """Close an open episode now (connection ended)."""
        return self._close() if self._open is not None else None

    def clip(self, episode_id: str) -> Clip | None:
        """The cry audio kept for a confirmation of that episode, if still held."""
        c = self._clip
        if c is None or c.episode_id != episode_id:
            return None
        if self.clock() - c.closed_at > CLIP_TTL_S:
            self._clip = None
            return None
        return c

    def _close(self) -> Episode | None:
        o, self._open = self._open, None
        duration = o.last_cry_t - o.start_t
        if duration < self.min_s:
            return None
        if o.dist_n:
            dist = {k: round(v / o.dist_n, 3) for k, v in o.dist_sum.items()}
            need = max(dist, key=dist.get)
            conf = dist[need]
            if conf < NEED_MIN_CONF:
                need = None
        else:
            dist, need, conf = {}, None, 0.0
        episode = Episode(
            id=o.id,
            start=_iso(o.start_wall),
            end=_iso(o.start_wall + duration),
            duration_s=round(duration, 1),
            peak_stress=max(o.peak_stress, 0),
            mean_stress=int(round(np.mean(o.stress))) if o.stress else 0,
            mood=o.peak_mood,
            need=need,
            need_conf=round(conf, 3),
            need_dist=dist,
            context=o.context.to_dict(),
            context_known=o.context.known(),
        )
        self.store.add(episode)
        audio = np.concatenate(list(o.audio)) if o.audio else np.zeros(0, dtype=np.float32)
        self._clip = Clip(episode.id, audio, o.embedding, dist, o.context, self.clock())
        return episode


def local_day(t: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if t is None else t).astimezone().strftime("%Y-%m-%d")


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")


def _stamp_to_iso(stamp: str) -> str:
    """Feedback records carry a YYYYMMDD-HHMMSS local stamp."""
    try:
        return datetime.strptime(stamp, "%Y%m%d-%H%M%S").astimezone().isoformat(timespec="seconds")
    except ValueError:
        return stamp


def _context_columns(ctx: dict) -> dict:
    row = {f: ("" if ctx.get(f) is None else ctx.get(f)) for f in FIELDS}
    row["teething_or_vaccine"] = 1 if ctx.get("teething_or_vaccine") else 0
    return row
