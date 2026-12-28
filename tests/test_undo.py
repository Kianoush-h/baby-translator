"""Confirmations survive a restart and a wrong tap can be undone."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from babytranslator import server
from babytranslator.context import Context
from babytranslator.feedback import FeedbackStore
from babytranslator.reasons import PersonalReasonModel
from babytranslator.server import app
from test_pipeline import cry_like, silence
from test_reasons import fake_embedding
from test_server import fresh_episode_store, stream, stream_until_closed

client = TestClient(app)


@pytest.fixture
def store(tmp_path, monkeypatch):
    store = FeedbackStore(tmp_path / "feedback")
    monkeypatch.setattr(server, "FEEDBACK", store)
    monkeypatch.setattr(server, "REASONS", PersonalReasonModel(store))
    monkeypatch.setattr(server, "FEEDBACK_INTERVAL_S", 0.0)
    fresh_episode_store(monkeypatch)
    return store


def test_model_refits_from_stored_records_on_startup(tmp_path):
    rng = np.random.default_rng(0)
    store = FeedbackStore(tmp_path)
    for i in range(12):
        reason = "hungry" if i % 2 else "lonely"
        store.save(reason, Context(age_months=2), {}, None, 16000, fake_embedding(reason, rng))
    restarted = PersonalReasonModel(FeedbackStore(tmp_path), None, min_confirmations=10)   # a new process
    status = restarted.status()
    assert status["confirmations"] == 12 and status["personal"] is True
    dist = restarted.distribution(np.zeros(16000), 16000, Context(age_months=2).features(),
                                 fake_embedding("lonely", rng))
    assert max(dist, key=dist.get) == "lonely"


def test_delete_last_removes_record_and_clip_only_for_the_newest(tmp_path):
    store = FeedbackStore(tmp_path)
    store.save("hungry", Context(), {}, np.ones(16000, dtype=np.float32) * 0.1, 16000)
    store.save("tired", Context(), {}, np.ones(16000, dtype=np.float32) * 0.1, 16000)
    assert store.count() == 2 and len(list(tmp_path.glob("*.wav"))) == 2
    gone = store.delete_last()
    assert gone["answer"] == "tired"
    assert store.count() == 1 and store.last()["answer"] == "hungry"
    assert len(list(tmp_path.glob("*.wav"))) == 1
    assert store.delete_last()["answer"] == "hungry"
    assert store.count() == 0 and store.delete_last() is None and store.last() is None
    assert list(tmp_path.glob("*")) == []


def test_undo_endpoint_clears_the_episode_answer_and_the_learning_state(store):
    with client.websocket_connect("/ws") as ws:
        stream(ws, [cry_like()] * 4)
        messages = stream_until_closed(ws, [silence()] * 14)
        closed = next(m["closed"] for m in messages if "closed" in m)
        ws.send_text(f"feedback hungry {closed['id']}")
        reply = ws.receive_json()
        assert reply["feedback"] == "saved" and reply["episodes"][0]["confirmed"] == "hungry"
    assert client.get("/api/feedback").json()["count"] == 1
    undone = client.delete("/api/feedback/last")
    assert undone.status_code == 200
    body = undone.json()
    assert body["undone"]["answer"] == "hungry" and body["undone"]["episode_id"] == closed["id"]
    assert body["count"] == 0 and body["learning"]["confirmations"] == 0
    assert body["episodes"][0]["confirmed"] is None
    assert sorted(p.name for p in store.root.glob("*")) == []
    again = client.delete("/api/feedback/last")
    assert again.status_code == 404 and again.json()["detail"]["error"] == "nothing_to_undo"
    assert client.delete("/api/feedback/last", headers={"origin": "https://evil.example"}).status_code == 403
