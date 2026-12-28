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
| Voiced share | Fraction of voiced frames in cry windows, up to 0.7 | 0 to 1 |
| Burst rate | Cry onsets in the last 30 s, up to 4 | 0 to 1 |
| Model arousal | CLAP mix of fussing (0.3), crying (0.65), screaming (1.0) prompts | 0 to 1 |

Acoustic arousal = 0.3 pitch + 0.15 spread + 0.2 loudness + 0.2 voiced + 0.15 burst.
With the CLAP detector active, arousal = half acoustic, half model.

Stress = 100 × (0.45 × cry share + 0.55 × arousal × min(1, 3 × cry share)).

Mood: calm when the cry share is under 0.1, fussy when stress is under 45,
otherwise distressed.

## Why these inputs

Higher and more unstable fundamental frequency, louder and more voiced cries,
and short repeated bursts are the acoustic markers of infant distress in the
cry literature and in the EnesBabyCries1 feature set. The weights are a
starting point, not a measurement.
