# Robustness

Findings of the robustness review (round 1). Measurements were taken on the
shared development laptop with other jobs running, so absolute times are
pessimistic; the comparisons were made back to back.

## Keeping up

`scripts/ws_latency.py`, CLAP detector, `BT_THREADS=2`, real ESC-50 cry
windows. Latency is answer received minus window sent.

| Load | Before | After |
| --- | --- | --- |
| First window after start | 19.6 s (weights loaded on the event loop) | loads in the background at start; `/api/health` shows `detector_ready` |
| One client, 1 s per window | 0.65 s mean, p95 0.83 s | 0.61 s mean, p95 0.73 s |
| One client, 0.4 s per window (slow CPU) | 3.6 s and climbing | 0.78 s steady, 11 of 40 windows skipped |
| Two clients, 1 s per window | 8.6 s and climbing | 1.6 s steady, 3 of 30 skipped each |

How: one worker task per connection analyses the newest pending window in a
thread and skips stale ones (they still feed the rolling history, so `t` and
the 5 s CLAP window stay continuous); the answer carries `frame` and
`dropped`. Weights are shared, rolling buffers are per connection.

## Failures

| Case | Behaviour | Test |
| --- | --- | --- |
| Model weights missing | `/api/health` `ok=false` with `detector_error`; WebSocket answers `{"error": "detector_unavailable"}` and stays open; `run.py --check` exits 1 | `test_failures.py` |
| Frame over 10 s of audio | `frame_too_long`, frame ignored | yes |
| Frame not a multiple of 4 bytes | `bad_frame` | yes |
| NaN or infinite samples | replaced with 0 or ±1, clipped | yes |
| `context` with bad JSON or a non-object | `bad_context` | yes |
| Unknown text frame | `unknown_frame` | yes |
| WebSocket from another site | closed with 1008 before accept | yes |
| Unknown Host header | 400 (TrustedHostMiddleware) | yes |
| `BT_TOKEN` set, no token | WebSocket 1008, data endpoints 401 | yes |
| Non-loopback `--host` without `BT_TOKEN` | `run.py` refuses to start | yes |
| Microphone refused or absent | status line explains, Start enabled again | manual |
| Server unreachable at start | "Cannot reach the analysis server. Retrying in N s" with backoff 1 to 30 s | manual |
| Connection drop, server restart | "Connection lost. Reconnecting in N s", reconnects by itself, context re-sent | manual |
| Server refuses the page (1008) | explained in the status line, no endless retry | manual |

Manual checks were done in a browser against a running server, killing and
restarting the server process between steps.
