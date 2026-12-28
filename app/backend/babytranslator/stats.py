"""Day and week aggregates for the Today charts.

Pure functions over what EpisodeStore.today() returns (dicts with `start`,
`end`, `duration_s`, `peak_stress`, `mean_stress`, `mood`, `need`, `need_conf`,
`confirmed`, `context`) and FeedbackStore.records(day). Nothing here reads a
clock except `now_iso()` and the process start captured at import; every
function takes the day as an argument so the tests pin it.

Time is read from the ISO strings as written, without conversion: episodes.py
stamps each cry in local time with its offset and assigns it to the day in
`start[:10]`, so the hour of a cry is the wall-clock hour in that string. A cry
that crosses midnight is clipped to the day it started.
"""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta

from .context import REASONS

STARTED = time.time()            # when this process began; the week card says "since"
MOOD_RANK = {"calm": 0, "fussy": 1, "distressed": 2}
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def hour_decimal(iso: str) -> float:
    """Hour of the day as a decimal, from the wall clock in the ISO string (09:46:30 -> 9.775)."""
    t = datetime.fromisoformat(iso)
    return round(t.hour + t.minute / 60.0 + t.second / 3600.0, 4)


def span_of(episode: dict) -> tuple[float, float]:
    """(start_h, end_h) of a cry within the day it started; the end is clipped to 24."""
    start = episode["start"]
    end = episode.get("end") or start
    start_h = hour_decimal(start)
    if end[:10] != start[:10]:
        end_h = 24.0
    else:
        end_h = hour_decimal(end)
    if end_h < start_h:                                   # a clock that went backwards; never a negative bar
        end_h = start_h
    return start_h, round(end_h, 4)


def hours_of(episodes: list[dict], day: str | None = None) -> list[dict]:
    """24 bins: cries that started in the hour, minutes crying in it, the strongest peak and mood.

    A cry that spans two hours is split by seconds between them. Only cries of
    `day` are counted when it is given.
    """
    bins = [{"hour": h, "count": 0, "minutes": 0.0, "peak": 0, "mood": None} for h in range(24)]
    for e in episodes:
        if day and e["start"][:10] != day:
            continue
        start_h, end_h = span_of(e)
        first = min(int(start_h), 23)
        bins[first]["count"] += 1
        h = first
        while h < 24 and h <= end_h:
            lo, hi = max(start_h, float(h)), min(end_h, float(h + 1))
            if hi > lo or (h == first and end_h == start_h):
                bins[h]["minutes"] += (hi - lo) * 60.0
                _absorb(bins[h], e)
            h += 1
    for b in bins:
        b["minutes"] = round(b["minutes"], 2)
    return bins


def _absorb(b: dict, e: dict) -> None:
    peak = int(e.get("peak_stress") or 0)
    if peak > b["peak"]:
        b["peak"] = peak
    mood = e.get("mood")
    if mood in MOOD_RANK and (b["mood"] is None or MOOD_RANK[mood] > MOOD_RANK.get(b["mood"], -1)):
        b["mood"] = mood


def reasons_of(episodes: list[dict], records: list[dict] | None = None) -> dict:
    """{"confirmed": {reason: n}, "guessed": {reason: n}} for the donut.

    Confirmed counts the parent's answers: each episode with `confirmed`, plus
    confirmation records of the day that are tied to no listed episode (an
    answer given without an episode, or one whose cry the process no longer
    holds). Guessed counts the episodes without an answer by their `need`; a
    null need counts nowhere. Every reason appears with at least 0; an
    "unknown" answer appears under "unknown" in confirmed.
    """
    confirmed = {r: 0 for r in REASONS}
    guessed = {r: 0 for r in REASONS}
    ids = {e.get("id") for e in episodes}
    for e in episodes:
        if e.get("confirmed"):
            confirmed[e["confirmed"]] = confirmed.get(e["confirmed"], 0) + 1
        elif e.get("need"):
            guessed[e["need"]] = guessed.get(e["need"], 0) + 1
    for r in records or []:
        answer = r.get("answer")
        if not isinstance(answer, str) or not answer:
            continue
        if r.get("episode_id") in ids:
            continue                                     # already counted through the episode
        confirmed[answer] = confirmed.get(answer, 0) + 1
    return {"confirmed": confirmed, "guessed": guessed}


def episodes_for_charts(episodes: list[dict]) -> list[dict]:
    """The day's episodes, newest first, with `start_h` and `end_h` added for the strip and the line."""
    out = []
    for e in episodes:
        start_h, end_h = span_of(e)
        out.append({
            "id": e.get("id"), "start": e.get("start"), "end": e.get("end"),
            "start_h": start_h, "end_h": end_h,
            "duration_s": e.get("duration_s", 0.0), "peak_stress": e.get("peak_stress", 0),
            "mean_stress": e.get("mean_stress", 0), "mood": e.get("mood"),
            "need": e.get("need"), "need_conf": e.get("need_conf", 0.0),
            "need_dist": e.get("need_dist") or {}, "confirmed": e.get("confirmed"),
            "context": e.get("context") or {}, "context_known": e.get("context_known") or [],
        })
    return out


def week_of(store, today: str, days: int = 7, started: str | None = None) -> list[dict]:
    """`days` entries ending on `today`: cries, minutes and average peak per day.

    Days before the process started carry `before_start: true`; the store
    cannot know about them, so their zeros mean "not watched", not "quiet".
    """
    last = date.fromisoformat(today)
    start_day = (started or started_iso())[:10]
    out = []
    for i in range(days - 1, -1, -1):
        d = last - timedelta(days=i)
        day = d.isoformat()
        s = store.summary(day)
        out.append({
            "day": day, "weekday": WEEKDAYS[d.weekday()],
            "count": s["count"], "minutes": s["crying_minutes"], "avg_stress": s["avg_stress"],
            "before_start": day < start_day,
        })
    return out


def today_payload(store, records: list[dict] | None = None, day: str | None = None,
                  now: str | None = None, started: str | None = None) -> dict:
    """The body of GET /api/today."""
    summary = store.summary(day)
    day = summary["day"]
    episodes = store.today(day)
    return {
        "day": day,
        "started": started or started_iso(),
        "now": now or now_iso(),
        "summary": {"count": summary["count"], "crying_minutes": summary["crying_minutes"],
                    "avg_stress": summary["avg_stress"]},
        "hours": hours_of(episodes, day),
        "reasons": reasons_of(episodes, records),
        "episodes": episodes_for_charts(episodes),
    }


def week_payload(store, today: str | None = None, started: str | None = None) -> dict:
    """The body of GET /api/week."""
    today = today or store.summary()["day"]
    started = started or started_iso()
    return {"started": started, "days": week_of(store, today, 7, started)}


def started_iso() -> str:
    return _iso(STARTED)


def now_iso() -> str:
    return _iso(time.time())


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")
