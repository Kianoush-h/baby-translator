"""Phone delivery: installable app files, the service worker's scope, and the Int16 frame format."""

import json
import re

import numpy as np
from fastapi.testclient import TestClient

from babytranslator.server import FRONTEND, SAMPLE_RATE, app
from test_pipeline import cry_like, silence

client = TestClient(app)


def test_manifest_is_served_with_its_type_and_names_existing_icons():
    res = client.get("/manifest.webmanifest")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/manifest+json")
    manifest = json.loads(res.text)
    assert manifest["display"] == "standalone" and manifest["start_url"] == "./"
    purposes = set()
    for icon in manifest["icons"]:
        assert (FRONTEND / icon["src"]).is_file(), icon["src"]
        assert client.get("/" + icon["src"]).headers["content-type"] == "image/png"
        purposes.add(icon["purpose"])
    assert {"any", "maskable"} <= purposes
    assert {i["sizes"] for i in manifest["icons"]} >= {"192x192", "512x512"}


def test_page_declares_manifest_theme_colours_and_ios_tags():
    html = client.get("/").text
    assert 'rel="manifest" href="manifest.webmanifest"' in html
    assert 'media="(prefers-color-scheme: light)"' in html and 'media="(prefers-color-scheme: dark)"' in html
    assert 'name="apple-mobile-web-app-capable" content="yes"' in html
    assert 'rel="apple-touch-icon" href="icons/apple-touch-icon.png"' in html
    assert client.get("/icons/apple-touch-icon.png").status_code == 200
    assert "viewport-fit=cover" in html


def test_service_worker_is_served_as_script_and_never_caches_api_ws_or_certificate():
    res = client.get("/sw.js")
    assert res.status_code == 200
    assert "javascript" in res.headers["content-type"]
    never = re.search(r"const NEVER = \[(.*?)\]", res.text).group(1)
    assert '"/api/"' in never and '"/ws"' in never and '"/baby-translator.crt"' in never
    shell = re.search(r"const SHELL = \[(.*?)\];", res.text, re.S).group(1)
    for name in re.findall(r'"([^"]+)"', shell):
        assert (FRONTEND / ("index.html" if name == "./" else name)).is_file(), name
    assert "audio" not in shell


def test_icons_are_png_of_the_declared_size():
    import struct
    for name, size in [("icon-192.png", 192), ("icon-512.png", 512), ("icon-maskable-512.png", 512), ("apple-touch-icon.png", 180)]:
        data = client.get(f"/icons/{name}").content
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == (size, size)


def as_int16(audio: np.ndarray) -> bytes:
    return np.clip(np.round(audio * 32767), -32768, 32767).astype("<i2").tobytes()


def test_int16_frames_give_the_same_analysis_as_float32():
    windows = [cry_like(f0=f) for f in (420.0, 450.0, 480.0, 440.0)]
    floats, ints = [], []
    with client.websocket_connect("/ws") as ws:
        for w in windows:                                   # one at a time: a queued window would be skipped
            ws.send_bytes(w.astype("<f4").tobytes())
            floats.append(ws.receive_json())
    with client.websocket_connect("/ws") as ws:
        ws.send_text("format int16")
        for w in windows:
            ws.send_bytes(as_int16(w))
            ints.append(ws.receive_json())
    for a, b in zip(floats, ints):
        assert a["crying"] == b["crying"] and a["t"] == b["t"]
        assert abs(a["cry_prob"] - b["cry_prob"]) < 0.02
        assert abs(a["level_db"] - b["level_db"]) < 0.1
        assert abs(a["stress"] - b["stress"]) <= 1


def test_int16_frame_rules_odd_bytes_length_cap_and_switching_back():
    with client.websocket_connect("/ws") as ws:
        ws.send_text("format int16")
        ws.send_bytes(as_int16(cry_like())[:-1])
        assert ws.receive_json()["error"] == "bad_frame"
        ws.send_bytes(b"\0" * (10 * SAMPLE_RATE * 2 + 2))
        assert ws.receive_json()["error"] == "frame_too_long"
        ws.send_bytes(as_int16(cry_like(2.0)))                     # a 2 s frame, as the phone sends when quiet
        assert ws.receive_json()["t"] == 2.0
        ws.send_text("format float32")
        ws.send_bytes(silence().astype("<f4").tobytes())
        assert ws.receive_json()["t"] == 3.0
        ws.send_text("format mp3")
        assert ws.receive_json()["error"] == "bad_format"


def test_two_second_frames_count_as_two_seconds_of_history():
    with client.websocket_connect("/ws") as ws:
        ws.send_text("format int16")
        ws.send_bytes(as_int16(np.concatenate([silence(), silence()])))
        first = ws.receive_json()
        ws.send_bytes(as_int16(cry_like()))
        second = ws.receive_json()
    assert first["t"] == 2.0 and second["t"] == 3.0
