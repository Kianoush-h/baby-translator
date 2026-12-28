"""Start the server: python run.py [--host 127.0.0.1] [--port 8000] [--https] [--check]

--check loads the app, prints /api/health as JSON and exits 0 when the server
is healthy (detector loadable, frontend present), 1 otherwise. A non-loopback
--host needs BT_TOKEN (see docs/PRIVACY.md).

--https serves TLS with a self-signed certificate for this machine's network
address (data/tls, issued on first use, reissued when the address changes) and
binds to 0.0.0.0 unless --host says otherwise, so a phone on the same Wi-Fi can
use the microphone. The start-up output shows the URL to open, with the token
in the fragment, and the same URL as a QR code.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from babytranslator.security import bind_allowed

MAX_WS_MESSAGE = 2 * 1024 * 1024   # transport cap; the app refuses frames over 10 s itself
ROOT = Path(__file__).resolve().parents[2]
TLS_DIR = ROOT / "data" / "tls"


def check() -> int:
    from babytranslator import server

    detector = server.DETECTOR
    if hasattr(detector, "load"):
        try:
            detector.load()
        except RuntimeError:
            pass
    body = server.health()
    body["frontend"] = (server.FRONTEND / "index.html").exists()
    body["ok"] = bool(body["ok"] and body["frontend"])
    print(json.dumps(body, indent=1))
    return 0 if body["ok"] else 1


def resolve_host(host: str | None, https: bool) -> str:
    """--host as given; otherwise loopback, or every interface when --https is for the phone."""
    if host:
        return host
    return "0.0.0.0" if https else "127.0.0.1"


def announce(scheme: str, host: str, port: int, token: str | None, cert_path: Path | None, reissued: bool) -> str:
    """What the terminal shows at start: the URL to open, the QR code, the certificate link."""
    from babytranslator.tls import qr_text, start_url

    url = start_url(scheme, host, port, token)
    lines = ["", f"Open on the phone:  {url}", ""]
    code = qr_text(url)
    if code:
        lines += code.rstrip("\n").split("\n") + [""]
    else:
        lines += ["(install the qrcode package to see this as a QR code)", ""]
    if cert_path is not None:
        bare = start_url(scheme, host, port, None)
        lines.append(f"Certificate to install on the phone once:  {bare}baby-translator.crt")
        lines.append(f"Certificate file: {cert_path}" + ("  (new: the phone must trust it again)" if reissued else ""))
        lines.append("Steps for iPhone and Android: README, 'Trusting the certificate'.")
    if token:
        lines.append("The token is only in the fragment of the URL above; the page keeps it in memory.")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Baby Translator server")
    parser.add_argument("--host", default=None, help="default 127.0.0.1, or 0.0.0.0 with --https")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--https", action="store_true", help="TLS with a self-signed certificate for this machine (data/tls)")
    parser.add_argument("--tls-dir", default=str(TLS_DIR), help="where the certificate and key live")
    parser.add_argument("--reload", action="store_true")
    parser.add_argument("--check", action="store_true", help="print the health report and exit")
    parser.add_argument("--access-log", action="store_true",
                        help="log every request (off by default: request lines carry query strings)")
    args = parser.parse_args()
    if args.check:
        sys.exit(check())
    host = resolve_host(args.host, args.https)
    token = os.environ.get("BT_TOKEN", "").strip() or None
    if (reason := bind_allowed(host, token)) is not None:
        sys.exit(reason)
    os.environ["BT_HOST"] = host
    ssl: dict = {}
    cert_path = None
    reissued = False
    if args.https:
        try:
            from babytranslator.tls import certificate_names, ensure_certificate
        except ImportError:
            sys.exit("--https needs the cryptography package: uv pip install --python <python> cryptography qrcode")
        try:
            cert_path, key_path, reissued = ensure_certificate(Path(args.tls_dir), certificate_names(host))
        except ImportError:
            sys.exit("--https needs the cryptography package: uv pip install --python <python> cryptography qrcode")
        os.environ["BT_TLS_CERT"] = str(cert_path)
        ssl = {"ssl_certfile": str(cert_path), "ssl_keyfile": str(key_path)}
    print(announce("https" if args.https else "http", host, args.port, token, cert_path, reissued), flush=True)
    import uvicorn

    uvicorn.run("babytranslator.server:app", host=host, port=args.port, reload=args.reload,
                ws_max_size=MAX_WS_MESSAGE, access_log=args.access_log, **ssl)


if __name__ == "__main__":
    main()
