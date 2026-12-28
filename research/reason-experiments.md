# Can the reason be heard? Experiments on EnesBabyCries1

28 December 2026. CLAP audio embeddings (512 values) plus the context vector
(age known, rest unknown) on 4,500 three-second cry windows, 1,500 per cause,
16 babies, from the training split of the baby-disjoint manifest. Balanced
logistic regression unless stated. Chance for three classes is 0.33.

| Setting | Balanced accuracy | Reading |
| --- | --- | --- |
| Across babies, 4 folds by baby | 0.35 | Chance. A model trained on other babies cannot tell this baby's hunger from loneliness |
| Across babies, per-baby centred embeddings | 0.34 | Removing identity does not expose a cause signal |
| Across babies, small neural head | 0.36 | Chance |
| Within babies, random folds | 0.54 | Inflated: windows from the same recording land in train and test |
| Within babies, recording-disjoint folds | 0.41 | Weak but real personal signal after learning that baby |
| Same babies pooled, recording-disjoint | 0.41 | Same conclusion |

Per baby (recording-disjoint): 0.24 to 0.63, median 0.44, better for babies
with 40 or more recordings.

## What this means for the app

- The corpus authors reached the same conclusion with trained listeners and
  their own models: the cause of a cry is not reliably audible across babies.
- A population reason model would be guessing. The app does not ship one as
  the answer.
- A personal model is worth having: after a parent confirms a few dozen cries,
  the sound carries some information about that baby's needs, and the
  context the parent enters (time since feed, sleep, diaper) adds the rest.
- The parts that work across babies, and that the app leads with: cry
  detection (AUC 0.99), stress and mood, the cry history, and the context.

## Population head on the full baby-disjoint splits

28 December 2026. Balanced logistic regression (C 0.5) on CLAP embeddings plus
context, 1,500 windows per cause from 16 training babies; val and test are 4
unseen babies each. Rows true, columns predicted: hunger, discomfort, loneliness.

| Split | Windows | Balanced accuracy | Macro-F1 | Confusion |
| --- | --- | --- | --- | --- |
| val | 4,211 | 0.363 | 0.356 | 472 352 387 / 538 380 582 / 486 347 667 |
| test | 4,500 | 0.295 | 0.290 | 607 535 358 / 678 382 440 / 765 398 337 |

Chance is 0.33. Played through the app's reason model on the test babies the
head would show a need for every cry window at a median confidence of 0.55 and
be right 29.5 percent of the time, so `reasons.py` now uses a population head
only when its stored held-out balanced accuracy beats chance by 0.05; this one
does not, and the screen stays at "learning your baby".

```
python -X utf8 scripts/train_reason.py fit --embeddings data/embeddings/clap --out models/reason --encoder laion/clap-htsat-unfused
```

## iFLYTEK six classes

28 December 2026. All 918 labelled training clips (134 to 160 per class),
CLAP embedding of the loudest 5 s of each, balanced logistic regression,
stratified 5-fold cross-validation. The set has no baby identity, so clips
from one session can sit on both sides of a fold; treat the numbers as an
upper bound.

| Setting | Balanced accuracy | Macro-F1 |
| --- | --- | --- |
| CLAP embedding, logistic | 0.374 | 0.372 |
| Same with shuffled labels | 0.143 | 0.142 |
| Chance | 0.167 | |

| Class | F1 | Most confused with |
| --- | --- | --- |
| uncomfortable | 0.48 | sleepy |
| sleepy | 0.40 | hungry, uncomfortable |
| hug | 0.40 | awake, hungry |
| awake | 0.35 | diaper, hug |
| diaper | 0.31 | hungry, awake |
| hungry | 0.30 | sleepy |

Something is audible here (twice chance) but no class reaches F1 0.5, and the
likely session leakage means the true across-baby number is lower. Same
conclusion as EnesBabyCries1: not good enough to show as an answer.

```
python -X utf8 scripts/eval_iflytek.py --per-class 200 --out data/eval/iflytek
```

## Next

1. Personal head: retrain per baby from confirmations in the feedback store,
   embeddings plus context; show "learning your baby, N confirmations" until
   it beats the starting point on held-out confirmations.
2. A population head is worth retrying only with a different signal, for
   example per-baby normalised embeddings plus the parent's context, once
   confirmations exist; the audio alone does not carry it across babies.
