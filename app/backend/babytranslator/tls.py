"""HTTPS for the home network (run.py --https).

Phone browsers give a page the microphone only on a secure origin, so a phone
on the same Wi-Fi needs TLS. The server issues itself a certificate for this
machine's addresses and keeps it under data/tls; the parent installs it on the
phone once (README, "Trusting the certificate"). The certificate is reissued
when the LAN address changes or it is about to expire.

The certificate is a self-signed CA (basicConstraints CA:TRUE) so that iOS and
Android accept it in their certificate trust settings, with subjectAltName for
every address the phone might use, serverAuth as the extended key usage, an
ECDSA P-384 key signed with SHA-384, and a validity under 825 days, which is
what iOS requires of TLS server certificates. A critical NameConstraints
extension limits the CA to those same names, so even a leaked key could not
sign a certificate for another site. The private key is created owner-only
(0600 in a 0700 folder) and never leaves the server machine.
"""

from __future__ import annotations

import datetime as dt
import io
import ipaddress
import os
import socket
import sys
from pathlib import Path

CERT_NAME = "baby-translator.crt"
KEY_NAME = "baby-translator.key"
VALID_DAYS = 820                  # iOS refuses TLS server certificates valid for more than 825 days
RENEW_WITHIN_DAYS = 30


def lan_address() -> str | None:
    """The address other devices on the local network reach this machine at."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))      # no packet is sent; the OS picks the outbound interface
            address = s.getsockname()[0]
    except OSError:
        return None
    return None if address.startswith("127.") else address


def certificate_names(bind_host: str) -> list[str]:
    """Every host name and address the phone may type: LAN address, host name, loopback, the bind host."""
    names: list[str] = []
    for name in (lan_address(), socket.gethostname(), "localhost", "127.0.0.1",
                 bind_host if bind_host not in {"0.0.0.0", "::", ""} else None):
        if name and name.lower() not in [n.lower() for n in names]:
            names.append(name)
    return names


def _is_ip(name: str) -> bool:
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False


def certificate_covers(cert_path: Path, names: list[str]) -> bool:
    """True when the certificate on disk names every address and is not about to expire."""
    from cryptography import x509

    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    except (OSError, ValueError):
        return False
    expires = cert.not_valid_after_utc if hasattr(cert, "not_valid_after_utc") else cert.not_valid_after.replace(tzinfo=dt.timezone.utc)
    if expires - dt.datetime.now(dt.timezone.utc) < dt.timedelta(days=RENEW_WITHIN_DAYS):
        return False
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return False
    have = {str(v).lower() for v in san.get_values_for_type(x509.IPAddress)}
    have |= {v.lower() for v in san.get_values_for_type(x509.DNSName)}
    return all(n.lower() in have for n in names)


def issue_certificate(folder: Path, names: list[str]) -> tuple[Path, Path]:
    """Write a fresh self-signed CA certificate and key for `names` into `folder`."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    key = ec.generate_private_key(ec.SECP384R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Baby Translator (home server)"),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Baby Translator")])
    now = dt.datetime.now(dt.timezone.utc)
    san = [x509.IPAddress(ipaddress.ip_address(n)) if _is_ip(n) else x509.DNSName(n) for n in names]
    permitted = [x509.IPAddress(ipaddress.ip_network(n)) if _is_ip(n) else x509.DNSName(n) for n in names]
    cert = (x509.CertificateBuilder()
            .subject_name(subject).issuer_name(subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=VALID_DAYS))
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=False, key_cert_sign=True,
                                         content_commitment=False, data_encipherment=False, key_agreement=False,
                                         crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.NameConstraints(permitted_subtrees=permitted, excluded_subtrees=None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA384()))
    cert_path, key_path = folder / CERT_NAME, folder / KEY_NAME
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    _write_private(key_path, pem)
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path


def _write_private(path: Path, data: bytes) -> None:
    """Create `path` owner-only from the first byte: any old file is removed, O_EXCL refuses a race."""
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def ensure_certificate(folder: Path, names: list[str]) -> tuple[Path, Path, bool]:
    """(certificate, key, reissued): reuses the pair on disk while it covers `names`."""
    cert_path, key_path = folder / CERT_NAME, folder / KEY_NAME
    if cert_path.exists() and key_path.exists() and certificate_covers(cert_path, names):
        return cert_path, key_path, False
    cert_path, key_path = issue_certificate(folder, names)
    return cert_path, key_path, True


def start_url(scheme: str, host: str, port: int, token: str | None) -> str:
    """The address the phone opens; the token travels in the fragment, never in a query string."""
    shown = host
    if host in {"0.0.0.0", "::", ""}:
        shown = lan_address() or "127.0.0.1"
    if ":" in shown and not shown.startswith("["):
        shown = f"[{shown}]"
    default = {"http": 80, "https": 443}[scheme]
    url = f"{scheme}://{shown}" + ("" if port == default else f":{port}") + "/"
    if token:
        url += "#token=" + token
    return url


def qr_text(text: str) -> str:
    """The QR code of `text` as terminal lines (half-block characters; '#' when the terminal cannot show them)."""
    try:
        import qrcode
    except ImportError:
        return ""
    qr = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_L)
    qr.add_data(text)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    encoding = (getattr(sys.stdout, "encoding", None) or "ascii").lower()
    blocks = encoding.startswith("utf")
    out = io.StringIO()
    if blocks:
        # Two module rows per text line: ▀ top only, ▄ bottom only, █ both, space neither. Dark modules
        # are printed as spaces so the code reads correctly on a dark terminal background.
        for y in range(0, len(matrix), 2):
            top = matrix[y]
            bottom = matrix[y + 1] if y + 1 < len(matrix) else [False] * len(top)
            out.write("".join(" " if t and b else "▄" if t else "▀" if b else "█" for t, b in zip(top, bottom)) + "\n")
    else:
        for row in matrix:
            out.write("".join("  " if cell else "##" for cell in row) + "\n")
    return out.getvalue()
