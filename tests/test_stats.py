"""Day and week aggregates for the Today charts (stats.py) and the two routes that serve them."""

from datetime import datetime, timedelta

from babytranslator.episodes import Episode, EpisodeStore
from babytranslator.stats import (hour_decimal, hours_of, reasons_of, span_of, today_payload,
                                  week_of, week_payload)

DAY = "2026-12-28"


def stamp(day: str, hms: str) -> str:
    """A local ISO stamp like episodes.py writes, for a wall-clock time on `day`."""
    return datetime.fromisoformat(f"{day}T{hms}").astimezone().isoformat(timespec="seconds")


def episode(start: str, seconds: float, *, day: str = DAY, peak: int = 40, mood: str = "fussy",
            need: str | None = "hungry", confirmed: str | None = None, eid: str = "e1") -> dict:
    begin = datetime.fromisoformat(f"{day}T{start}")
    end = begin + timedelta(seconds=seconds)
    return {"id": eid, "start": stamp(day, start), "end": stamp(end.strftime("%Y-%m-%d"), end.strftime("%H:%M:%S")),
            "duration_s": seconds, "peak_stress": peak, "mean_stress": peak - 10, "mood": mood,
            "need": need, "need_conf": 0.5 if need else 0.0, "need_dist": {}, "confirmed": confirmed,
            "context": {}, "context_known": []}


def store_with(*episodes: dict) -> EpisodeStore:
    store = EpisodeStore()
    for e in episodes:
        store.add(Episode(**{k: v for k, v in e.items()}))
    return store


def test_hour_decimal_reads_the_wall_clock_in_the_stamp():
    assert hour_decimal("2026-12-28T09:46:30-05:00") == 9.775
    assert hour_decimal("2026-12-28T00:00:00+02:00") == 0.0
    assert hour_decimal("2026-12-28T23:59:59") == 23.9997


def test_empty_day_has_24_zero_hours_and_zero_reasons():
    hours = hours_of([], DAY)
    assert len(hours) == 24 and [h["hour"] for h in hours] == list(range(24))
    assert all(h["count"] == 0 and h["minutes"] == 0 and h["peak"] == 0 and h["mood"] is None for h in hours)
    assert reasons_of([]) == {"confirmed": {r: 0 for r in ("hungry", "tired", "discomfort", "pain", "burping", "lonely")},
                              "guessed": {r: 0 for r in ("hungry", "tired", "discomfort", "pain", "burping", "lonely")}}
    body = today_payload(EpisodeStore(), [], DAY, now=stamp(DAY, "10:00:00"), started=stamp(DAY, "09:40:00"))
    assert body["day"] == DAY and body["episodes"] == [] and body["summary"] == {"count": 0, "crying_minutes": 0.0, "avg_stress": 0}
    assert body["now"].startswith(DAY) and body["started"].startswith(DAY)


def test_one_cry_at_0946_of_8_s_lands_in_hour_9():
    hours = hours_of([episode("09:46:00", 8, peak=57, mood="fussy")], DAY)
    assert hours[9] == {"hour": 9, "count": 1, "minutes": 0.13, "peak": 57, "mood": "fussy"}
    assert sum(h["count"] for h in hours) == 1 and round(sum(h["minutes"] for h in hours), 2) == 0.13
    assert span_of(episode("09:46:00", 8)) == (9.7667, 9.7689)


def test_a_cry_over_the_hour_boundary_splits_by_seconds():
    hours = hours_of([episode("09:59:50", 20, peak=70, mood="distressed")], DAY)
    assert hours[9]["minutes"] == 0.17 and hours[10]["minutes"] == 0.17          # 10 s each
    assert hours[9]["count"] == 1 and hours[10]["count"] == 0                      # counted where it started
    assert hours[9]["mood"] == hours[10]["mood"] == "distressed" and hours[10]["peak"] == 70


def test_the_hours_mood_is_the_strongest_seen_and_other_days_are_skipped():
    hours = hours_of([episode("14:10:00", 30, mood="calm", peak=20, eid="e1"),
                      episode("14:20:00", 30, mood="distressed", peak=80, eid="e2"),
                      episode("14:30:00", 30, mood="fussy", peak=50, eid="e3"),
                      episode("14:30:00", 600, day="2026-12-27", mood="distressed", peak=99, eid="e4")], DAY)
    assert hours[14]["count"] == 3 and hours[14]["mood"] == "distressed" and hours[14]["peak"] == 80
    assert hours[14]["minutes"] == 1.5


def test_a_cry_over_midnight_is_clipped_to_the_day_it_started():
    e = episode("23:59:30", 90, eid="e1")
    assert e["end"][:10] == "2026-12-29"
    assert span_of(e) == (23.9917, 24.0)
    hours = hours_of([e], DAY)
    assert hours[23]["minutes"] == 0.5 and sum(h["minutes"] for h in hours) == 0.5
    assert hours_of([e], "2026-12-29")[0]["count"] == 0                            # it belongs to the 28th


def test_confirmed_counts_once_and_never_as_a_guess():
    episodes = [episode("09:00:00", 5, need="tired", confirmed="hungry", eid="e1"),
                episode("10:00:00", 5, need="tired", eid="e2"),
                episode("11:00:00", 5, need=None, eid="e3"),                       # unclear: counts nowhere
                episode("12:00:00", 5, need="pain", confirmed="unknown", eid="e4")]
    r = reasons_of(episodes)
    assert r["confirmed"]["hungry"] == 1 and r["confirmed"]["tired"] == 0 and r["confirmed"]["unknown"] == 1
    assert r["guessed"] == {"hungry": 0, "tired": 1, "discomfort": 0, "pain": 0, "burping": 0, "lonely": 0}
    assert sum(r["guessed"].values()) == 1


def test_records_tied_to_no_listed_episode_count_as_confirmed():
    episodes = [episode("09:00:00", 5, confirmed="hungry", eid="e1")]
    records = [{"answer": "hungry", "episode_id": "e1"},          # the same answer, through the episode: not twice
               {"answer": "burping", "episode_id": None},         # answered without an episode
               {"answer": "tired", "episode_id": "e77"},          # a cry this process no longer holds
               {"answer": 5}]                                     # junk is ignored
    r = reasons_of(episodes, records)
    assert r["confirmed"]["hungry"] == 1 and r["confirmed"]["burping"] == 1 and r["confirmed"]["tired"] == 1
    assert sum(r["confirmed"].values()) == 3


def test_week_has_seven_days_ending_today_and_marks_days_before_the_start():
    store = store_with(episode("09:00:00", 60, peak=40, eid="e1"),
                       episode("10:00:00", 120, peak=60, eid="e2"),
                       episode("08:00:00", 30, day="2026-12-26", peak=20, eid="e3"))
    days = week_of(store, DAY, started=stamp("2026-12-25", "09:40:00"))
    assert [d["day"] for d in days] == ["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25",
                                        "2026-12-26", "2026-12-27", "2026-12-28"]
    assert [d["weekday"] for d in days] == ["Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "Mon"]
    assert days[-1] == {"day": DAY, "weekday": "Mon", "count": 2, "minutes": 3.0, "avg_stress": 50, "before_start": False}
    assert days[4]["count"] == 1 and days[4]["minutes"] == 0.5 and days[4]["before_start"] is False
    assert days[5] == {"day": "2026-12-27", "weekday": "Sun", "count": 0, "minutes": 0.0, "avg_stress": 0, "before_start": False}
    assert [d["before_start"] for d in days[:3]] == [True, True, True] and days[3]["before_start"] is False
    body = week_payload(store, DAY, started=stamp(DAY, "09:40:00"))
    assert body["started"] == stamp(DAY, "09:40:00") and len(body["days"]) == 7
    assert sum(d["before_start"] for d in body["days"]) == 6


def test_today_payload_carries_hours_reasons_and_episodes_with_their_hours():
    store = store_with(episode("09:46:00", 8, peak=57, eid="e1"),
                       episode("14:00:00", 30, peak=70, mood="distressed", need="tired", confirmed="tired", eid="e2"))
    body = today_payload(store, [], DAY, now=stamp(DAY, "15:00:00"), started=stamp(DAY, "09:40:00"))
    assert body["summary"] == {"count": 2, "crying_minutes": 0.6, "avg_stress": 64}
    assert body["hours"][9]["count"] == 1 and body["hours"][14]["mood"] == "distressed"
    assert body["reasons"]["confirmed"]["tired"] == 1 and body["reasons"]["guessed"]["hungry"] == 1
    eps = body["episodes"]
    assert [e["id"] for e in eps] == ["e2", "e1"]                                  # newest first
    assert eps[1]["start_h"] == 9.7667 and eps[1]["end_h"] == 9.7689 and eps[1]["confirmed"] is None
    assert set(eps[0]) >= {"id", "start", "end", "start_h", "end_h", "duration_s", "peak_stress", "mean_stress",
                           "mood", "need", "need_conf", "confirmed", "context"}


def test_routes_answer_with_the_chart_shapes_and_refuse_a_bad_token(monkeypatch):
    from fastapi.testclient import TestClient
    from babytranslator import server
    from babytranslator.feedback import FeedbackStore
    from test_server import fresh_episode_store
    store = fresh_episode_store(monkeypatch)
    monkeypatch.setattr(server, "FEEDBACK", FeedbackStore(server.ROOT / "data" / "no-such-folder"))
    client = TestClient(server.app)
    today_day = store.summary()["day"]
    store.add(Episode(**episode("09:46:00", 8, day=today_day, peak=57, need="hungry", eid="e1")))
    body = client.get("/api/today").json()
    assert set(body) == {"day", "started", "now", "summary", "hours", "reasons", "episodes"}
    assert body["day"] == today_day and len(body["hours"]) == 24 and body["hours"][9]["count"] == 1
    assert body["reasons"]["guessed"]["hungry"] == 1 and body["episodes"][0]["start_h"] == 9.7667
    week = client.get("/api/week").json()
    assert set(week) == {"started", "days"} and len(week["days"]) == 7 and week["days"][-1]["day"] == today_day
    assert week["days"][-1]["count"] == 1 and week["days"][-1]["before_start"] is False
    monkeypatch.setenv("BT_TOKEN", "s3cret")
    assert client.get("/api/today").status_code == 401
    assert client.get("/api/week", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/today", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert client.get("/api/week", headers={"origin": "https://evil.example", "Authorization": "Bearer s3cret"}).status_code == 403
