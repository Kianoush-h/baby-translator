# Architecture

```
Browser (app/frontend)                      Server (app/backend)
┌───────────────────────────┐   1 s PCM    ┌──────────────────────────────┐
│ microphone → AudioWorklet │ ───────────▶ │ /ws  → Pipeline.analyse()    │
│ 16 kHz, mono, int16       │              │   features  (loudness, pitch)│
│ cards, chart, details     │ ◀─────────── │   detector  (crying?)        │
└───────────────────────────┘   JSON/s     │   reasons   (need)           │
                                           │   stress    (mood, 0..100)   │
                                           └──────────────────────────────┘
```

## Components

| Component | File | Role |
| --- | --- | --- |
| Audio capture | `app/frontend/worklet.js` | Collects one second of microphone audio at a time |
| Client | `app/frontend/app.js` | Resamples to 16 kHz, streams int16 frames to `/ws` (2 s frames when quiet or hidden), renders results; phone handling in docs/PHONE.md |
| Server | `app/backend/babytranslator/server.py` | FastAPI app, static files, WebSocket protocol |
| TLS | `app/backend/babytranslator/tls.py` | Self-signed certificate for the LAN address (`run.py --https`), start URL, terminal QR code |
| Features | `app/backend/babytranslator/features.py` | Loudness, pitch, periodicity, centroid, voiced ratio |
| Pipeline | `app/backend/babytranslator/pipeline.py` | Detector, reason classifier and stress estimator behind small interfaces |
| Episodes | `app/backend/babytranslator/episodes.py` | Assembles cry episodes from the per-second stream; per-process store, daily summary |
| Stats | `app/backend/babytranslator/stats.py` | Pure aggregates of the episode store and the confirmation records for `/api/today` and `/api/week`; hours from the local wall clock in each episode's stamp |
| Charts | `app/frontend/charts.js`, `charts.css`, `vendor/chart.umd.js` | The five Today charts (Chart.js, vendored): day strip, cries by hour, reasons donut, intensity line, week; `window.charts` |
| Features | `app/frontend/features.js` | Today list, context moments, alerts, export, episode-tied confirmations; listens to `bt:message` |
| Installable app | `app/frontend/manifest.webmanifest`, `sw.js`, `icons/` | Home-screen install; the worker caches the app shell only, network-first, never `/api`, `/ws` or audio. `scripts/make_icons.py` renders the icons from `favicon.svg` |

## Protocol

| Direction | Frame | Content |
| --- | --- | --- |
| client → server | binary | little-endian PCM, mono, 16 kHz, one second (two when the page is quiet or in the background), at most 10 s; float32 by default, int16 after `format int16` (what the browser client sends) |
| client → server | text `format int16` or `format float32` | sample format of the binary frames that follow; anything else is `bad_format` |
| client → server | text `reset` | clears the 30 s history for the connection |
| client → server | text `context <json>` | the parent's context (`context.py` fields, see docs/CONTEXT.md) |
| client → server | text `feedback <reason> [episode_id]` | what the baby wanted; with an episode id the record carries that cry's context, distribution and clip |
| server → client | JSON `feedback` | `saved`, `rejected` or `too_soon` (one confirmation per 5 s); when saved also `count`, `learning`, `episode_id`, `episodes`, `summary` |
| server → client | JSON | `t`, `crying`, `cry_prob`, `need`, `need_conf`, `need_dist`, `mood`, `stress`, `level_db`, `f0_hz`, `context_known`, `learning`, `frame`, `dropped`, `episode` (open cry: `id`, `seconds`, or null) |
| server → client | JSON `episodes` | Sent when a cry episode closes: `episodes` (today, newest first), `closed` (the episode), `summary` (`count`, `crying_minutes`, `avg_stress`) |
| server → client | JSON `{"error", "message"}` | a frame was refused or the detector is unavailable; the connection stays open |

## HTTP endpoints

| Method and path | Returns |
| --- | --- |
| `GET /api/health` | Version, sample rate, detector class and readiness, `detector_head` (its threshold, or null when zero-shot), learning status (`confirmations`, `needed`, `personal`, `population`, `method`, `expected` with `accuracy`, `low`, `high`, `chance`, `at`) |
| `GET /api/access` | 200 when the calling page may connect (same origin and, if set, the token); see docs/PRIVACY.md |
| `GET /baby-translator.crt` | The server's own TLS certificate when started with `--https` (public, inline, `application/x-x509-ca-cert`); 404 otherwise |
| `GET /api/episodes` | Today's cry episodes for this server process, newest first, with the daily summary |
| `GET /api/episodes.csv` | Download: today's episodes and confirmations as one CSV (`kind` column: `episode` or `confirmation`) |
| `GET /api/today` | The day for the charts (`stats.py`): `day`, `started` (process start), `now`, `summary` (`count`, `crying_minutes`, `avg_stress`), `hours` (24 of `hour`, `count`, `minutes`, `peak`, `mood`; a cry over two hours is split by seconds), `reasons` (`confirmed` and `guessed` counts per reason; an unanswered cry counts under its `need`, a null need nowhere), `episodes` (newest first, with `start_h` and `end_h` as decimal hours, a cry over midnight clipped to 24) |
| `GET /api/week` | `started` and seven `days` ending today: `day`, `weekday`, `count`, `minutes`, `avg_stress`, `before_start` (true for days before this process began; their zeros mean "not watched") |
| `GET /api/feedback` | Count and size of the stored confirmations |
| `DELETE /api/feedback` | Removes every confirmation record and clip |
| `DELETE /api/feedback/last` | Undoes the newest confirmation (record, clip, the episode's answer), refits the model; 404 when there is none |

The episode and feedback endpoints are guarded like the WebSocket: same
origin, and `Authorization: Bearer` when `BT_TOKEN` is set.

## Cry episodes

| Field | Meaning |
| --- | --- |
| `id` | `e1`, `e2`, … per server process |
| `start`, `end` | Local time, ISO 8601 |
| `duration_s` | Seconds from the first to the last crying window |
| `peak_stress`, `mean_stress` | Over the crying windows |
| `mood` | Mood at the most stressed moment |
| `need`, `need_conf`, `need_dist` | Mean reason distribution over the episode; `need` is null under 0.3 |
| `context`, `context_known` | What the parent had entered when the cry began |
| `confirmed` | The parent's answer for this episode, if given |

An episode opens on the first crying window and closes after 10 s without crying (`episodes.py`); cries shorter than 2 s are dropped. The end is the last window the detector called crying, so the closing gap is never part of the duration; the cry decision is averaged over the last 3 s of audio (seconds, not windows), which adds at most 2 s at the end with 1 s windows and nothing with longer frames. Audio skipped while the server was behind moves the clock and counts toward the gap but is never counted as crying. The CLAP detector gates on the current second's level as well as its 5 s window, so a cry does not read 5 s longer than it was. The store lives in memory for the current process.

## Keeping up

Each connection has a reader and one worker task. The reader only parses frames
and keeps the newest pending window; the worker analyses it in a thread
(`asyncio.to_thread`) so the event loop stays responsive. If windows arrive
faster than they are analysed, the stale ones are not scored: they are added to
the rolling audio history (so `t` and the 5 s CLAP window stay continuous) and
`dropped` in the answer counts them. At most 5 stale windows are kept. Skipped
windows do not reach the episode tracker; the next analysed window does.

The CLAP weights are loaded once at startup in a background thread and shared
by all connections; each connection has its own rolling buffer. Inference is
serialised behind a lock with `BT_THREADS` torch threads (default 2).
`/api/health` reports `detector_ready` and `detector_error`.

## Swapping models

`Pipeline` takes a `detector` and a `reasons` object. Each is a class with one
method, so a trained model is a new class in the same file or a sibling module;
the server and the client do not change.

## Privacy

Audio is processed window by window in memory and never written to disk. The
server keeps the per-connection 30 s feature history, the last 5 s of audio,
and the last 5 s of the most recent cry episode for up to 150 s so that a
confirmation given after the cry stores the cry and not the silence after it.
Only a confirmation writes audio, one clip per answer.
