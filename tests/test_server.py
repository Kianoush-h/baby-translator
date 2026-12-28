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
