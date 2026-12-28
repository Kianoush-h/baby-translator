"""Privacy: nothing is written during a session except the confirmation the parent asks for."""

import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from babytranslator import server
from babytranslator.context import Context
from babytranslator.feedback import FeedbackStore
from babytranslator.reasons import PersonalReasonModel
from babytranslator.server import SAMPLE_RATE, app
from test_pipeline import cry_like, silence

client = TestClient(app)


@pytest.fixture
def store(tmp_path, monkeypatch):
    store = FeedbackStore(tmp_path / "feedback")
    monkeypatch.setattr(server, "FEEDBACK", store)
    monkeypatch.setattr(server, "REASONS", PersonalReasonModel(store))
    monkeypatch.setattr(server, "FEEDBACK_INTERVAL_S", 0.5)
    return store


def files(root):
    return sorted(p.name for p in root.rglob("*") if p.is_file()) if root.exists() else []


def test_nothing_is_written_during_a_session_until_the_parent_confirms(store, tmp_path):
    data_root = tmp_path
    with client.websocket_connect("/ws") as ws:
        for i in range(12):
            ws.send_bytes((cry_like() if i % 3 else silence()).astype("<f4").tobytes())
            ws.receive_json()
            assert files(data_root) == [], "audio or records appeared without a confirmation"
        ws.send_text("context {\"age_months\": 3}")
        ws.send_bytes(cry_like().astype("<f4").tobytes())
        ws.receive_json()
        assert files(data_root) == []
        ws.send_text("feedback hungry")
        assert ws.receive_json()["feedback"] == "saved"
    names = files(data_root)
    assert len(names) == 2
    assert any(n.endswith("-hungry.wav") for n in names) and any(n.endswith(".jsonl") for n in names)


def test_confirmation_clip_is_bounded_to_ten_seconds(tmp_path):
    import soundfile as sf
    store = FeedbackStore(tmp_path, max_clip_s=10)
    long_audio = np.zeros(SAMPLE_RATE * 40, dtype=np.float32)
    record = store.save("tired", Context(), {}, long_audio, SAMPLE_RATE)
    audio, sr = sf.read(tmp_path / record["audio"])
    assert len(audio) == 10 * SAMPLE_RATE


def test_answers_are_validated_and_filenames_safe(tmp_path):
    store = FeedbackStore(tmp_path)
    for bad in ("../../etc/passwd", "hungry.wav", "HUNGRY", "", "lonely\n", "x" * 1000):
        with pytest.raises(ValueError):
            store.save(bad, Context(), {}, cry_like(), SAMPLE_RATE)
    with pytest.raises(ValueError):
        store.save("hungry", Context(), {}, cry_like(), SAMPLE_RATE, embedding=np.zeros(5000))
    assert files(tmp_path) == []
    record = store.save("hungry", Context(), {"hungry": 0.9, "<script>": 0.1}, cry_like(), SAMPLE_RATE)
    assert record["audio"].endswith("-hungry.wav") and "/" not in record["audio"]


def test_one_confirmation_per_interval_per_connection(store):
    with client.websocket_connect("/ws") as ws:
        for _ in range(4):
            ws.send_bytes(cry_like().astype("<f4").tobytes())
            ws.receive_json()
        ws.send_text("feedback hungry")
        assert ws.receive_json()["feedback"] == "saved"
        ws.send_text("feedback tired")
        assert ws.receive_json()["feedback"] == "too_soon"
        ws.send_text("feedback nonsense")
        assert ws.receive_json()["feedback"] == "rejected"
        time.sleep(0.6)
        ws.send_text("feedback tired")
        assert ws.receive_json()["feedback"] == "saved"
    assert store.count() == 2


def test_delete_endpoint_removes_records_clips_and_the_personal_model(store):
    with client.websocket_connect("/ws") as ws:
        for _ in range(4):
            ws.send_bytes(cry_like().astype("<f4").tobytes())
            ws.receive_json()
        ws.send_text("feedback hungry")
        assert ws.receive_json()["feedback"] == "saved"
    summary = client.get("/api/feedback").json()
    assert summary["count"] == 1 and summary["bytes"] > 0
    reply = client.delete("/api/feedback").json()
    assert reply["deleted"] == {"records": 1, "clips": 1}
    assert reply["count"] == 0 and reply["learning"]["confirmations"] == 0
    assert files(store.root) == []
    assert client.delete("/api/feedback", headers={"origin": "https://evil.example"}).status_code == 403


def test_logs_carry_no_audio_or_context(store, caplog):
    import logging
    with caplog.at_level(logging.DEBUG):
        with client.websocket_connect("/ws") as ws:
            ws.send_text('context {"age_months": 7, "hours_since_feed": 3}')
            for _ in range(4):
                ws.send_bytes(cry_like().astype("<f4").tobytes())
                ws.receive_json()
            ws.send_text("feedback hungry")
            ws.receive_json()
    text = caplog.text
    assert "age_months" not in text and "hungry" not in text and "7" not in text.replace("127.0.0.1", "")
