# Stress and mood

Stress is a 0 to 100 index over the last 30 seconds; mood is calm, fussy or
distressed. No open dataset has graded arousal labels at scale (CRIED and the
Fauchon pain set are small and request-only), so this is an index built from
acoustic facts about infant cries plus the detector's own judgement. It is
documented so the improvement round can calibrate it against real recordings.

## Ingredients

| Ingredient | Source | Scale |
| --- | --- | --- |
| Cry share | Fraction of the last 30 windows flagged as crying | 0 to 1 |
| Pitch height | Median fundamental of cry windows, 300 Hz to 700 Hz | 0 to 1 |
| Pitch spread | Interquartile range of the fundamental, up to 250 Hz | 0 to 1 |
| Loudness | Mean level of cry windows, -30 dBFS to -5 dBFS | 0 to 1 |
| Roughness | 1 minus the fraction of voiced frames in cry windows (scaled to 0.7) | 0 to 1 |
| Burst rate | Cry onsets in the last 30 s, up to 4 | 0 to 1 |
| Model arousal | CLAP mix of fussing (0.3), crying (0.65), screaming (1.0) prompts | 0 to 1 |

Acoustic arousal = 0.3 pitch + 0.15 spread + 0.2 loudness + 0.2 roughness + 0.15 burst.
With the CLAP detector active, arousal = half acoustic, half model.

Stress = 100 × (0.25 × cry share + 0.75 × arousal × min(1, 3 × cry share)).

Mood: calm when the cry share is under 0.1, fussy when the arousal is under
0.45, otherwise distressed. Duration raises the stress number; only arousal
makes the mood "distressed".

## Why these inputs

Higher and more unstable fundamental frequency, louder and rougher cries,
and short repeated bursts are the acoustic markers of infant distress in the
cry literature and in the EnesBabyCries1 feature set. The weights are a
starting point, not a measurement.

## Check against pain-rated cries

28 December 2026, Fauchon set: 20 babies, each recorded at a bath (no pain)
and a vaccination (pain), every cry resynthesised at 360 Hz and at 500 Hz, so
pitch height is controlled by design; 80 listeners rated each cry 1 to 3.
Each stimulus ran through the pipeline with the CLAP detector. AUC is pain vs
no pain; within-baby counts the 40 pain cries scoring above the same baby's
no-pain cry at the same pitch; rho is Spearman against the listeners' mean.

| Number | No pain | Pain | AUC | Within-baby | rho |
| --- | --- | --- | --- | --- | --- |
| Listeners' rating | 1.68 | 2.27 | 0.83 | | |
| Model arousal (CLAP fuss / cry / scream) | 0.67 | 0.70 | 0.70 | 31 / 40 | 0.41 |
| Pitch spread | 0.29 | 0.45 | 0.67 | 27 / 40 | 0.36 |
| Voiced share, as first shipped | 0.79 | 0.62 | 0.35 | 11 / 40 | -0.42 |
| Loudness | 0.14 | 0.09 | 0.32 | 10 / 40 | -0.26 |
| Burst rate | 0.13 | 0.13 | 0.50 | 13 / 40 | 0.08 |
| Cry share | 0.79 | 0.74 | 0.47 | 17 / 40 | -0.03 |
| Acoustic arousal, as first shipped | 0.36 | 0.35 | 0.50 | 19 / 40 | 0.15 |
| Acoustic arousal with roughness | 0.24 | 0.30 | 0.62 | 25 / 40 | 0.47 |
| Total arousal with roughness | 0.45 | 0.50 | 0.70 | 29 / 40 | 0.57 |
| Stress, as first shipped | 63 | 62 | 0.49 | 21 / 40 | 0.09 |
| Stress with roughness, 0.45 cry share + 0.55 arousal | 60 | 60 | 0.52 | 20 / 40 | 0.20 |
| Stress as now shipped, 0.25 cry share + 0.75 arousal | 53 | 55 | 0.61 | 23 / 40 | 0.43 |

What changed: the voiced share ran against pain (pain cries are rougher,
which is also the Fauchon paper's finding), so it now enters inverted as
roughness; same weight. The cry share, which carries no pain information
here, went from 0.45 to 0.25 of the stress and the mood now follows the
arousal: no-pain cries labelled "distressed" fell from 35 of 40 to 22 of 40,
pain cries from 36 to 30. What stays open: the model arousal sits near 0.67
for every real cry, so the total arousal of a no-pain cry (about 0.45) is at
the mood threshold, and the within-baby count (23 of 40) says the stress
number still barely ranks a baby's pain cry above its own no-pain cry.
Loudness cannot be judged here (the stimuli are level-normalised). The next
calibration needs recordings with a known timeline, not resynthesised clips.

```
python -X utf8 scripts/eval_stress.py --out data/eval/stress
```
