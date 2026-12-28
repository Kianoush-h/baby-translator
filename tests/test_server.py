"""Server tests: health, static page, and the WebSocket analysis protocol."""

import numpy as np
from fastapi.testclient import TestClient

from babytranslator.server import SAMPLE_RATE, app
from test_pipeline import cry_like, silence

client = TestClient(app)


def test_health():
    body = client.get("/api/health").json()
    assert body["ok"] is True
    assert body["sample_rate"] == SAMPLE_RATE


def test_index_and_assets_are_served():
    assert "Baby Translator" in client.get("/").text
    assert client.get("/app.js").status_code == 200
    assert client.get("/worklet.js").status_code == 200
    assert client.get("/features.js").status_code == 200


def test_websocket_returns_one_analysis_per_window():
    with client.websocket_connect("/ws") as ws:
        for _ in range(4):
            ws.send_bytes(cry_like().astype("<f4").tobytes())
            result = ws.receive_json()
        assert result["crying"] is True
        assert set(result) >= {"t", "crying", "cry_prob", "need", "mood", "stress", "level_db"}
        ws.send_text("reset")
        ws.send_bytes(silence().astype("<f4").tobytes())
        fresh = ws.receive_json()
        assert fresh["t"] == 1.0
        assert fresh["crying"] is False


def test_tiny_frames_are_ignored():
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(np.zeros(100, dtype="<f4").tobytes())
        ws.send_bytes(cry_like().astype("<f4").tobytes())
        assert ws.receive_json()["t"] == 1.0


def test_context_frame_is_echoed_and_feedback_is_stored(tmp_path, monkeypatch):
    from babytranslator import server
    from babytranslator.feedback import FeedbackStore
    from babytranslator.reasons import PersonalReasonModel
    store = FeedbackStore(tmp_path)
    monkeypatch.setattr(server, "FEEDBACK", store)
    monkeypatch.setattr(server, "REASONS", PersonalReasonModel(store))
    with client.websocket_connect("/ws") as ws:
        ws.send_text('context {"hours_since_feed": 4, "age_months": 2}')
        for _ in range(4):
            ws.send_bytes(cry_like().astype("<f4").tobytes())
            result = ws.receive_json()
        assert result["crying"] is True
        assert "4 h since the last feed" in result["context_known"]
        ws.send_text("feedback hungry")
        reply = ws.receive_json()
        assert reply["feedback"] == "saved" and reply["count"] == 1
        assert reply["learning"]["confirmations"] == 1
        ws.send_text("feedback nonsense")
        assert ws.receive_json() == {"feedback": "rejected"}
    records = list(tmp_path.glob("*.jsonl"))
    assert len(records) == 1
    assert len(list(tmp_path.glob("*.wav"))) == 1


def fresh_episode_store(monkeypatch):
    from babytranslator import server
    from babytranslator.episodes import EpisodeStore
    store = EpisodeStore()
    monkeypatch.setattr(server, "EPISODES", store)
    return store


def stream(ws, windows):
    """Send windows one by one; return the message that answered each."""
    out = []
    for w in windows:
        ws.send_bytes(w.astype("<f4").tobytes())
        out.append(ws.receive_json())
    return out


def stream_until_closed(ws, windows):
    """Send windows; return their analyses plus the one episodes message among them."""
    out = stream(ws, windows)
    out.append(ws.receive_json())                    # the closing window answered twice
    assert sum(1 for m in out if "episodes" in m) == 1
    return out


def test_episode_message_follows_a_cry_and_the_endpoint_lists_it(monkeypatch):
    store = fresh_episode_store(monkeypatch)
    assert client.get("/api/episodes").json() == {"day": store.summary()["day"], "episodes": [], "summary": store.summary()}
    with client.websocket_connect("/ws") as ws:
        ws.send_text('context {"hours_since_feed": 2}')
        last = stream(ws, [cry_like()] * 4)[-1]
        assert last["crying"] is True
        assert last["episode"]["id"] == "e1" and last["episode"]["seconds"] >= 3
        # the cry stops; after the 10 s gap one extra message closes the episode
        messages = stream_until_closed(ws, [silence()] * 14)
    msg = next(m for m in messages if "episodes" in m)
    assert msg["closed"]["id"] == "e1" and msg["closed"]["duration_s"] >= 3
    assert msg["closed"]["context"]["hours_since_feed"] == 2
    assert msg["episodes"][0] == msg["closed"]
    assert msg["summary"]["count"] == 1
    assert all(m["episode"] is None for m in messages[-3:] if "crying" in m)
    body = client.get("/api/episodes").json()
    assert body["episodes"][0]["id"] == "e1" and body["summary"]["count"] == 1


def test_open_episode_is_stored_when_the_connection_ends(monkeypatch):
    store = fresh_episode_store(monkeypatch)
    with client.websocket_connect("/ws") as ws:
        stream(ws, [cry_like()] * 3)
    assert [e["id"] for e in store.today()] == ["e1"]
    assert store.today()[0]["duration_s"] >= 2


def test_bad_context_numbers_never_reach_the_episode_record_or_the_csv(monkeypatch):
    store = fresh_episode_store(monkeypatch)
    with client.websocket_connect("/ws") as ws:
        ws.send_text('context {"hours_since_feed": NaN, "hours_awake": Infinity, "hours_since_diaper": 1e308, "age_months": -Infinity}')
        stream(ws, [cry_like()] * 3)
    ep = store.today()[0]
    assert ep["context"]["hours_since_feed"] is None and ep["context"]["hours_awake"] is None
    assert ep["context"]["hours_since_diaper"] == 48.0 and ep["context"]["age_months"] is None
    text = client.get("/api/episodes").text + client.get("/api/episodes.csv").text
    for bad in ("NaN", "Infinity", "inf", "1e+308", "1e308"):
        assert bad not in text


def test_csv_download_has_episodes_and_confirmations(tmp_path, monkeypatch):
    from babytranslator import server
    from babytranslator.feedback import FeedbackStore
    from babytranslator.reasons import PersonalReasonModel
    store = fresh_episode_store(monkeypatch)
    feedback = FeedbackStore(tmp_path)
    monkeypatch.setattr(server, "FEEDBACK", feedback)
    monkeypatch.setattr(server, "REASONS", PersonalReasonModel(feedback))
    empty = client.get("/api/episodes.csv")
    assert empty.status_code == 200 and empty.headers["content-type"].startswith("text/csv")
    assert empty.headers["content-disposition"].startswith('attachment; filename="baby-translator-')
    assert empty.text.strip().startswith("kind,id,start,end,duration_s")
    with client.websocket_connect("/ws") as ws:
        ws.send_text('context {"age_months": 3}')
        stream(ws, [cry_like()] * 3)
        ws.send_text("feedback tired")
        assert ws.receive_json()["feedback"] == "saved"
    rows = client.get("/api/episodes.csv").text.strip().split("\n")
    assert len(rows) == 3
    assert rows[1].startswith("episode,e1,") and ",3.0," in rows[1]
    assert rows[2].startswith("confirmation,") and ",tired,3.0," in rows[2]
    assert store.today()[0]["id"] == "e1"


def test_answer_is_tied_to_the_episode_and_keeps_the_cry_clip(tmp_path, monkeypatch):
    import soundfile as sf
    from babytranslator import server
    from babytranslator.feedback import FeedbackStore
    from babytranslator.reasons import PersonalReasonModel
    store = fresh_episode_store(monkeypatch)
    feedback = FeedbackStore(tmp_path)
    monkeypatch.setattr(server, "FEEDBACK", feedback)
    monkeypatch.setattr(server, "REASONS", PersonalReasonModel(feedback))
    monkeypatch.setattr(server, "FEEDBACK_INTERVAL_S", 0.0)     # two answers in a row here
    with client.websocket_connect("/ws") as ws:
        ws.send_text('context {"hours_since_feed": 3}')
        stream(ws, [cry_like()] * 4)
        ws.send_text('context {"hours_since_feed": 0}')          # fed after the cry
        messages = stream_until_closed(ws, [silence()] * 14)
        closed = next(m["closed"] for m in messages if "closed" in m)
        ws.send_text(f"feedback hungry {closed['id']}")
        reply = ws.receive_json()
        assert reply["feedback"] == "saved" and reply["episode_id"] == closed["id"]
        assert reply["episodes"][0]["confirmed"] == "hungry"
        ws.send_text("feedback tired e404")                      # unknown episode: kept, no audio
        assert ws.receive_json()["feedback"] == "saved"
    records = [__import__("json").loads(line) for line in open(next(tmp_path.glob("*.jsonl")), encoding="utf-8")]
    assert records[0]["episode_id"] == closed["id"]
    assert records[0]["context"]["hours_since_feed"] == 3          # the context at the time of the cry
    audio, sr = sf.read(tmp_path / records[0]["audio"])
    assert sr == SAMPLE_RATE and abs(audio).max() > 0.1            # the cry, not the silence after it
    assert records[1]["episode_id"] == "e404" and records[1]["audio"] is None
    assert store.get(closed["id"]).confirmed == "hungry"
    assert len(list(tmp_path.glob("*.wav"))) == 1


class SlowDetector:
    """Takes a fixed time per window, like a model on a busy CPU."""

    def __init__(self, delay: float = 0.3):
        self.delay = delay
        self.calls = 0

    def cry_probability(self, audio, sr, feats):
        import time
        time.sleep(self.delay)
        self.calls += 1
        return 0.9


def test_answers_carry_frame_numbers_and_no_drops_when_keeping_up():
    with client.websocket_connect("/ws") as ws:
        for i in range(3):
            ws.send_bytes(cry_like().astype("<f4").tobytes())
            result = ws.receive_json()
            assert result["frame"] == i + 1
            assert result["dropped"] == 0


def test_server_analyses_the_newest_window_and_skips_stale_ones(monkeypatch):
    from babytranslator import server
    slow = SlowDetector(0.3)
    monkeypatch.setattr(server, "DETECTOR", slow)
    with client.websocket_connect("/ws") as ws:
        for _ in range(6):                      # a burst, far faster than 0.3 s per window
            ws.send_bytes(cry_like().astype("<f4").tobytes())
        first = ws.receive_json()
        second = ws.receive_json()
    assert first["frame"] == 1
    assert second["frame"] == 6                 # frames 2 to 5 were skipped, not queued
    assert second["dropped"] == 4
    assert second["t"] == 6.0                   # skipped audio still counts as time heard
    assert slow.calls == 2


def test_each_connection_has_its_own_rolling_buffer(monkeypatch):
    from babytranslator import server
    from babytranslator.detectors import ClapDetector
    shared = ClapDetector(window_s=2.0)
    monkeypatch.setattr(server, "DETECTOR", shared)
    a = server.new_pipeline().detector
    b = server.new_pipeline().detector
    assert a is not b and a.weights is b.weights is shared.weights
    a.absorb(np.ones(SAMPLE_RATE, dtype=np.float32), SAMPLE_RATE)
    assert len(b._buffer) == 0


class StatefulDetector:
    """Remembers its own windows, like the CLAP rolling buffer; fresh() starts empty."""

    def __init__(self):
        self.levels = []

    def fresh(self):
        return StatefulDetector()

    def cry_probability(self, audio, sr, feats):
        self.levels.append(feats.rms_db)
        return 0.9 if np.mean(self.levels[-3:]) > -40 else 0.0


def test_two_connections_hear_only_their_own_audio(monkeypatch):
    """A loud and a silent client interleaved: neither sees the other's windows."""
    from babytranslator import server
    monkeypatch.setattr(server, "DETECTOR", StatefulDetector())
    with client.websocket_connect("/ws") as loud, client.websocket_connect("/ws") as quiet:
        for _ in range(4):
            loud.send_bytes(cry_like().astype("<f4").tobytes())
            quiet.send_bytes(silence().astype("<f4").tobytes())
            a, b = loud.receive_json(), quiet.receive_json()
        assert a["crying"] is True and b["crying"] is False
        assert a["frame"] == 4 and b["frame"] == 4 and a["t"] == 4.0 and b["t"] == 4.0


def test_ten_second_cry_over_the_socket_is_about_ten_seconds(monkeypatch):
    store = fresh_episode_store(monkeypatch)
    with client.websocket_connect("/ws") as ws:
        stream(ws, [cry_like()] * 10)
        messages = stream_until_closed(ws, [silence()] * 14)
    closed = next(m["closed"] for m in messages if "closed" in m)
    assert 10 <= closed["duration_s"] <= 13
    assert store.summary()["crying_minutes"] == round(closed["duration_s"] / 60, 1)
