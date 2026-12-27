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
