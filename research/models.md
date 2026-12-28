# Pretrained models

Evaluated on 27 and 28 December 2026 on CPU. Full tables, thresholds and
caveats: [models-full.md](models-full.md). Harness kept outside the repository
so new models can be scored the same way later.

## Cry detection

Test set: 40 ESC-50 crying-baby clips against 200 hard negatives (laughing,
dogs, cats, sirens, sneezing); "all" adds the 457 donateacry cries.

| Model | AUC (ESC) | AUC (all) | Precision / recall at 0.5 | Time per 5 s clip |
| --- | --- | --- | --- | --- |
| CLAP zero-shot (laion/clap-htsat-unfused) | 1.000 | 0.991 | 0.98 / 1.00 | 0.29 s |
| AST AudioSet (MIT) | 1.000 | 0.994 | 1.00 / 0.72 | 2.1 s |
| Distilled AST (bookbot) | 0.986 | 0.971 | 1.00 / 0.62 | 1.2 s |
| Grimyow 4-class | 0.958 | 0.996 | 0.28 / 1.00 | 1.8 s |
| Kibalama 9-class | 0.732 | 0.978 | 0.34 / 0.42 | 0.7 s |
| manfye detector | 0.48 | 0.67 | | 0.02 s |

CLAP is both the most accurate and the fastest usable detector.

## Cry reason

Scored on donateacry. Every usable public model was trained on that same
corpus, so these are training-set numbers, not generalisation. Majority
baseline: balanced accuracy 0.20, macro-F1 0.18.

| Model | Balanced accuracy | Macro-F1 | Time | Note |
| --- | --- | --- | --- | --- |
| captaainal/baby-cry-ast | 0.85 | 0.91 | 2.4 s | Only fine-tune that works on standard input |
| AmeerHesham distilhubert | 0.21 | 0.20 | 0.6 s | Majority class; 0.93 only when fed the corpus's 8 kHz bug |
| Wiam v2, v3, v4, v7 and copies | 0.20 | 0.01 | | Constant predictors |
| Kibalama, manfye, foduucom, Nerdy37 | 0.20 to 0.45 | 0.16 to 0.24 | | At or near majority |

## Embedding baseline, no leakage

Five-fold cross-validation on donateacry with frozen embeddings and a balanced
logistic head.

| Embedding | Macro-F1 |
| --- | --- |
| AST pooled hidden states | 0.34 |
| HuBERT AudioSet | 0.31 |
| Six prosody features | 0.25 |
| MFCC statistics | 0.22 |

About 0.34 is the honest ceiling on this corpus; fine-tuning on it is not
worth doing.

## Chosen stack

| Stage | Choice | Why |
| --- | --- | --- |
| Cry detector | CLAP on a rolling window with a logistic head on [embedding, zero-shot cry mass] trained on hoyyu1, FSD50K animal and outdoor negatives and band-limited copies; threshold 0.57, silence gate; zero-shot prompts for cats, laughter and adult voices remain the fallback | Best AUC, 0.3 s on CPU; AUC 0.99 on hoyyu1 household negatives, 8 kHz phone recall 0.871 with 0.1 percent false alarms on ESC-50, see [detection-eval.md](detection-eval.md) |
| Cry reason | Our own head on frozen embeddings, trained on EnesBabyCries1 with context features | Public weights do not generalise; the big corpus is the only way to a real number |
| Stress and mood | Acoustic arousal index: pitch median and range, voiced share, loudness and its variability, burst rate; CLAP prompts for fussing, crying, screaming | No labelled arousal data at scale; prosody alone does not separate reasons |

Caveat kept in view: donateacry is 8 kHz, parent-labelled and 84 percent
hungry. The ESC-50-only AUC of 0.99 did not survive household negatives (0.95
on hoyyu1 with the first prompt set); [detection-eval.md](detection-eval.md)
has the measurement and the fix.
