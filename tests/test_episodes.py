"""Cry episodes: assembled from the per-second stream, listed per day, exported."""

import numpy as np

from babytranslator.context import Context
from babytranslator.episodes import EpisodeStore, EpisodeTracker
from babytranslator.pipeline import Analysis

DIST = {"hungry": 0.5, "tired": 0.1, "discomfort": 0.1, "pain": 0.1, "burping": 0.1, "lonely": 0.1}


def window(crying: bool, stress: int = 0, need_dist: dict | None = None) -> Analysis:
    return Analysis(t=0.0, crying=crying, cry_prob=0.9 if crying else 0.1,
                    need="hungry" if crying else None, need_conf=0.5 if crying else 0.0,
                    need_dist=(need_dist if need_dist is not None else DIST) if crying else {},
                    mood="distressed" if stress >= 45 else ("fussy" if crying else "calm"),
                    stress=stress, level_db=-20.0, f0_hz=450.0)


class Clock:
    def __init__(self, t: float = 1_700_000_000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t


def feed(tracker, ctx, windows):
    closed = []
    for w in windows:
        ep = tracker.update(w, ctx)
        if ep is not None:
            closed.append(ep)
    return closed


def test_episode_opens_on_crying_and_closes_after_the_gap():
    store = EpisodeStore()
    tracker = EpisodeTracker(store, gap_s=5, min_s=2, clock=Clock())
    ctx = Context.from_dict({"hours_since_feed": 3})
    cries = [window(True, s) for s in (20, 40, 60, 55)]
    assert feed(tracker, ctx, cries) == []
    assert tracker.current() == {"id": "e1", "seconds": 4.0}
    assert feed(tracker, ctx, [window(False, 30)] * 4) == []      # gap not over yet
    closed = feed(tracker, ctx, [window(False, 10)])
    assert len(closed) == 1
    ep = closed[0]
    assert ep.id == "e1" and ep.duration_s == 4.0
    assert ep.peak_stress == 60 and ep.mood == "distressed" and ep.mean_stress == 44
    assert ep.need == "hungry" and ep.need_conf == 0.5
    assert ep.context["hours_since_feed"] == 3 and "3 h since the last feed" in ep.context_known
    assert ep.end > ep.start and ep.start[:4] == "2023"
    assert tracker.current() is None
    assert store.today(ep.start[:10])[0]["id"] == "e1"


def test_short_blips_do_not_count_but_still_consume_an_id():
    store = EpisodeStore()
    tracker = EpisodeTracker(store, gap_s=3, min_s=2)
    assert feed(tracker, Context(), [window(True, 10)] + [window(False)] * 3) == []
    assert store.today() == []
    assert feed(tracker, Context(), [window(True, 10)] * 2 + [window(False)] * 3)[0].id == "e2"


def test_pauses_shorter_than_the_gap_stay_in_one_episode():
    tracker = EpisodeTracker(EpisodeStore(), gap_s=5, min_s=2)
    seq = [window(True, 30)] * 3 + [window(False)] * 4 + [window(True, 50)] * 2 + [window(False)] * 5
    closed = feed(tracker, Context(), seq)
    assert len(closed) == 1
    assert closed[0].duration_s == 9.0 and closed[0].peak_stress == 50


def test_unclear_need_when_the_mean_distribution_is_flat():
    flat = {r: round(1 / 6, 3) for r in DIST}
    tracker = EpisodeTracker(EpisodeStore(), gap_s=2, min_s=2)
    closed = feed(tracker, Context(), [window(True, 30, flat)] * 3 + [window(False)] * 2)
    assert closed[0].need is None and closed[0].need_conf < 0.3


def test_flush_closes_an_open_episode_and_keeps_a_clip():
    tracker = EpisodeTracker(EpisodeStore(), gap_s=5, min_s=2, clock=Clock())
    for i in range(3):
        tracker.update(window(True, 30), Context(), audio=np.full(100, i, dtype=np.float32),
                       embedding=np.arange(4))
    ep = tracker.flush()
    assert ep is not None and ep.duration_s == 3.0
    clip = tracker.clip(ep.id)
    assert clip is not None and clip.audio.size == 300 and clip.embedding.tolist() == [0, 1, 2, 3]
    assert tracker.clip("nope") is None
    assert tracker.flush() is None


def test_clip_expires():
    clock = Clock()
    tracker = EpisodeTracker(EpisodeStore(), gap_s=1, min_s=1, clock=clock)
    ep = feed(tracker, Context(), [window(True, 30)] * 2 + [window(False)])[0]
    assert tracker.clip(ep.id) is not None
    clock.t += 1000
    assert tracker.clip(ep.id) is None


def test_summary_counts_minutes_and_average_peak_stress():
    store = EpisodeStore()
    tracker = EpisodeTracker(store, gap_s=2, min_s=2)
    feed(tracker, Context(), [window(True, 40)] * 30 + [window(False)] * 2)
    feed(tracker, Context(), [window(True, 80)] * 60 + [window(False)] * 2)
    s = store.summary()
    assert s["count"] == 2 and s["crying_minutes"] == 1.5 and s["avg_stress"] == 60
    assert [e["id"] for e in store.today()] == ["e2", "e1"]      # newest first
    assert store.summary("1999-01-01") == {"day": "1999-01-01", "count": 0, "crying_minutes": 0.0, "avg_stress": 0}


def test_confirm_marks_the_episode():
    store = EpisodeStore()
    tracker = EpisodeTracker(store, gap_s=2, min_s=2)
    ep = feed(tracker, Context(), [window(True, 40)] * 3 + [window(False)] * 2)[0]
    assert store.confirm(ep.id, "tired") and store.get(ep.id).confirmed == "tired"
    assert not store.confirm("e99", "tired")
    assert store.today()[0]["confirmed"] == "tired"


def test_csv_has_episode_and_confirmation_rows():
    store = EpisodeStore()
    tracker = EpisodeTracker(store, gap_s=2, min_s=2)
    ep = feed(tracker, Context.from_dict({"age_months": 2, "teething_or_vaccine": True}),
              [window(True, 40)] * 3 + [window(False)] * 2)[0]
    store.confirm(ep.id, "hungry")
    text = store.csv([{"time": "20261227-101500", "answer": "hungry", "episode_id": ep.id,
                       "context": {"age_months": 2}, "model_dist": DIST}])
    lines = text.strip().split("\n")
    assert lines[0].startswith("kind,id,start,end,duration_s,peak_stress,mean_stress,mood,need,need_conf,confirmed,age_months")
    assert lines[1].startswith(f"episode,{ep.id},") and ",hungry,0.5,hungry,2.0,,,,1" in lines[1]
    assert lines[2].startswith(f"confirmation,{ep.id},2026-12-27T10:15:00") and lines[2].endswith(",hungry,0.5,hungry,2,,,,0")
    assert store.csv([], day="1999-01-01").strip() == lines[0]


def test_feedback_records_are_listed_per_day(tmp_path):
    from babytranslator.feedback import FeedbackStore
    store = FeedbackStore(tmp_path)
    assert store.records() == []
    store.save("hungry", Context(), {}, None, 16000)
    assert [r["answer"] for r in store.records()] == ["hungry"]
    assert store.records("19990101") == []


def run_pipeline(frames, skipped=None):
    """Frames through a real Pipeline and tracker; returns the closed episodes."""
    from babytranslator.pipeline import Pipeline
    from test_pipeline import SR
    pipe, tracker, closed = Pipeline(sr=SR), EpisodeTracker(EpisodeStore()), []
    for i, audio in enumerate(frames):
        stale = (skipped or {}).get(i, [])
        result = pipe.analyse(audio, stale)
        ep = tracker.update(result, Context(), audio.size / SR, audio, None,
                            skipped_s=sum(a.size for a in stale) / SR)
        if ep is not None:
            closed.append(ep)
    ep = tracker.flush()
    return closed + ([ep] if ep else [])


def test_a_ten_second_cry_is_about_ten_seconds_long():
    from test_pipeline import cry_like, silence
    one_second = run_pipeline([cry_like()] * 10 + [silence()] * 15)
    assert len(one_second) == 1 and 10 <= one_second[0].duration_s <= 13
    five_second_frames = run_pipeline([cry_like(5.0)] * 2 + [silence(5.0)] * 4)
    assert len(five_second_frames) == 1 and five_second_frames[0].duration_s == 10.0
    assert five_second_frames[0].end > five_second_frames[0].start


def test_skipped_time_moves_the_clock_but_never_stretches_the_cry():
    from test_pipeline import cry_like, silence
    # the server was behind: each scored window arrives with 4 unscored seconds before it
    frames = [cry_like()] * 2 + [silence()] * 3
    skipped = {0: [cry_like()] * 4, 1: [cry_like()] * 4, 2: [silence()] * 4, 3: [silence()] * 4, 4: [silence()] * 4}
    episodes = run_pipeline(frames, skipped)
    assert len(episodes) == 1
    assert episodes[0].duration_s <= 10.0            # never more than the cry actually heard
    assert episodes[0].duration_s >= 6.0             # the scored span from the first to the last crying window
    tracker = EpisodeTracker(EpisodeStore(), gap_s=5, min_s=2)
    assert tracker.update(window(True, 30), Context(), 1.0, skipped_s=4.0) is None
    assert tracker.current() == {"id": "e1", "seconds": 1.0}
    tracker.update(window(True, 30), Context(), 1.0)
    ep = tracker.update(window(False), Context(), 1.0, skipped_s=4.0)   # skipped quiet counts toward the gap
    assert ep is not None and ep.duration_s == 2.0                      # and never toward the cry
