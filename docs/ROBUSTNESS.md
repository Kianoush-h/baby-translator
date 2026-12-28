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

## Noise

`scripts/noise_bench.py`: 12 clips of 5 s per condition, fed as five 1 s
windows; a clip counts as crying when any of the last three windows is
flagged. Negatives: speech (hoyyu1 vox), television-like mixtures (speech plus
ESC-50 laughter and applause, band-limited), white and pink noise. Positives:
ESC-50 crying_baby, clean and mixed at 0 and -10 dB SNR. All clips at -20 dBFS
RMS unless stated.

| Condition | Error | Heuristic | CLAP |
| --- | --- | --- | --- |
| speech alone | false positives | 0 / 12 | 0 / 12 |
| television alone | false positives | 0 / 12 | 0 / 12 |
| white noise alone | false positives | 0 / 12 | 0 / 12 |
| pink noise alone | false positives | 0 / 12 | 0 / 12 |
| cry, clean | misses | 1 / 12 | 0 / 12 |
| cry + speech at 0 dB | misses | 9 / 12 | 0 / 12 |
| cry + television at 0 dB | misses | 11 / 12 | 2 / 12 |
| cry + white noise at 0 dB | misses | 12 / 12 | 0 / 12 |
| cry + pink noise at 0 dB | misses | 12 / 12 | 0 / 12 |
| cry + speech at -10 dB | misses | 12 / 12 | 3 / 12 |
| cry + television at -10 dB | misses | 12 / 12 | 7 / 12 |
| cry + white noise at -10 dB | misses | 12 / 12 | 4 / 12 |
| cry + pink noise at -10 dB | misses | 12 / 12 | 1 / 12 |

Level sweep, clean cries and negatives only (heuristic before and after the
loudness-gate change from -38 to -50 dBFS):

| Level | Heuristic misses, before | Heuristic misses, after | Heuristic false positives, after | CLAP misses | CLAP false positives |
| --- | --- | --- | --- | --- | --- |
| -10 dBFS (close) | 2 / 12 | 2 / 12 | 0 / 48 | | |
| -20 dBFS | 1 / 12 | 1 / 12 | 0 / 48 | 0 / 12 | 0 / 48 |
| -35 dBFS (across the room) | 9 / 12 | 3 / 12 | 0 / 48 | | |
| -45 dBFS (next room) | 12 / 12 | 6 / 12 | 1 / 48 (speech) | 0 / 12 | 0 / 48 |

CLAP at -45 dBFS under noise: misses rise to 2 to 4 of 12 at 0 dB and 3 to 10
of 12 at -10 dB (television worst), still with no false positive.

Fixed (cheap): the heuristic's loudness gate. Pitch range and harmonicity keep
speech, television and noise out, so loudness no longer has to.

Not fixed, reported: the heuristic cannot hear a cry under noise at 0 dB SNR;
its periodicity gate collapses. CLAP holds up to 0 dB and degrades at -10 dB,
worst under television (7 of 12 missed). Recommendation: make CLAP the default
detector whenever the weights are present; the heuristic is a fallback.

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

## Re-check on the merged app

`round1/merge` after the accuracy, features, usability and robustness
branches were combined (81 tests), CLAP detector, same laptop and method:

| Check | Result |
| --- | --- |
| One client, 1 s per window, 60 windows | 0.66 s mean, p95 0.94 s, nothing skipped |
| One client, 0.4 s per window, 40 windows | 1.1 s mean, bounded, 21 skipped |
| Two concurrent clients, one cry one near-silence, 12 windows each | cry client flagged from window 4 on (cry_prob 0.81 to 0.87), quiet client 0.0 throughout, frames 1 to 12 on both, nothing skipped: buffers are per connection |
| `/api/episodes`, `/api/episodes.csv`, `/api/feedback`, `/api/access` | 200 same origin, 403 from another origin; 400 on an unknown Host |
| Failure and privacy suites with `BT_DETECTOR=clap` | 23 passed |
| `detectors.py` after the accuracy merge | shared `ClapWeights` with the lock, `fresh()` per connection, load error kept for `/api/health`; `embed`, `score`, `text_embeddings` layered on top |

Added `test_two_connections_hear_only_their_own_audio` so the per-connection
state is guarded by a test, not only by this measurement.
