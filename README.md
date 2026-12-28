# Baby Translator

A web app that listens to a baby and tells the parent what is probably going on:
what the baby needs, the mood, and how stressed the cry sounds.

Author: Kianoush Haratiannejadi

## Status

Phase 1, research, with a first runnable skeleton of the app. Progress is tracked in the
[issues](../../issues) and summarised in [docs/PLAN.md](docs/PLAN.md).

## What it will do

| Output | Meaning | Source |
| --- | --- | --- |
| Crying? | Is a baby crying right now | Cry detector on 1 s audio windows |
| Need | Hungry, pain, tired, discomfort, burping | Cry reason classifier |
| Mood | Calm, fussy, distressed | Combination of detector and stress score |
| Stress | 0 to 100 | Pitch, loudness, cry burst rate over the last 30 s |

Everything runs on the parent's own device or a server they control. Audio is
analysed live and is not stored unless the parent chooses to save a clip.
What the parent can do on the screen is listed in [docs/FEATURES.md](docs/FEATURES.md).

## Repository layout

| Folder | Content |
| --- | --- |
| `docs/` | Plan, decisions, architecture |
| `research/` | Findings on open-source repos, datasets and pretrained models |
| `app/` | The web app (backend and browser client) |
| `scripts/` | Evaluation and data tools |
| `data/` | Local datasets, kept out of git |

## How to run

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). From a fresh clone:

```bash
cd app/backend
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -r requirements.lock -e .
.venv/Scripts/python.exe run.py --check   # prints the health report, exit 0 when fine
.venv/Scripts/python.exe run.py           # then open http://127.0.0.1:8000
```

On macOS or Linux the interpreter is `.venv/bin/python`. `requirements.lock`
pins every dependency including torch (CPU), transformers and scikit-learn;
`uv pip compile pyproject.toml --extra dev --extra models -o requirements.lock`
regenerates it.

Press "Start listening", allow the microphone, and the four cards update once a
second. The default detector is the cheap acoustic heuristic; for the real one
start with `BT_DETECTOR=clap`, which downloads the CLAP weights (about 600 MB)
to the Hugging Face cache on first use. `/api/health` and `run.py --check` say
whether the detector is ready and, if not, why.

To reach the server from a phone on the same network, set a token and bind to
the network: `BT_TOKEN=<long random string> .venv/Scripts/python.exe run.py --host 0.0.0.0`,
then open `http://<this machine>:8000/#token=<the string>` on the phone. Without
a token the server refuses to listen outside loopback. See
[docs/PRIVACY.md](docs/PRIVACY.md) for what is stored and how to delete it.

## Settings

Environment variables read by the server:

| Variable | Default | Meaning |
| --- | --- | --- |
| `BT_DETECTOR` | `heuristic` | `clap` for the CLAP zero-shot detector (needs the `models` extra and the cached weights) |
| `BT_DETECTOR_HEAD` | `models/detector/head.joblib` | The supervised detection head on top of CLAP; `off` keeps the zero-shot prompts only, a path points at another head |
| `BT_THREADS` | `2` | Torch CPU threads for inference; keep it at 2 on a shared machine |
| `HF_HOME` | Hugging Face default | Folder holding the cached `laion/clap-htsat-unfused` weights |
| `BT_TOKEN` | unset | Access token required on the WebSocket and the data endpoints; needed for a non-loopback `--host` |
| `BT_ALLOWED_HOSTS` | unset | Extra host names the server may be reached as (comma separated) |

The CLAP detector uses a small supervised head when `models/detector/head.joblib`
is present and its `metrics.json` says it passed the ship rule (donateacry recall
0.871 against 0.746 zero-shot, no new false alarms; [research/detection-eval.md](research/detection-eval.md)).
The head is not in git; a fresh clone runs zero-shot until it is rebuilt with the
commands at the end of the round-2 section of that file (`scripts/detector_round2.py`).

`scripts/ws_latency.py` streams real cry windows to a running server and prints
the end-to-end latency per window and how many windows were skipped;
`scripts/noise_bench.py` scores the detectors on speech, television and noise.
Results: [docs/ROBUSTNESS.md](docs/ROBUSTNESS.md).

## Tests

```bash
app/backend/.venv/Scripts/python.exe -m pytest tests -q
```

The CLAP tests run only when the weights are in the cache (`HF_HOME`).
