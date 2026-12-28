"""Failure handling on the server side: bad frames, missing weights, access rules."""

import os

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from babytranslator import server
from babytranslator.security import bind_allowed, encode_token, host_of, origin_allowed, subprotocol_token, token_ok
from babytranslator.server import MAX_FRAME_BYTES, SAMPLE_RATE, app
from test_pipeline import cry_like

client = TestClient(app)


def window() -> bytes:
    return cry_like().astype("<f4").tobytes()


# --- frames -------------------------------------------------------------------

def test_oversized_frame_is_refused_and_the_connection_survives():
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(b"\0" * (MAX_FRAME_BYTES + 4))
        reply = ws.receive_json()
        assert reply["error"] == "frame_too_long"
        ws.send_bytes(window())
        assert ws.receive_json()["frame"] == 1


def test_ten_seconds_is_still_accepted():
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(cry_like(10.0).astype("<f4").tobytes())
        assert ws.receive_json()["t"] == 10.0


def test_frame_with_odd_byte_count_is_refused():
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(window()[:-1])
        assert ws.receive_json()["error"] == "bad_frame"


def test_nan_and_inf_samples_do_not_poison_the_analysis():
    bad = cry_like()
    bad[::7] = np.nan
    bad[::11] = np.inf
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(bad.astype("<f4").tobytes())
        result = ws.receive_json()
    assert np.isfinite(result["level_db"]) and np.isfinite(result["cry_prob"])
    assert result["level_db"] <= 0


def test_bad_json_and_non_object_context_are_reported_not_fatal():
    with client.websocket_connect("/ws") as ws:
        ws.send_text("context {not json")
        assert ws.receive_json()["error"] == "bad_context"
        ws.send_text("context 42")
        assert ws.receive_json()["error"] == "bad_context"
        ws.send_text("context [1, 2]")
        assert ws.receive_json()["error"] == "bad_context"
        ws.send_text("what is this")
        assert ws.receive_json()["error"] == "unknown_frame"
        ws.send_bytes(window())
        assert ws.receive_json()["frame"] == 1


# --- model weights ------------------------------------------------------------

class BrokenDetector:
    ready = False
    error = "Cry detector unavailable. The CLAP weights are not in the local cache."

    def load(self):
        raise RuntimeError(self.error)

    def fresh(self):
        return self

    def cry_probability(self, audio, sr, feats):
        raise RuntimeError(self.error)


def test_missing_weights_show_in_health_and_as_an_error_frame(monkeypatch):
    monkeypatch.setattr(server, "DETECTOR", BrokenDetector())
    health = client.get("/api/health").json()
    assert health["ok"] is False
    assert health["detector_ready"] is False
    assert "weights" in health["detector_error"]
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(window())
        reply = ws.receive_json()
        assert reply["error"] == "detector_unavailable"
        assert "weights" in reply["message"]
        ws.send_bytes(window())                 # still connected, still answered
        assert ws.receive_json()["error"] == "detector_unavailable"


def test_clap_load_failure_is_a_plain_message(monkeypatch):
    from babytranslator import detectors
    from babytranslator.detectors import ClapWeights
    monkeypatch.setattr(detectors, "MODEL_ID", "laion/clap-weights-that-do-not-exist")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    weights = ClapWeights()
    with pytest.raises(RuntimeError) as err:
        weights.load()
    assert "Cry detector unavailable" in str(err.value)
    assert weights.error and weights.ready is False


# --- access rules -------------------------------------------------------------

def test_host_parsing():
    assert host_of("http://localhost:8000") == "localhost"
    assert host_of("192.168.1.5:8000") == "192.168.1.5"
    assert host_of("http://[::1]:8000") == "::1"
    assert host_of("") is None


def test_origin_rules(monkeypatch):
    monkeypatch.delenv("BT_ALLOWED_HOSTS", raising=False)
    assert origin_allowed(None)                          # scripts send no Origin
    assert origin_allowed("http://localhost:8000")
    assert origin_allowed("http://127.0.0.1:8000")
    assert not origin_allowed("https://evil.example")
    assert not origin_allowed("null")
    monkeypatch.setenv("BT_ALLOWED_HOSTS", "baby.home")
    assert origin_allowed("http://baby.home:8000")


def test_websocket_from_another_site_is_closed_with_1008():
    with pytest.raises(WebSocketDisconnect) as err:
        with client.websocket_connect("/ws", headers={"origin": "https://evil.example"}):
            pass
    assert err.value.code == 1008


def test_websocket_from_the_page_itself_is_accepted():
    with client.websocket_connect("/ws", headers={"origin": "http://localhost:8000"}) as ws:
        ws.send_bytes(window())
        assert ws.receive_json()["frame"] == 1


def test_unknown_host_header_is_rejected():
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400


def test_token_rules(monkeypatch):
    monkeypatch.delenv("BT_TOKEN", raising=False)
    assert token_ok(None)
    monkeypatch.setenv("BT_TOKEN", "s3cret")
    assert not token_ok(None)
    assert not token_ok("wrong")
    assert token_ok("s3cret")
    assert subprotocol_token("bt, " + encode_token("s3cret")) == "s3cret"
    assert subprotocol_token("bt, bt-token.%%%") is None
    assert subprotocol_token("bt") is None


def test_websocket_needs_the_token_as_a_subprotocol_when_one_is_set(monkeypatch):
    monkeypatch.setenv("BT_TOKEN", "s3cret")
    with pytest.raises(WebSocketDisconnect) as err:
        with client.websocket_connect("/ws", subprotocols=["bt"]):
            pass
    assert err.value.code == 1008
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws?token=s3cret"):      # the query string is not accepted
            pass
    with client.websocket_connect("/ws", subprotocols=["bt", encode_token("s3cret")]) as ws:
        assert ws.accepted_subprotocol == "bt"
        ws.send_bytes(window())
        assert ws.receive_json()["frame"] == 1


def test_data_endpoints_need_a_bearer_token_when_one_is_set(monkeypatch):
    monkeypatch.setenv("BT_TOKEN", "s3cret")
    assert client.get("/api/access").status_code == 401
    assert client.get("/api/access", headers={"Authorization": "Bearer s3cret"}).json() == {"ok": True}
    assert client.get("/api/feedback").status_code == 401
    assert client.get("/api/feedback?token=s3cret").status_code == 401
    assert client.get("/api/feedback", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert client.get("/api/feedback", headers={"Authorization": "Bearer s3cret",
                                                "origin": "https://evil.example"}).status_code == 403


def test_bind_outside_loopback_needs_a_token():
    assert bind_allowed("127.0.0.1", None) is None
    assert bind_allowed("localhost", None) is None
    assert bind_allowed("0.0.0.0", None) is not None
    assert bind_allowed("192.168.1.5", None) is not None
    assert bind_allowed("0.0.0.0", "s3cret") is None


def test_run_check_prints_health(monkeypatch, capsys):
    import run
    monkeypatch.setattr(server, "DETECTOR", BrokenDetector())
    assert run.check() == 1
    out = capsys.readouterr().out
    assert '"ok": false' in out and "weights" in out
