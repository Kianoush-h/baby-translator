"""Start the server: python run.py [--host 127.0.0.1] [--port 8000] [--check]

--check loads the app, prints /api/health as JSON and exits 0 when the server
is healthy (detector loadable, frontend present), 1 otherwise. A non-loopback
--host needs BT_TOKEN (see docs/PRIVACY.md).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from babytranslator.security import bind_allowed

MAX_WS_MESSAGE = 2 * 1024 * 1024   # transport cap; the app refuses frames over 10 s itself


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


def main() -> None:
    parser = argparse.ArgumentParser(description="Baby Translator server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    parser.add_argument("--check", action="store_true", help="print the health report and exit")
    parser.add_argument("--access-log", action="store_true",
                        help="log every request (off by default: request lines carry query strings)")
    args = parser.parse_args()
    if args.check:
        sys.exit(check())
    if (reason := bind_allowed(args.host, os.environ.get("BT_TOKEN", "").strip() or None)) is not None:
        sys.exit(reason)
    os.environ["BT_HOST"] = args.host
    import uvicorn

    uvicorn.run("babytranslator.server:app", host=args.host, port=args.port, reload=args.reload,
                ws_max_size=MAX_WS_MESSAGE, access_log=args.access_log)


if __name__ == "__main__":
    main()
