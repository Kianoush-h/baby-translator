"""HTTPS for the phone: certificate issue and reuse, start URL, QR code, certificate download."""

import datetime as dt
import os
import stat

import pytest
from fastapi.testclient import TestClient

from babytranslator import tls
from babytranslator.server import app
import run

cryptography = pytest.importorskip("cryptography")
from cryptography import x509  # noqa: E402

client = TestClient(app)
NAMES = ["10.0.0.5", "mybox", "localhost", "127.0.0.1"]


def test_certificate_is_issued_for_every_name_and_reused(tmp_path):
    cert, key, new = tls.ensure_certificate(tmp_path, NAMES)
    assert new and cert.exists() and key.exists()
    parsed = x509.load_pem_x509_certificate(cert.read_bytes())
    san = parsed.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert {str(v) for v in san.get_values_for_type(x509.IPAddress)} == {"10.0.0.5", "127.0.0.1"}
    assert set(san.get_values_for_type(x509.DNSName)) == {"mybox", "localhost"}
    assert parsed.extensions.get_extension_for_class(x509.BasicConstraints).value.ca is True
    assert (parsed.not_valid_after_utc - parsed.not_valid_before_utc) <= dt.timedelta(days=825)   # iOS limit
    first = cert.read_bytes()
    assert tls.ensure_certificate(tmp_path, NAMES)[2] is False
    assert cert.read_bytes() == first


def test_ca_is_name_constrained_to_this_machine(tmp_path):
    cert, _, _ = tls.ensure_certificate(tmp_path, NAMES)
    parsed = x509.load_pem_x509_certificate(cert.read_bytes())
    ext = parsed.extensions.get_extension_for_class(x509.NameConstraints)
    assert ext.critical and ext.value.excluded_subtrees is None
    permitted = ext.value.permitted_subtrees
    assert {str(v.value) for v in permitted if isinstance(v, x509.IPAddress)} == {"10.0.0.5/32", "127.0.0.1/32"}
    assert {v.value for v in permitted if isinstance(v, x509.DNSName)} == {"mybox", "localhost"}


def test_private_key_is_owner_only_and_replaced_not_appended(tmp_path):
    cert, key, _ = tls.ensure_certificate(tmp_path, NAMES)
    first = key.read_bytes()
    assert first.startswith(b"-----BEGIN PRIVATE KEY-----") and first.count(b"BEGIN") == 1
    if os.name != "nt":                                     # Windows reports no POSIX modes
        assert stat.S_IMODE(key.stat().st_mode) == 0o600
        assert stat.S_IMODE(tmp_path.stat().st_mode) & 0o077 == 0
    tls.issue_certificate(tmp_path, NAMES)                  # a reissue replaces the old key file
    second = key.read_bytes()
    assert second != first and second.count(b"BEGIN") == 1


def test_certificate_is_reissued_when_the_address_changes(tmp_path):
    cert, _, _ = tls.ensure_certificate(tmp_path, NAMES)
    first = cert.read_bytes()
    cert, _, new = tls.ensure_certificate(tmp_path, NAMES + ["10.0.0.77"])
    assert new and cert.read_bytes() != first
    assert tls.certificate_covers(cert, ["10.0.0.77", "mybox"])
    assert not tls.certificate_covers(cert, ["192.168.1.1"])


def test_certificate_names_include_lan_loopback_and_bind_host():
    names = tls.certificate_names("10.9.9.9")
    assert "localhost" in names and "127.0.0.1" in names and "10.9.9.9" in names
    assert "0.0.0.0" not in tls.certificate_names("0.0.0.0")
    assert len(names) == len({n.lower() for n in names})


def test_start_url_puts_the_token_in_the_fragment_only():
    assert tls.start_url("https", "10.0.0.5", 8000, "abc") == "https://10.0.0.5:8000/#token=abc"
    assert tls.start_url("http", "127.0.0.1", 8000, None) == "http://127.0.0.1:8000/"
    assert tls.start_url("https", "10.0.0.5", 443, "t") == "https://10.0.0.5/#token=t"
    shown = tls.start_url("https", "0.0.0.0", 8000, None)
    assert shown.startswith("https://") and "0.0.0.0" not in shown


def test_qr_code_is_printed_and_the_host_defaults_follow_https(capsys):
    pytest.importorskip("qrcode")
    code = tls.qr_text("https://10.0.0.5:8000/#token=abc")
    rows = [r for r in code.split("\n") if r]
    assert len(rows) >= 12 and len(set(len(r) for r in rows)) == 1
    assert run.resolve_host(None, https=True) == "0.0.0.0"
    assert run.resolve_host(None, https=False) == "127.0.0.1"
    assert run.resolve_host("10.0.0.5", https=True) == "10.0.0.5"
    text = run.announce("https", "10.0.0.5", 8000, "abc", None, False)
    assert "https://10.0.0.5:8000/#token=abc" in text


def test_certificate_download_only_with_https(tmp_path, monkeypatch):
    monkeypatch.delenv("BT_TLS_CERT", raising=False)
    assert client.get("/baby-translator.crt").status_code == 404
    cert, _, _ = tls.ensure_certificate(tmp_path, NAMES)
    monkeypatch.setenv("BT_TLS_CERT", str(cert))
    res = client.get("/baby-translator.crt")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/x-x509-ca-cert")
    assert "attachment" not in res.headers.get("content-disposition", "")
    assert res.content.startswith(b"-----BEGIN CERTIFICATE-----")


def test_https_without_a_token_is_still_refused():
    from babytranslator.security import bind_allowed
    assert bind_allowed("0.0.0.0", None) is not None
    assert bind_allowed("0.0.0.0", "secret") is None
