"""Phone delivery: installable app files, the service worker's scope, and the Int16 frame format."""

import json
import re

from fastapi.testclient import TestClient

from babytranslator.server import FRONTEND, app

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
