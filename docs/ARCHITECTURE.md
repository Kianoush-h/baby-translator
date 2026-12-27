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
| client → server | binary | little-endian float32 PCM, mono, 16 kHz, about one second |
| client → server | text `reset` | clears the 30 s history for the connection |
| server → client | JSON | `t`, `crying`, `cry_prob`, `need`, `need_conf`, `need_dist`, `mood`, `stress`, `level_db`, `f0_hz` |

## Swapping models

`Pipeline` takes a `detector` and a `reasons` object. Each is a class with one
method, so a trained model is a new class in the same file or a sibling module;
the server and the client do not change.

## Privacy

Audio is processed window by window in memory and never written to disk. The
server keeps only the per-connection 30 s feature history.
