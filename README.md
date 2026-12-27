# Baby Translator

A web app that listens to a baby and tells the parent what is probably going on:
what the baby needs, the mood, and how stressed the cry sounds.

Author: Kianoush Haratiannejadi

## Status

Phase 1, research. Nothing is shippable yet. Progress is tracked in the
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

Not yet. The first runnable version is tracked in the web app issues.
