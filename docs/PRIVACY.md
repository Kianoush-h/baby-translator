# Privacy

The app listens to a baby in the parent's home. Everything runs on the parent's
own machine or one they control; nothing leaves it.

## What is kept

| Data | Kept? | Where | How long |
| --- | --- | --- | --- |
| Live microphone audio | No. Each 1 s window is analysed in memory and discarded; the server keeps at most the last 10 s per connection, in memory, for a possible confirmation | RAM only | Until the window leaves the rolling buffer or the connection closes |
| Analysis results (crying, need, mood, stress) | No. Sent to the browser, not stored | | |
| Parent context (age, last feed, sleep, diaper, teething) | Only inside a confirmation record | `data/feedback/*.jsonl` | Until deleted |
| Access token on the phone | Yes, when the page was opened with `#token=…` | The browser's localStorage for the server's address, nowhere on the server | Until "Forget the access token" or the site data is cleared |
| App shell on the phone (page, scripts, styles, icons) | Yes, by the service worker, so the installed app opens offline | The browser's cache storage | Until the site data is cleared; `/api`, `/ws` and audio are never cached |
| Confirmation ("the baby was hungry") | Yes, when the parent presses the button | `data/feedback/YYYYMMDD.jsonl`: answer, context, model scores, CLAP embedding | Until deleted |
| Audio clip with a confirmation | Yes, the last 10 s of the cry, float32 WAV | `data/feedback/YYYYMMDD-HHMMSS-<answer>.wav` | Until deleted |
| Personal reason model | Fitted in memory from the records above | RAM | Rebuilt from the records at start |
| Logs | Start-up and detector status only. No request lines (access log off), no audio, context or answers | console | |
| TLS certificate and private key (`run.py --https`) | Yes. The certificate is public and is served at `/baby-translator.crt` for the phone to install; the key is created owner-only (0600 in a 0700 folder) and never served. The certificate is a CA limited by a critical name constraint to this machine's own names and addresses, so the key could not sign a certificate for any other site | `data/tls/` | Until deleted; reissued when the address changes or 30 days before expiry (820-day validity) |

`data/` is excluded from git. The server never writes audio outside the
confirmation path; `tests/test_privacy.py` watches the data folder during a
session to prove it.

## Limits

| Rule | Value |
| --- | --- |
| Confirmation answers | one of `hungry`, `tired`, `discomfort`, `pain`, `burping`, `lonely`, `unknown`; anything else is rejected and the filename is built only from that word |
| Clip length | at most 10 s |
| Confirmations | at most one per 5 s per connection |
| Embedding stored | at most 2048 numbers |

## How to delete

- In the app's server: `curl -X DELETE http://127.0.0.1:8000/api/feedback`
  removes every record and clip and forgets the personal model. With a token:
  add `-H "Authorization: Bearer <token>"`.
- One wrong tap: `curl -X DELETE http://127.0.0.1:8000/api/feedback/last`
  (the "Undo last answer" button in the app) removes the newest record and its
  clip, clears that episode's answer and refits the personal model; 404 when
  there is nothing to undo.
- By hand: delete the folder `data/feedback/`. Nothing else holds the data.
- `GET /api/feedback` shows how many records exist and their size, never their
  content.
- `GET /api/access` answers 200 when the calling page may open the stream
  (same origin and, if set, the right token); the page asks it before
  connecting, because a WebSocket refused before the handshake looks like a
  plain network error in a browser.

## Who can connect

| Rule | Why |
| --- | --- |
| Host header must be loopback, the `--host` the server was started with, this machine's own names and addresses, or `BT_ALLOWED_HOSTS` | DNS rebinding |
| A browser `Origin` on the WebSocket and the data endpoints must be one of those hosts; otherwise the WebSocket is closed with 1008 and the request gets 403 | Cross-site WebSocket hijacking: another page in the parent's browser must not be able to stream the microphone or read the records |
| `run.py` refuses a non-loopback `--host` unless `BT_TOKEN` is set | Anyone on the network could otherwise connect |
| With `BT_TOKEN`, the WebSocket must offer the subprotocol `bt-token.<base64url(token)>` next to `bt`, and data requests must send `Authorization: Bearer <token>` | Keeps the token out of URLs, access logs and browser history |

To use a token: `BT_TOKEN=<long random string> python run.py --host 0.0.0.0`,
then open `http://<machine>:8000/#token=<the same string>` (with `--https`,
`https://…`). The page reads the fragment once, removes it from the address bar
and remembers the token in that browser's localStorage, so the app added to the
home screen, which starts without a fragment, can connect; "Forget the access
token" in the Phone section of the page clears it, and so does clearing the
site's data. The token is never put in a URL by the page, a cookie or a log. A
wrong or missing token closes the WebSocket with 1008 and the page says so
instead of retrying.
