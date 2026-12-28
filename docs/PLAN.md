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
