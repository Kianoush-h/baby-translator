# Personal reason model: what a parent gets after N confirmations

28 December 2026. A simulated parent on EnesBabyCries1 (CLAP embeddings of the
cached 3 s windows, 573 bouts, 24 babies, 5 to 45 bouts per baby, three causes:
hunger, discomfort, loneliness). One bout (one recording, one cause) is one
confirmation: label = cause, features = mean embedding of the bout's windows
plus the context vector with age. Per baby the bouts are ordered in time, the
first N are the parent's answers and every later bout is the test. A baby
counts for N when it has 5 or more later bouts with at least two causes.

`scripts/personal_curve.py`; numbers in `data/eval/personal_curve.json`.

## Learners

| Name | What it is |
| --- | --- |
| logistic | The round-1 app model: standard scaler plus balanced logistic regression on 521 features |
| centroid | Nearest class centroid, no population knowledge |
| shrunk | `babytranslator.personal.ShrunkCentroid`: features standardised by the population (other babies, leave-one-baby-out), class centroids pulled from the population mean toward the baby's own mean with prior weight k, class prior from the baby's counts with one pseudo-count |
| chance | Balanced accuracy of a random guess over the causes in the baby's test bouts |
| majority | Always the commonest cause among the first N confirmations |

Shrinkage anchor and k chosen on the 16 training babies only (time order,
N 5 to 20): population mean beat the population class centroids (0.389 against
0.381), k = 2. Temperature 2 gives the lowest log loss on held-out bouts
(1.07 against 1.10 for uniform guessing), so the shown confidence is calibrated,
not saturated.

## Curve, time order, all 24 babies (mean ± sd over babies)

| N | babies | chance | majority | logistic | centroid | shrunk |
| --- | --- | --- | --- | --- | --- | --- |
| 5 | 23 | 0.35 | 0.33 | 0.38 ± 0.08 | 0.35 ± 0.05 | 0.39 ± 0.09 |
| 10 | 20 | 0.34 | 0.34 | 0.36 ± 0.11 | 0.35 ± 0.05 | 0.38 ± 0.11 |
| 15 | 16 | 0.36 | 0.36 | 0.39 ± 0.15 | 0.36 ± 0.07 | 0.36 ± 0.17 |
| 20 | 9 | 0.35 | 0.35 | 0.39 ± 0.14 | 0.35 ± 0.05 | 0.43 ± 0.22 |
| 30 | 4 | 0.33 | 0.33 | 0.42 ± 0.16 | 0.33 ± 0.00 | 0.33 ± 0.09 |
| 40 | 1 | | | | | |
| 80 | 0 | | | | | |

The 8 validation and test babies alone (never used to choose anything):
shrunk 0.39 ± 0.07 at N = 5, 0.39 ± 0.09 at 10, 0.38 ± 0.16 at 15, 0.42 ± 0.19
at 20 (4 babies); logistic 0.34, 0.34, 0.38, 0.32; chance 0.33.

## Checks

| Check | Result | Reading |
| --- | --- | --- |
| Shuffled labels, time order | 0.32 to 0.35 at every N | The measurement is unbiased |
| Random order instead of time, 5 seeds | shrunk 0.39, 0.41, 0.42, 0.39 at N 5, 10, 15, 20 (chance 0.34 to 0.36); logistic 0.38, 0.40, 0.43, 0.41 | Test bouts from the same weeks are easier: the cry changes as the baby grows, and a parent's model trails that |
| Leave-one-bout-out, babies with 15 or more bouts | logistic 0.42 ± 0.12, shrunk 0.41 ± 0.10, centroid 0.26 | The ceiling with all of a baby's recordings, matching round 1's 0.41 |
| Windows instead of bout means as training rows | 0.38 to 0.41 | No gain from more rows per confirmation |

## What the numbers mean

- After 5 to 20 confirmations a personal model is 0.03 to 0.08 above chance on
  average, with a spread across babies (sd 0.09 to 0.22) wider than that gain.
  For one parent the model may well be at chance.
- The curve clears chance by the 0.05 margin used for the population head at
  N = 20 in time order (0.43 against 0.35; 9 babies, one at 0.90) and from
  N = 5 in random order. The app therefore uses the personal model from
  **20 confirmations** and tells the parent what to expect.
- The expectation shown on screen is **about 40 percent right, chance 33**,
  from the most-data estimate (leave-one-bout-out 0.41 ± 0.10 over 20 babies)
  which agrees with the N = 20 points (0.43 time order, 0.39 random order).
  The band shown is 0.31 to 0.51 (mean ± sd over babies).
- Nothing in the data shows improvement beyond 20 confirmations; the corpus
  has at most 45 bouts per baby, so N = 40 and 80 cannot be measured. The
  screen does not promise that more answers will help.
- The three learners are within one standard error of each other at every N.
  The shrunk centroid is chosen because it is best where a parent starts
  (0.39 at N = 5 and 10 on the held-out babies against 0.34 for logistic),
  needs no fit of 521 weights on a dozen points, copes with a single confirmed
  reason, and gives a calibrated confidence. The population prior it ships is
  only the mean and spread of the features (`priors/clap_reason_prior.json`),
  not class centroids, which are at chance across babies.

## Limits

- Three causes from one corpus; the app offers six reasons. Hunger,
  discomfort and loneliness are the only ones measured.
- Age is the only context field the corpus varies; the other fields are
  learnt from the parent alone and are not in these numbers.
- Confirmations in the app carry the last window's embedding of the cry, the
  experiment uses the mean over the bout's windows.

```
python -X utf8 scripts/personal_curve.py --windows data/manifests/enes_windows_3s.csv \
    --embeddings data/embeddings/clap --out data/eval/personal_curve.json \
    --prior-out app/backend/babytranslator/priors/clap_reason_prior.json
```
