"""Sample sounds: listed with credits, served as wav, nothing outside the fixtures folder."""

from fastapi.testclient import TestClient

from babytranslator.server import app

client = TestClient(app)


def test_samples_are_listed_with_kind_and_credit():
    body = client.get("/api/samples").json()
    samples = body["samples"]
    assert len(samples) >= 8
    kinds = {s["kind"] for s in samples}
    assert kinds == {"cry", "not"}
    for s in samples:
        assert s["url"].startswith("/samples/") and s["url"].endswith(".wav")
        assert s["credit"] and s["label"] and 2.5 <= s["seconds"] <= 3.5


def test_sample_is_served_as_wav():
    first = client.get("/api/samples").json()["samples"][0]
    res = client.get(first["url"])
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("audio/wav")
    assert res.content[:4] == b"RIFF"


def test_unknown_or_unsafe_sample_names_are_refused():
    assert client.get("/samples/nothing_here.wav").status_code == 404
    assert client.get("/samples/..%2F..%2Fpyproject.toml").status_code in (404, 400)
    assert client.get("/samples/README.md").status_code == 404
