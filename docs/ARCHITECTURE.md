# Architecture

```
Browser (app/frontend)                      Server (app/backend)
┌───────────────────────────┐   1 s PCM    ┌──────────────────────────────┐
│ microphone → AudioWorklet │ ───────────▶ │ /ws  → Pipeline.analyse()    │
│ 16 kHz, mono, float32     │              │   features  (loudness, pitch)│
│ cards, chart, details     │ ◀─────────── │   detector  (crying?)        │
└───────────────────────────┘   JSON/s     │   reasons   (need)           │
                                           │   stress    (mood, 0..100)   │
                                           └──────────────────────────────┘
```

## Components

| Component | File | Role |
| --- | --- | --- |
| Audio capture | `app/frontend/worklet.js` | Collects one second of microphone audio at a time |
| Client | `app/frontend/app.js` | Resamples to 16 kHz, streams to `/ws`, renders results |
| Server | `app/backend/babytranslator/server.py` | FastAPI app, static files, WebSocket protocol |
| Features | `app/backend/babytranslator/features.py` | Loudness, pitch, periodicity, centroid, voiced ratio |
| Pipeline | `app/backend/babytranslator/pipeline.py` | Detector, reason classifier and stress estimator behind small interfaces |

## Protocol

| Direction | Frame | Content |
| --- | --- | --- |
| client → server | binary | little-endian float32 PCM, mono, 16 kHz, about one second, at most 10 s |
| client → server | text `reset` | clears the 30 s history for the connection |
| client → server | text `context <json>` | parent context, see docs/CONTEXT.md |
| client → server | text `feedback <reason>` | what the baby wanted; stores a confirmation record |
| server → client | JSON | `t`, `crying`, `cry_prob`, `need`, `need_conf`, `need_dist`, `mood`, `stress`, `level_db`, `f0_hz`, `frame`, `dropped` |
| server → client | JSON `{"error", "message"}` | a frame was refused or the detector is unavailable; the connection stays open |

## Keeping up

Each connection has a reader and one worker task. The reader only parses frames
and keeps the newest pending window; the worker analyses it in a thread
(`asyncio.to_thread`) so the event loop stays responsive. If windows arrive
faster than they are analysed, the stale ones are not scored: they are added to
the rolling audio history (so `t` and the 5 s CLAP window stay continuous) and
`dropped` in the answer counts them. At most 5 stale windows are kept.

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
server keeps only the per-connection 30 s feature history.
