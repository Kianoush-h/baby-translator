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

## Next

1. Fit the population head on the full baby-disjoint splits once the val and
   test embeddings are done, and keep it as the starting point.
2. Personal head: retrain per baby from confirmations in the feedback store,
   embeddings plus context; show "learning your baby, N confirmations" until
   it beats the starting point on held-out confirmations.
3. Check whether the iFLYTEK six-class set (awake, hug, diaper, hungry,
   sleepy, uncomfortable) behaves the same way.
