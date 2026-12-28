# Cry intensity and mood

Cry intensity is a 0 to 100 index over the last 30 seconds; mood is calm,
fussy or distressed. It is shown as intensity, not as pain: no open corpus has
an arousal or pain label at scale, so the index is fixed from the pain-cry
literature, scaled on EnesBabyCries1 and checked once against the Fauchon
pain-rated cries. Round 2 (28 December 2026, #29) replaced the round 1 index.

## Ingredients

| Component | Source | Scale to 0..1 |
| --- | --- | --- |
| Pitch spread | Interquartile range of the fundamental over the cry windows | up to 250 Hz |
| Voiced roughness | 1 minus the voiced share of the cry windows | 0.7 voiced = 0 |
| Spectral entropy | Median normalised entropy of 50 ms frames (`roughness.measure`) | Enes 10th to 90th percentile, 0.41 to 0.64 |
| AM roughness | Share of envelope modulation power in 30 to 150 Hz (`roughness.am_roughness`) | Enes percentiles, 0.026 to 0.149 |
| Rough prompt pair | CLAP: "a harsh, hoarse, rough baby cry" against "a clear, smooth, melodic baby cry" | Enes percentiles, 0.108 to 0.653 |
| Distress prompt pair | CLAP: "a baby crying in extreme distress" against "a baby crying calmly" | Enes percentiles, 0.371 to 0.883 |

Arousal = mean of the components available (all six with the CLAP detector,
the first four with the heuristic one), each over the cry windows of the last
30 s. Intensity = 100 × (0.25 × cry share + 0.75 × arousal × min(1, 3 × cry
share)). Mood: calm when the cry share is under 0.1, fussy when the arousal is
under 0.5 (a cry at the Enes median on every component), otherwise distressed.
Pitch height, loudness and burst rate are still computed and reported by the
evaluation but are no longer in the index: loudness depends on the distance
to the microphone, and neither carried pain information (table below).

The components were fixed, with their scaling, before the Fauchon run; the
combination is all of them at equal weight. Fauchon was never used to pick
or weight a component.

## What the open corpora cannot supervise (#40)

| Weak label tried on EnesBabyCries1 | Result |
| --- | --- |
| Position in the bout (fussing escalates to crying) | No descriptor moves with time in the bout: mean within-bout rho between -0.09 and 0.05, under 0.13 standard deviations from the first to the last fifth of a bout (455 bouts). Parents started recording when the baby was already crying |
| Parents' "pain" label (1,141 segments, 7 babies) | Every descriptor at AUC 0.4 to 0.6 for pain against the other causes, pooled and within baby. The label is a guess about the cause, not a pain event |

A learnt arousal head has nothing to learn from on open data; the index is
fixed from the literature instead. `scripts/enes_escalation.py`,
`scripts/enes_pain_labels.py`.

## Check against pain-rated cries

Fauchon set: 20 babies, each recorded at a bath (no pain) and a vaccination
(pain), every cry resynthesised at 360 Hz and at 500 Hz, so pitch height is
controlled by design; 80 listeners rated each cry 1 to 3; the stimuli are
level-normalised, so loudness cannot be judged. AUC is pain vs no pain with a
95 percent interval from a bootstrap over babies; within-baby counts the pain
cries scoring above the same baby's no-pain cry at the same pitch; rho is
Spearman against the listeners' mean rating. With 40 pairs the interval of any
AUC is about 0.25 wide, so differences under 0.05 are not readable.

Shipped pipeline (`scripts/eval_stress.py`, CLAP detector, 1 s windows, 80 stimuli):

| Number | No pain | Pain | AUC | 95 percent | Within-baby | rho |
| --- | --- | --- | --- | --- | --- | --- |
| Listeners' rating | 1.68 | 2.27 | 0.83 | 0.72 to 0.94 | 35 / 40 | 1 |
| Study's own roughness index PC1 | | | 0.82 | 0.73 to 0.92 | 38 / 40 | 0.62 |
| Study's own F0 coefficient of variation | | | 0.75 | 0.61 to 0.88 | 28 / 40 | 0.40 |
| Round 1 intensity (0.25 cry share + 0.75 arousal) | 53 | 55 | 0.61 | | 23 / 40 | 0.43 |
| Round 1 arousal (half CLAP ladder, half acoustic) | 0.45 | 0.50 | 0.70 | | 29 / 40 | 0.57 |
| Round 2 arousal, six components | 0.38 | 0.55 | 0.75 | 0.60 to 0.88 | 31 / 40 | 0.69 |
| Round 2 intensity (0.25 cry share + 0.75 arousal) | 48 | 59 | 0.70 | 0.53 to 0.85 | 29 / 40 | 0.61 |

Components, over the 77 stimuli the detector flagged as crying (the other
three score 0 above):

| Component | No pain | Pain | AUC | 95 percent | Within-baby | rho |
| --- | --- | --- | --- | --- | --- | --- |
| Rough prompt pair | 0.52 | 0.77 | 0.78 | 0.68 to 0.89 | 30 / 38 | 0.67 |
| Distress prompt pair | 0.65 | 0.82 | 0.74 | 0.62 to 0.86 | 28 / 38 | 0.58 |
| Pitch spread | 0.29 | 0.47 | 0.70 | 0.54 to 0.84 | 26 / 38 | 0.37 |
| AM roughness | 0.11 | 0.36 | 0.69 | 0.53 to 0.82 | 23 / 38 | 0.61 |
| Spectral entropy | 0.61 | 0.73 | 0.65 | 0.51 to 0.79 | 24 / 38 | 0.47 |
| Voiced roughness | 0.19 | 0.35 | 0.65 | 0.49 to 0.81 | 24 / 38 | 0.45 |
| CLAP fuss / cry / scream ladder (round 1, not in the index) | 0.68 | 0.74 | 0.73 | 0.57 to 0.87 | 30 / 38 | 0.43 |
| Pitch height (out) | 0.37 | 0.44 | 0.55 | 0.42 to 0.67 | 20 / 38 | 0.30 |
| Loudness (out) | 0.15 | 0.10 | 0.31 | 0.15 to 0.49 | 9 / 38 | -0.26 |
| Burst rate (out) | 0.14 | 0.14 | 0.51 | 0.34 to 0.68 | 12 / 38 | 0.08 |
| Cry share (duration part of the intensity) | 0.79 | 0.74 | 0.47 | 0.29 to 0.65 | 17 / 40 | -0.03 |

Mood on these clips: no-pain cries called distressed 6 of 40 (round 1: 22 of
40), pain cries 23 of 40 (round 1: 30 of 40).

## Candidate study (`scripts/arousal_candidates.py`)

One CLAP embedding per whole stimulus, measures over the whole clip; the
scaling comes from 426 three-second windows of the 24 Enes babies. Every row
was defined before it was scored.

| Candidate | AUC | 95 percent | Within-baby | rho |
| --- | --- | --- | --- | --- |
| A, six components at equal weight (shipped) | 0.77 | 0.63 to 0.89 | 30 / 40 | 0.75 |
| B, the two prompt pairs | 0.71 | 0.57 to 0.82 | 29 / 40 | 0.60 |
| C, the four acoustic components | 0.71 | 0.57 to 0.86 | 29 / 40 | 0.62 |
| D, prompt pairs, entropy, AM roughness | 0.74 | 0.59 to 0.86 | 29 / 40 | 0.74 |
| E, round 1 arousal (ladder and acoustic, without loudness and bursts) | 0.71 | 0.57 to 0.84 | 33 / 40 | 0.60 |
| F, E plus the four new components | 0.74 | 0.61 to 0.86 | 29 / 40 | 0.75 |
| A on the even-numbered babies / on the odd | 0.71 / 0.81 | | 14 / 20, 16 / 20 | 0.68 / 0.78 |
| Leave-one-baby-out logistic head on the CLAP embedding, fit on Fauchon (ceiling, never shipped) | 0.76 | 0.67 to 0.85 | 37 / 40 | 0.60 |
| Harmonics-to-noise ratio, inverted | 0.57 | 0.43 to 0.71 | 24 / 40 | 0.25 |
| Spectral flatness | 0.62 | 0.48 to 0.76 | 28 / 40 | 0.42 |
| Jitter | 0.33 | 0.19 to 0.46 | 12 / 40 | -0.06 |
| Shimmer | 0.47 | 0.33 to 0.63 | 22 / 40 | -0.28 |

Jitter runs against pain on these stimuli, which are pitch-resynthesised, and
HNR and shimmer do not separate, so they are measured but not in the index.
On the Enes sample the two prompt pairs agree with each other (rho 0.87) and
only loosely with the acoustic measures (0.26 to 0.31), which is why the
combination beats either family alone.

## Reading

- The target of #28 (AUC 0.75, within-baby 30 of 40) is met within rounding
  by the arousal (0.748, 31 of 40) and not by the intensity number shown,
  which carries the cry share (0.70, 29 of 40). The interval is wide: the odd
  babies give 0.81, the even ones 0.71.
- A head fit on Fauchon itself with pain labels reaches 0.76, so the fixed
  index sits at the ceiling of what the CLAP embedding carries on this set.
  Going further needs pain-labelled recordings, which open data does not have.
- The study's own roughness index reaches 0.82 and listeners 0.83; the
  acoustic measures here (entropy, AM roughness, voicing) reach 0.65 to 0.69
  one at a time. Better roughness measures (subharmonics, chaos detection)
  are the open lead.
- The card stays "Cry intensity" with the hint that it is not a pain
  measure: an index at 0.75 against pain still puts a quarter of the pain
  cries below a no-pain cry of the same baby.

```
python -X utf8 scripts/eval_stress.py --out data/eval/stress
python -X utf8 scripts/arousal_candidates.py --out data/eval/arousal
```
