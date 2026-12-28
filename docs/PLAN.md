# Plan

## Goal

A browser app that hears a baby and reports need, mood and stress level in real
time, built on the best open-source work available and tested on a large
labeled dataset.

## Phases

### Phase 1. Research and selection

1. Survey the most-starred open-source baby-cry repositories, run them locally,
   keep the ones that work.
2. Find labeled infant-cry datasets, size them honestly, download the open ones.
3. Evaluate pretrained audio models for cry detection and cry reason
   classification on the same test data.
4. Write the findings into `research/` and pick the base stack.

### Phase 2. First working app

1. Browser microphone capture, 1 s windows, streamed to the backend.
2. Cry detector, then reason classifier, then stress score.
3. Live result screen for the parent.
4. Context inputs from the parent (age, last feed, last sleep, last diaper
   change) combined with the cry model as priors.

### Phase 3. Improvement round

Four independent reviewers each take one area (accuracy, features, usability,
robustness), propose and implement improvements, and all four must sign off on
the final result before it is called done.

## Working rules

- Every step is committed and pushed.
- Every piece of work has an issue; it is closed when solved.
- Documentation is short and organised: tables and lists, not walls of text.
- Datasets and model weights stay out of git.

## Decisions

| Date | Decision | Reason |
| --- | --- | --- |
| 2026-12-27 | Python 3.12 virtual environments through `uv` | Audio libraries do not yet support Python 3.14 |
| 2026-12-27 | CPU-only inference locally | The development laptop has a 2 GB GPU |
| 2026-12-28 | No population reason model is shown to the parent | Across babies the cause of a cry is at chance on EnesBabyCries1; a head is loaded only if it beats chance on unseen babies |
| 2026-12-28 | Reason is learnt per baby from confirmations plus the parent's context | The only signal that is above chance, recording-disjoint 0.41 |
| 2026-12-28 | Stress card is labelled Cry intensity | Pain versus no-pain AUC is 0.61 on pain-rated recordings; the index is honest as intensity, not as pain |
| 2026-12-28 | Zero-shot CLAP detector kept; supervised head not shipped | Head raised 8 kHz phone recall 0.72 to 0.83 but false alarms on farm animals rose to 4.2 percent |
| 2026-12-28 | Personal model is a shrunk centroid used from 20 confirmations, with the expected accuracy on screen | Learning curve on EnesBabyCries1 bouts in time order: 0.03 to 0.08 above chance at 5 to 20 confirmations, clears the 0.05 margin at 20; about 40 percent right against 33 (`research/personal-model.md`) |
| 2026-12-28 | Cry intensity is the equal-weight mean of six roughness and arousal components fixed before the pain evaluation; loudness, pitch height and burst rate leave the index | No open corpus has an arousal label (bouts do not escalate, parent pain labels are inaudible), so the index is literature-fixed and scaled on EnesBabyCries1; pain AUC 0.61 to 0.75 and within-baby 23 to 31 of 40 on the Fauchon cries, correlation with listeners 0.43 to 0.69 |
| 2026-12-28 | Round 2: supervised head shipped on top of CLAP, retrained with FSD50K animal and outdoor negatives and band-limited copies of everything | donateacry recall 0.871 (zero-shot 0.746), ESC-50 false alarms 0.10 percent over all 1,960 negatives, hoyyu1 worst source 2.2 percent; the head stays outside git behind a ships flag |

## Round 1 result

| Area | Verdict | Branches |
| --- | --- | --- |
| Accuracy | Approve | round1/accuracy, round1/accuracy-2 |
| Features | Approve | round1/features, round1/features-2 |
| Usability | Approve | round1/usability, round1/usability-2 |
| Robustness | Approve | round1/robustness, round1/robustness-2 |

Merged into master on 28 December 2026 with 92 tests passing.
