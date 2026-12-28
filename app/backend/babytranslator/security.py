"""Who may talk to the server.

The app runs on the parent's own machine or on one they control, so the rules
are about keeping other web pages and other machines out:

- Host header: only loopback names, the host the server was bound to, this
  machine's own addresses and BT_ALLOWED_HOSTS (comma separated). This stops
  DNS rebinding (Starlette's TrustedHostMiddleware).
- Origin header on the WebSocket and the data endpoints: when a browser sends
  one, its host must be one of the allowed hosts. A page on another site cannot
  open the microphone stream or read the records (cross-site WebSocket
  hijacking). Clients that send no Origin (scripts) pass this check.
- BT_TOKEN: when set, every WebSocket must offer it as the subprotocol
  `bt-token.<base64url(token)>` next to `bt`, and every data request must send
  `Authorization: Bearer <token>`. The token never appears in a URL, so it
  stays out of access logs and browser history; the page receives it once as a
  fragment (`/#token=...`) and clears it. run.py refuses to bind to a
  non-loopback address without a token.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import os
import socket
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, WebSocket

SUBPROTOCOL = "bt"
TOKEN_PREFIX = "bt-token."

LOOPBACK = {"localhost", "127.0.0.1", "::1", "[::1]", "0.0.0.0", "::"}   # accepted Host names
LOOPBACK_BIND = {"localhost", "127.0.0.1", "::1"}                        # binds that need no token
POLICY_VIOLATION = 1008


def allowed_hosts() -> set[str]:
    hosts = set(LOOPBACK)
    bind = os.environ.get("BT_HOST", "").strip()
    if bind:
        hosts.add(bind)
    if bind in {"0.0.0.0", "::", ""} or os.environ.get("BT_ALLOW_OWN_ADDRESSES", "1") == "1":
        hosts |= own_addresses()
    hosts |= {h.strip() for h in os.environ.get("BT_ALLOWED_HOSTS", "").split(",") if h.strip()}
    return hosts


def own_addresses() -> set[str]:
    found: set[str] = set()
    try:
        name, aliases, addresses = socket.gethostbyname_ex(socket.gethostname())
        found = {name.lower(), *[a.lower() for a in aliases], *addresses}
    except OSError:
        pass
    try:
        from .tls import lan_address     # the address the phone types; not always in the host-name lookup
        if (lan := lan_address()) is not None:
            found.add(lan)
    except ImportError:
        pass
    return found


def host_of(value: str | None) -> str | None:
    """Hostname of a Host header or an Origin URL, without the port, lower case."""
    if not value:
        return None
    if "://" not in value:
        value = "//" + value
    try:
        host = urlsplit(value).hostname
    except ValueError:
        return None
    return host.lower() if host else None


def origin_allowed(origin: str | None) -> bool:
    if origin is None:
        return True
    if origin == "null":
        return False
    host = host_of(origin)
    return host is not None and host in {h.lower() for h in allowed_hosts()}


def token_required() -> str | None:
    token = os.environ.get("BT_TOKEN", "").strip()
    return token or None


def token_ok(given: str | None) -> bool:
    expected = token_required()
    if expected is None:
        return True
    return bool(given) and hmac.compare_digest(given.encode(), expected.encode())


def bearer_token(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip() or None
    return None


def offered_subprotocols(header: str | None) -> list[str]:
    return [p.strip() for p in (header or "").split(",") if p.strip()]


def subprotocol_token(header: str | None) -> str | None:
    """The token carried as the `bt-token.<base64url>` WebSocket subprotocol, if any."""
    for proto in offered_subprotocols(header):
        if proto.startswith(TOKEN_PREFIX):
            raw = proto[len(TOKEN_PREFIX):]
            try:
                return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode() or None
            except (binascii.Error, UnicodeDecodeError, ValueError):
                return None
    return None


def encode_token(token: str) -> str:
    """The subprotocol a client offers for a token (used by tests and scripts)."""
    return TOKEN_PREFIX + base64.urlsafe_b64encode(token.encode()).decode().rstrip("=")


async def websocket_allowed(ws: WebSocket) -> str | None:
    """None when the connection may be accepted, otherwise the reason."""
    if not origin_allowed(ws.headers.get("origin")):
        return "origin not allowed"
    header = ws.headers.get("sec-websocket-protocol")
    if not token_ok(subprotocol_token(header) or bearer_token(ws.headers.get("authorization"))):
        return "token required"
    return None


def accept_subprotocol(ws: WebSocket) -> str | None:
    """`bt` when the client offered it, so the browser's handshake succeeds."""
    return SUBPROTOCOL if SUBPROTOCOL in offered_subprotocols(ws.headers.get("sec-websocket-protocol")) else None


def guard_request(request: Request) -> None:
    """FastAPI dependency for the data endpoints: same origin and token."""
    if not origin_allowed(request.headers.get("origin")):
        raise HTTPException(403, "origin not allowed")
    if not token_ok(bearer_token(request.headers.get("authorization"))):
        raise HTTPException(401, "token required")


def bind_allowed(host: str, token: str | None) -> str | None:
    """None when run.py may bind to host, otherwise the reason it must not."""
    if host_of(host) in LOOPBACK_BIND or host in LOOPBACK_BIND:
        return None
    if token:
        return None
    return (f"Refusing to listen on {host} without BT_TOKEN. Anyone on the network could stream "
            "audio to this server or read the records. Set BT_TOKEN to a long random string and "
            "open the page as http(s)://<host>:<port>/#token=<the token>, or run on 127.0.0.1. "
            "For a phone: BT_TOKEN=<token> python run.py --https")
