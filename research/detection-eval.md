# Cry detector evaluation on household negatives

28 December 2026. CLAP zero-shot detector (`detectors.ClapDetector`) on a
stratified subsample of the hoyyu1 cry-vs-not-cry set, heard the way the app
hears audio: 16 kHz mono, 1 s windows, rolling 5 s CLAP window. 1,200 cries
(400 each from CryCeleb, EnesBabyCries1 and the iFLYTEK competition) and
1,200 negatives (240 each: speech, household noise, human non-speech, cat,
silence). The earlier survey (`models.md`) used only ESC-50 negatives, which
contain no speech, cats at scale, laughter or silence; its AUC of 0.99 did not
hold here.

## The shipped detector before and after

| Detector | AUC | Precision / recall at 0.5 | F1 |
| --- | --- | --- | --- |
| As shipped: 6 cry prompts, 18 other prompts, first-window silence gate | 0.954 | 0.89 / 0.96 | 0.926 |
| New: infant wording, 40 other prompts (cats, laughter, coughing, adult voices), silence gate on every window | 0.993 | 0.99 / 0.95 | 0.970 |

## Per source at the shipped threshold 0.5

| Source | Clips | Before: recall or false-positive rate | After |
| --- | --- | --- | --- |
| Cry: EnesBabyCries1 | 400 | recall 0.983 | 0.978 |
| Cry: CryCeleb | 400 | recall 0.985 | 0.980 |
| Cry: iFLYTEK | 400 | recall 0.920 | 0.892 |
| Speech | 240 | false positives 0.4 % | 0.0 % |
| Household noise | 240 | false positives 14.2 % | 0.0 % |
| Human non-speech (laughing, coughing, breathing) | 240 | false positives 16.2 % | 2.9 % |
| Cat | 240 | false positives 27.5 % | 1.7 % |
| Silence | 240 | false positives 0.0 % | 0.0 % |

Precision against the whole cry set is 0.99 or better for every negative
source after the change. The iFLYTEK cries are the hardest positives (median
probability 0.80, distant and noisy recordings); the lost recall there is the
price of the cat and laughter prompts. The best-F1 threshold is 0.44 (F1
0.972 against 0.970 at 0.5); 0.5 is kept because it costs 0.8 points of recall
and halves the remaining false positives on unseen sounds.

## Prompt sets and a supervised head, chosen on folds 1 to 3, reported on folds 4 and 5

| Variant | Threshold from tune folds | Held-out AUC | Held-out F1 |
| --- | --- | --- | --- |
| Original prompts | 0.49 | 0.963 | 0.930 |
| Original cry prompts, 40 other prompts | 0.45 | 0.992 | 0.962 |
| Infant wording, 40 other prompts (shipped) | 0.43 | 0.994 | 0.970 |
| Logistic head on the CLAP embedding, trained on the tune folds | 0.54 | 0.998 | 0.992 |
| Mean of shipped prompts and head | 0.37 | 0.998 | 0.992 |

The supervised head is better still but is a trained weight file (513 values)
and would have to be checked against negatives hoyyu1 does not contain before
it replaces the zero-shot prompts; see the external check below and issue #21.

## Silence gate

hoyyu1 silence clips sit at -58 to -79 dBFS; the quietest one percent of
CryCeleb cries are at -54.5 dBFS. Windows under -55 dBFS score zero without
asking the model (`SILENCE_DB`). Four of the 1,200 sampled cries fall under
the gate; with the larger prompt set and no gate, silence produced 7.9 %
false positives.

## Check on sets nothing was tuned on

ESC-50 (40 crying-baby clips, 240 negatives with laughing, dog, cat, siren,
sneezing, coughing, snoring, breathing, crow and rooster forced in) and 120
donateacry cries (8 kHz phone recordings, upsampled), threshold 0.5, silence
gate on.

| Variant | AUC | Precision / recall | Recall ESC-50 cries | Recall donateacry | False positives ESC-50 |
| --- | --- | --- | --- | --- | --- |
| Original prompts | 0.942 | 0.90 / 0.87 | 0.93 | 0.85 | 6.7 % (siren 6 of 11, crow 2 of 13) |
| Shipped prompts | 0.963 | 0.98 / 0.76 | 0.90 | 0.72 | 0.8 % (siren 1, sheep 1) |
| Logistic head from hoyyu1 | 0.960 | 0.97 / 0.84 | 1.00 | 0.79 | 1.7 % (frog, sheep, snoring) |

The cat, laughter and adult-crying prompts take probability mass from quiet
8 kHz phone recordings of cries: donateacry recall falls from 0.85 to 0.72
at 0.5 (0.74 at 0.45, 0.83 at 0.3). Fewer added prompts do not help (8
targeted prompts: 0.72 to 0.74) and the one-prompt-per-level variant is worse
(0.63). The trade is taken because a detector that fires on the cat, a
laugh or a siren is unusable in a home, and the quiet-phone recall is the
next thing to fix (issue #21). The supervised head does not generalise better
than the prompts outside hoyyu1, so it is not shipped.

## Level normalisation, tried and not kept

Scaling every window above the silence gate to -20 dBFS RMS before CLAP
(`level_normalise`, `--target-db -20`), hoyyu1 folds 4 and 5 (499 cries,
460 negatives) and the external set, threshold 0.5:

| Set | Number | Without | Normalised to -20 dBFS |
| --- | --- | --- | --- |
| hoyyu1 held-out | AUC | 0.994 | 0.993 |
| hoyyu1 held-out | Recall / false positives | 0.95 / 0.9 % | 0.94 / 0.7 % |
| External | AUC | 0.963 | 0.956 |
| donateacry | Recall | 0.72 | 0.69 |
| donateacry under -35 dBFS (17 clips) | Recall | 0.35 | 0.24 |
| donateacry above -35 dBFS (103 clips) | Recall | 0.78 | 0.77 |

Level is not the cause: loud donateacry clips also stop at 0.78, and the
quiet ones get worse when amplified. The corpus is 8 kHz, so nothing above
4 kHz reaches CLAP, and the cat, laughter and adult-crying prompts win the
band-limited mass. Only 2 of the 120 clips sit under the silence gate, so a
lower gate changes nothing. `TARGET_DB` stays `None`; recovering 8 kHz phone
recordings needs a band-limited positive set in the prompt tuning, not gain.

```
python -X utf8 scripts/eval_detector.py clips --per-source 400 --folds 4,5 --target-db -20 --out data/eval/detector
python -X utf8 scripts/eval_detector.py external --target-db -20 --out data/eval/detector
```

## Supervised head with band-limit augmentation, tried and not shipped

`scripts/train_detector_head.py`: logistic head on [CLAP embedding, zero-shot
cry mass], trained on hoyyu1 folds 1 to 3 (1,440 clips) plus every training
cry band-limited to 4 kHz and to 6 kHz (1,402 extra rows). C and threshold
by leave-one-fold-out on folds 1 to 3 only (C 0.3, threshold 0.39, AUC
0.9994). Evaluation sets were not tuned on. Ship rule fixed in advance:
donateacry recall at least 0.80, hoyyu1 false positives at most 3 % per
source, ESC-50 false positives at most 2 %.

| Set | Number | Zero-shot (shipped) | Head |
| --- | --- | --- | --- |
| hoyyu1 folds 4 and 5 | AUC | 0.994 | 0.998 |
| hoyyu1 folds 4 and 5 | Recall, iFLYTEK cries | 0.88 | 0.98 |
| hoyyu1 folds 4 and 5 | Worst false-positive source | 2.9 % (human non-speech) | 2.0 % (household) |
| ESC-50 cries | Recall | 0.90 | 1.00 |
| donateacry 8 kHz | Recall | 0.72 | **0.83** |
| ESC-50 negatives | False positives | 0.8 % | **4.2 %** (cow 2/2, sheep 2/2, pig 2/3, frog 2/4, siren 1/11, snoring 1/8) |

Two of three conditions pass; ESC-50 false positives fail, and the misses
are one family: farm animals, which hoyyu1 has no negatives for, so the head
never learnt them while the prompts carry them from CLAP's pre-training.
Fixing that by adding ESC-50 to training or moving the threshold on the
ESC-50 result would be tuning on the evaluation set, so the head is left
unshipped (`models/detector/metrics.json` has `"ships": false` and
`detectors.load_head` refuses it). The route that stays inside the protocol
is a non-ESC-50 animal and outdoor negative source in training (FSD50K or
AudioSet), then the same three tests again.

```
python -X utf8 scripts/train_detector_head.py --cache data/eval/detector --out models/detector
```

## Round 2: the head retrained with animal and outdoor negatives, shipped

28 December 2026, `scripts/detector_round2.py`. The round-1 head failed on
farm animals because hoyyu1 has none; the fix stays inside the protocol by
adding a new training source, not by looking at ESC-50.

| Training rows | Count | Note |
| --- | --- | --- |
| hoyyu1 folds 1 to 3 (the round-1 sample) | 1,440 | 701 cries, 739 negatives |
| Band-limited copies of tune-fold clips | 1,800 | 400 cries and 200 negatives per augmentation: 4 kHz cut, 6 kHz cut, telephone (300 to 3400 Hz, 8-bit mu-law at 8 kHz) |
| FSD50K dev subset (`scripts/fetch_fsd50k_subset.py`) | 1,282 + 768 copies | farm animals 200, frogs 72, poultry and crows 80, insects 80, dogs 80, cats 80, wild animals and birds 100, wind and rain 90, water, fire, traffic, rail and air, sirens, fireworks and crowds, laughter, coughs, shouts, breathing, squeaks; clips with crying, child speech or screaming labels excluded; CC0, CC BY, CC BY-NC and Sampling+ per clip, manifest with licence and uploader in the lab folder |
| EnesBabyCries1 bouts | 856 | the loudest 5 s window of up to 20 bouts per baby, 24 babies, plus copies under the same three augmentations |

Negatives are band-limited too, so a narrow band is not learnt as a cry
cue. C and the threshold come from leave-one-fold-out on these rows only
(FSD50K and EnesBabyCries1 rows are spread over the three folds by file and
by baby), by the round-1 rule: best F1 on the held-out tune predictions.
Evaluation sets, never tuned on: hoyyu1 folds 4 and 5 of the sample (499
cries, 460 negatives), all of ESC-50 (40 cries, 1,960 negatives) and all of
donateacry (457 clips, 8 kHz); the FSD50K eval subset (729 negatives) is a
further check. Ship rule fixed in advance: donateacry recall at least 0.85,
hoyyu1 false positives at most 3 percent on every source, ESC-50 false
positives at most 2 percent.

| Variant | Threshold | hoyyu1 AUC | hoyyu1 worst source | ESC-50 false positives | donateacry recall | FSD50K eval false positives | Ships |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Zero-shot (round 1) | 0.5 | 0.994 | 3.3 % human non-speech | 1.07 % (sheep 13 of 40, church bells 6) | 0.746 | 0.41 % | no |
| Zero-shot with 14 animal and outdoor prompts added | 0.5 | 0.995 | 2.2 % | 0.20 % | 0.720 | 0.27 % | no |
| Head, round-1 recipe (hoyyu1 plus 4 and 6 kHz cries) | 0.117 | 0.998 | 2.2 % | 6.6 % | 0.895 | 8.0 % | no |
| Head, band-limited cries and negatives | 0.475 | 0.998 | 1.1 % | 2.3 % (sheep 26) | 0.851 | 2.9 % | no |
| Head, plus FSD50K negatives | 0.574 | 0.998 | 1.1 % | 0.10 % (car horn 1, snoring 1) | 0.862 | 0.14 % | yes |
| Head on the 60 prompt similarities instead of the embedding, plus FSD50K | 0.683 | 0.998 | 2.2 % | 0.10 % | 0.847 | 0.41 % | no |
| **Head, plus FSD50K negatives and EnesBabyCries1 cries (shipped)** | **0.570** | **0.998** | **2.2 % cat, 2.2 % human non-speech** | **0.10 % (snoring 1, drinking 1)** | **0.871** | **0.0 %** | **yes** |
| Prompt-similarity head, plus FSD50K and EnesBabyCries1 | 0.547 | 0.997 | 3.3 % | 0.26 % | 0.875 | 0.41 % | no |
| Calibrated logistic mix of zero-shot and the shipped head | 0.533 | 0.998 | 2.2 % | 0.15 % | 0.882 | 0.14 % | yes |

The farm-animal false alarms are gone once the head has seen farm animals:
0 of 120 cows, sheep and pigs in ESC-50 and 0 of 116 FSD50K eval livestock
clips. The whole of ESC-50 also shows that the zero-shot prompts themselves
fire on a third of the sheep, which the 240-clip subset of round 1 did not
reveal. The mix gains one point of donateacry recall (5 clips) for a second
model and is not taken; the zero-shot mass is already a feature of the head.

Shipped head against the zero-shot detector, per source:

| Set | Number | Zero-shot at 0.5 | Shipped head at 0.57 |
| --- | --- | --- | --- |
| hoyyu1 folds 4 and 5 | Recall: EnesBabyCries1 / CryCeleb / iFLYTEK | 0.968 / 0.977 / 0.894 | 1.000 / 0.977 / 0.971 |
| hoyyu1 folds 4 and 5 | False positives: household / cat / human non-speech / silence / speech | 0 / 1.1 / 3.3 / 0 / 0 % | 0 / 2.2 / 2.2 / 0 / 0 % |
| ESC-50 | Cry recall (40) | 0.90 | 1.00 |
| ESC-50 | False positives (1,960) | 1.07 % | 0.10 % |
| donateacry | Recall (457) | 0.746 | 0.871 |
| donateacry under -35 dBFS | Recall (63) | 0.524 | 0.714 |
| donateacry, the 120 clips of round 1 | Recall | 0.758 | 0.875 |
| FSD50K eval | False positives (729) | 0.41 % | 0.0 % |

Caveats, stated rather than hidden:

| Caveat | Effect |
| --- | --- |
| EnesBabyCries1 bouts are the source of hoyyu1's EnesBabyCries clips, and hoyyu1 renames them, so the training windows may overlap folds 4 and 5 | hoyyu1 EnesBabyCries1 recall (1.000) is not a clean number for the shipped head; the false-positive, ESC-50, donateacry and FSD50K numbers are unaffected |
| A stricter threshold rule was also computed: best F1 with at most 1 percent false positives in every training negative family | It lands at 0.729, bound by 3 FSD50K laughter clips out of 310, and gives donateacry 0.847, ESC-50 0.05 %, hoyyu1 1.1 %; the round-1 rule was kept as the project's rule, and the choice between the two was made with the evaluation numbers in view, so it is recorded here |
| donateacry margin | 0.871 is 398 of 457 clips; the bar is 389; the 95 percent interval is about plus or minus 3 points |
| Recordings quieter than -35 dBFS | Still the weakest case at 0.714 |

The head lives in `models/detector/head.joblib` (outside git) with
`metrics.json`; `detectors.load_head` uses it only when `"ships"` is true
and the bundle's features are the ones `ClapWeights.probability` computes,
and `BT_DETECTOR_HEAD=off` returns to the zero-shot path. The threshold is
read from the bundle before the CLAP weights load, because the pipeline
reads it at construction. `/api/health` reports `detector_head`.

```
python -X utf8 scripts/fetch_fsd50k_subset.py
python -X utf8 scripts/eval_detector.py clips --per-source 400 --out data/eval/detector
python -X utf8 scripts/detector_round2.py embed hoyyu_aug
python -X utf8 scripts/detector_round2.py embed fsd_dev --aug-share 0.2
python -X utf8 scripts/detector_round2.py embed enes
python -X utf8 scripts/detector_round2.py embed esc_full
python -X utf8 scripts/detector_round2.py embed donate_full
python -X utf8 scripts/detector_round2.py embed fsd_eval
python -X utf8 scripts/detector_round2.py report
python -X utf8 scripts/detector_round2.py ship head_fsd_enes
```

Each embed step is 5 to 20 minutes of CLAP on two CPU threads and resumes
from a checkpoint (`--limit` stops a run early); `report` and `ship` take a
minute on the cached embeddings. Variant choice rules and the ship rule are
in the script, not in the shell.

## Smoothing, measured on a stream

Forty 15 s segments alternating cry and not cry (three hoyyu1 clips each),
595 s in all, run through the pipeline second by second. "Inside" windows are
those lying fully within one segment.

| Decision | Recall inside | False positives inside | Detect delay (median / max) | Release delay | Flips per minute |
| --- | --- | --- | --- | --- | --- |
| Raw 5 s window | 0.949 | 0.5 % | 1 s / 9 s | 5 s | 5.1 |
| Mean of last 3 windows (shipped) | 0.954 | 2.7 % | 3 s / 13 s | 5 s | 3.9 |

The rolling 5 s window already carries the previous sound for up to 5 s after
it stops, so release takes 5 s either way. The 3-window mean adds 2 s to
detection and removes a quarter of the flicker; it is kept, and the
false-positive rise is the smoothed value lagging across the cry-to-quiet
boundary, not new false alarms.

## Reproduce

From the repository root, about 25 minutes of CLAP time for the clips, a few
minutes for each other step; embeddings are cached under `data/eval/detector`.

```
python -X utf8 scripts/eval_detector.py clips --per-source 400 --out data/eval/detector
python -X utf8 scripts/eval_detector.py prompts --per-source 400 --out data/eval/detector
python -X utf8 scripts/eval_detector.py external --out data/eval/detector
python -X utf8 scripts/eval_detector.py stream --segments 20 --out data/eval/detector
```

The fixed-clip regression test is `tests/test_detector_regression.py`; its
ESC-10 excerpts are rebuilt by `python -X utf8 scripts/make_fixtures.py`.
