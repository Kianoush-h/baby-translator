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

## Repository layout

| Folder | Content |
| --- | --- |
| `docs/` | Plan, decisions, architecture |
| `research/` | Findings on open-source repos, datasets and pretrained models |
| `app/` | The web app (backend and browser client) |
| `scripts/` | Evaluation and data tools |
| `data/` | Local datasets, kept out of git |

## How to run

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
cd app/backend
python -m venv .venv            # or: uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.venv/Scripts/python.exe run.py  # then open http://127.0.0.1:8000
```

Press "Start listening", allow the microphone, and the four cards update once a
second. The current build uses a simple acoustic detector and a placeholder
reason model; the trained models arrive with issues #5 to #7.

## Settings

Environment variables read by the server:

| Variable | Default | Meaning |
| --- | --- | --- |
| `BT_DETECTOR` | `heuristic` | `clap` for the CLAP zero-shot detector (needs the `models` extra and the cached weights) |
| `BT_THREADS` | `2` | Torch CPU threads for inference; keep it at 2 on a shared machine |
| `HF_HOME` | Hugging Face default | Folder holding the cached `laion/clap-htsat-unfused` weights |

`scripts/ws_latency.py` streams real cry windows to a running server and prints
the end-to-end latency per window and how many windows were skipped.

## Tests

```bash
app/backend/.venv/Scripts/python.exe -m pytest tests -q
```
