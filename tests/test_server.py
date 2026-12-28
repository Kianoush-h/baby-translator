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
