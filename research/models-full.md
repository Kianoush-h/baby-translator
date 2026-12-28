# Pretrained baby-cry models: out-of-the-box CPU evaluation

Date: 27 Dec 2026. Machine: Windows 11 laptop (2015-class i7, 4 physical / 8 logical cores), GTX 960M unused (CPU only), torch 2.16 CPU, transformers 5.27, Python 3.12 (`venvs/hf`; `venvs/sk15` with scikit-learn 1.5.2 for one old pickle).
Harness: `scripts/eval_models.py` (per-clip scores cached in `out/scores/`, all metrics in `out/results.json`; the same numbers are in `models.json`). Re-run on a new model by adding one entry to `DETECTORS` / `REASONERS` and running `--task detect|reason report --write-json`.

## Data

| set | clips | notes |
|---|---|---|
| donateacry (cleaned) | 457: hungry 382, discomfort 27, tired 24, belly_pain 16, burping 8 | **8 kHz mono, 6.5–7.1 s**. Every 16 kHz model sees upsampled audio with nothing above 4 kHz. Majority baseline ("always hungry"): acc 0.836, balanced acc 0.200, macro-F1 0.182. |
| ESC-50 crying_baby | 40 | 44.1 kHz, 5 s, resampled to each model's rate |
| ESC-50 negatives | 200 | 20 each of laughing, dog, cat, siren, sneezing + 100 random from the other 44 classes (seed 0); list in `out/detection_set.csv` |

Detection metrics are given on **ESC-only** (40 cry vs 200 non-cry, clean 5 s clips) and **all** (ESC cries + 457 donateacry vs the same 200 negatives). Reason metrics are on all 457 donateacry clips. Latency = median of 7 runs on one 5 s clip, 4 torch threads, idle machine (final pass at 21:27–21:30).

## A. Cry detection (cry vs not-cry)

Score for AudioSet models = max sigmoid over {"Baby cry, infant cry", "Crying, sobbing", "Whimper"}; CLAP = softmax mass on 3 cry prompts vs 10 non-cry prompts; fine-tuned cry models = 1 − P(non-cry classes).

| model | ESC AUC | all AUC | P / R @0.5 (ESC) | P / R @0.5 (all) | best-F1 threshold (ESC) | ms / 5 s | params | verdict |
|---|---|---|---|---|---|---|---|---|
| **laion/clap-htsat-unfused, zero-shot** | **1.000** | 0.991 | 0.98 / 1.00 | 1.00 / 0.93 | 0.66 → P 1.00 R 1.00 | **292** | 153 M | best overall: works at 0.5, fastest strong model; needs 48 kHz input |
| **MIT/ast-finetuned-audioset-10-10-0.4593** | **1.000** | **0.994** | 1.00 / 0.72 | 1.00 / 0.60 | 0.14 → P 1.00 R 1.00 | 2105 | 87 M | equally accurate; use threshold ≈ 0.1–0.15, not 0.5; pads every clip to 10.24 s, hence slow |
| bookbot/distil-ast-audioset | 0.986 | 0.971 | 1.00 / 0.62 | 1.00 / 0.51 | 0.23 → P 1.00 R 0.88 | 1151 | 44 M | half the AST cost, small accuracy loss |
| Grimyow/baby-cry-4class (1 − P(non_cry)) | 0.958 | 0.996 | 0.28 / 1.00 | 0.83 / 1.00 | 0.94 → P 0.76 R 0.80 | 1836 | 316 M | over-fires (frog, pig, coughing); "all" flattered by its training data |
| Kibalama/crying_baby_wav2vec2 (1 − P(noise/silence/laugh)) | 0.732 | 0.978 | 0.34 / 0.42 | 0.93 / 0.95 | 0.34 → P 0.34 R 0.75 | 693 | 95 M | fires on coughing/sneezing; "all" flattered by its training data |
| manfye/baby-cry-detector (ONNX CNN, our port) | 0.484 | 0.671 | 0.00 / 0.00 | 0.68 / 0.04 | 0.01 → P 0.21 R 0.82 | 21 | ~0.1 M | chance level; feature pipeline not published (see caveats) |
| manfye/baby-cry-detector, input-stat calibrated | 0.800 | 0.746 | 0.17 / 1.00 | 0.72 / 0.99 | 0.87 → P 0.38 R 0.75 | 25 | ~0.1 M | still weak after matching its stored feature means |
| Rafeq/wav2vec2-base-cry-classification (1 − P(not_cry)) | 0.473 | 0.743 | 0.05 / 0.05 | 0.85 / 0.50 | — | 717 | 95 M | useless as detector |
| YAMNet (tf-hub / thelou1s/yamnet) | not run | | | | | | 3.7 M | TensorFlow installs on 3.12 but its native DLL is blocked by this machine's Application Control policy; no ONNX/PyTorch port on the Hub |

Strict "Baby cry, infant cry"-only score: AST ESC AUC 1.000 / all 0.996, distil-AST 0.993 / 0.985; CLAP with the single prompt "a baby crying" 0.975 / 0.977 (the 3-prompt ensemble helps CLAP).
None of CLAP / AST / distil-AST produced a false positive on laughing, dog, cat, siren or sneezing at their best-F1 threshold.

## B. Cry reason (hungry / belly_pain / burping / discomfort / tired)

**Important:** every usable 5-class model was trained on donateacry itself (AmeerHesham: `Nooon/Donate_a_cry`; captaainal: "Donate-a-Cry corpus (~450 clips)"; Wiam: unnamed 457-clip set with the same labels and a 92-clip eval = 20 % of donateacry; Kibalama/Nerdy37: Kaggle `baby-cry` sets that bundle donateacry; manfye: "donate-kaggle"). **The donateacry numbers below are therefore training-set numbers, not generalization estimates.** Confusion matrices: rows = true (belly_pain, burping, discomfort, hungry, tired), cols = predicted (same order + other).

| model | labels | acc | bal. acc | macro-F1 | ms / 5 s | prediction histogram / confusion | verdict |
|---|---|---|---|---|---|---|---|
| majority baseline ("hungry") | 5 | 0.836 | 0.200 | 0.182 | 0 | hungry ×457 | reference |
| **captaainal/baby-cry-ast, standard 16 kHz** | 5 donateacry | **0.969** | **0.846** | **0.911** | 2428 | [[14,0,0,2,0],[0,6,0,2,0],[0,0,22,5,0],[0,0,0,382,0],[0,0,0,5,19]] | only fine-tune that works with standard preprocessing; trained on this test set |
| captaainal/baby-cry-ast, 8 kHz-as-16 kHz | 5 | 0.869 | 0.375 | 0.468 | 2284 | hungry 442 | the quirk hurts it (it was trained correctly resampled) |
| AmeerHesham/distilhubert-finetuned-baby_cry, correct 16 kHz input | 5 donateacry | 0.810 | 0.208 | 0.203 | 583 | hungry 441, discomfort 9, tired 7 | majority-class behaviour |
| same, zero-padded to 10 s | 5 | 0.786 | 0.196 | 0.185 | 926 | hungry 432 | padding alone does nothing |
| **same, native 8 kHz samples fed as 16 kHz, padded to 10 s** | 5 | **0.958** | **0.990** | **0.934** | 859 | [[16,0,0,0,0],[0,8,0,0,0],[0,0,27,0,0],[0,0,3,363,16],[0,0,0,0,24]] | the model learned the un-resampled HF dataset (8 kHz arrays passed as 16 kHz). Works only if you reproduce that quirk; and this is its training set |
| same, 8 kHz-as-16 kHz, no padding | 5 | 0.908 | 0.899 | 0.843 | 188 | 349 hungry right, 18→discomfort, 15→tired | confirms the sample rate is the active ingredient |
| Wiam/distilhubert-finetuned-babycry-v7 (= qiaoen04/…-v7, identical sha256) | 5 | 0.035 | 0.200 | 0.014 | 358 | one class ×457 (config index 3) | constant predictor; card's constant 0.8696 accuracy = always-majority on its split. 8 kHz variant identical |
| Wiam/baby-cry-classification-finetuned-babycry-v4 (= dinhkhoi2101ltv/…, identical sha256) | 5 | 0.035 | 0.200 | 0.014 | 1816 | one class ×457 | constant predictor; 8 kHz variant identical |
| Wiam/wav2vec2-lg-xlsr-…-babycry-v2 | 5 | 0.035 | 0.200 | 0.014 | 1857 | one class ×457 | constant predictor |
| Wiam/wav2vec2-large-xlsr-53-english-…-v3 | 5 | 0.035 | 0.200 | 0.014 | 1780 | one class ×457 | constant predictor |
| Kibalama/crying_baby_wav2vec2, 16 kHz | 9 (5 + cold_hot, laugh, noise, silence) | 0.836 | 0.200 | 0.182 | 795 | hungry ×457 | exactly the majority baseline |
| Kibalama/crying_baby_wav2vec2, 8 kHz-as-16 kHz | 9 | 0.020 | 0.005 | 0.009 | 359 | noise 394, laugh 42 | its training audio was not 8 kHz |
| foduucom/baby-cry-classification (SVC, 194 librosa features) | 5 | 0.313 | 0.429 | 0.220 | 108 | burping 196, hungry 122, discomfort 67, belly 49, tired 23 | README feature params undefined (n_bands=7, fmin=100 inferred); hungry recall 0.30 |
| Nerdy37/baby-cry-analyzer (xgboost stacking, 11 labels, needs sklearn ≤ 1.5) | 11 (5 + cold_hot, laugh, lonely, noise, scared, silence) | 0.116 | 0.445 | 0.162 | 137 | 96 clips → cold_hot; hungry recall 0.04; belly_pain 14/16, burping 4/8 | minority classes partly right, majority wrong |
| manfye/baby-cry-reasoning (ExtraTrees, 217 features; our port of runtime/extra-trees.ts) | 6 (5 − tired + lonely, scared) | 0.786 | 0.251 | 0.243 | 53 | hungry 420, scared 22, burping 13, discomfort 2 | near-majority; its own card says 62 % on a dev split |
| Grimyow/baby-cry-4class (distress/hunger/non_cry/positive) | 4, not mappable to 5 | — | — | — | 1836 | detection only | |
| Rafeq/* (asphyxia/deaf/hunger/normal/not_cry/pain) | 6, Baby-Chillanto-style | — | — | — | 717 | detection only | |

Not run: kanishka089/InfantCryingReason (Keras .h5, no label list, needs TF), Cubic08/InfantCryClassifier (bare .pth, no code), Rafeq/donate_cry_classification + MennaHalim (custom `Wav2Vec2ForSpeechClassification` class, needs the author's code), ericcbonet/* (TF SavedModel / tflite, no feature contract), billwang233 (Kibalama variant without preprocessor), KuniQuoc / ayskrim (empty repos), ALM/hubert-base-audioset (SSL encoder, no classifier head; used as embedder below).

## C. Embedding + linear baseline (stratified 5-fold CV on donateacry, no leakage)

| embedding | dim | logreg (class-balanced) macro-F1 / bal. acc | logreg macro-F1 | MLP-256 macro-F1 |
|---|---|---|---|---|
| MIT AST pooled | 768 | **0.344 / 0.322** | 0.270 | 0.272 |
| ALM/hubert-base-audioset mean+std | 1536 | 0.306 / 0.291 | 0.246 | 0.293 |
| librosa MFCC-20 stats + spectral | 66 | 0.221 / 0.265 | 0.215 | 0.271 |
| 6 prosody features (F0 median/std, voiced %, RMS, RMS std, burst rate) → RF | 6 | 0.246 / 0.247 | | |

Balanced logreg on AST embeddings, confusion [[3,0,1,12,0],[0,1,1,6,0],[1,0,7,19,0],[6,4,12,349,11],[0,0,0,21,3]] — minority classes are barely above chance. With 457 clips (8 burping) and parent-reported labels, honest cross-validated macro-F1 tops out around 0.3–0.35. Fine-tuning a transformer on this data cannot be expected to do much better; the published fine-tunes that look good are reporting training-set or leaky-split numbers. The fine-tuning question ("is it worth it with this little data?") is answered: not on donateacry alone — collect more, better-labelled audio first.

Prosody by label (means): F0 median 376–399 Hz, F0 std 75–103 Hz, RMS −22 to −30 dB, burst rate 3.4–5.0 /s for all five classes — reasons are not separable by pitch/loudness/rhythm in this corpus.

## Best stack recommendation

1. **Detector: `laion/clap-htsat-unfused` zero-shot or `MIT/ast-finetuned-audioset-10-10-0.4593` — both AUC 1.000 on ESC-50 and > 0.99 with donateacry.** CLAP is the practical pick: the 0.5 softmax threshold works as-is (P 0.98 / R 1.00), it is the fastest strong detector (0.3 s per 5 s clip vs 2.1 s for AST, because HTS-AT runs on exactly 5 s while AST always pads to 10.24 s), and the same embedding gives free "a baby laughing / babbling / fussing / screaming" prompts for mood. Cost: 48 kHz input and 153 M params (615 MB). AST is the choice if you want AudioSet's 527 labels (Whimper / Screaming / Baby laughter) for the severity ladder; use score = max of {Baby cry, Crying/sobbing, Whimper} sigmoids with threshold **≈ 0.12** (0.5 misses 30–40 % of cries), or `bookbot/distil-ast-audioset` (threshold ≈ 0.2, half the cost) / the int8 ONNX export `Xenova/ast-finetuned-audioset-10-10-0.4593` (90 MB) for browser/CPU. Either way: rolling 5 s window every 1–2 s, require 2 consecutive positives to declare "crying".
2. **Reason: `captaainal/baby-cry-ast` is the only public model worth wiring in, and only as a hint.** It is the one fine-tune that takes standard 16 kHz input and produces non-degenerate output (acc 0.969 / bal-acc 0.846 / macro-F1 0.911 on donateacry — which is its training set, so its real accuracy is unknown and certainly lower; it still predicts "hungry" for 87 % of clips). It is the AST architecture, so it shares the AST detector's mel front-end (one front-end, two heads) at ~2.4 s/clip here. `AmeerHesham/distilhubert-finetuned-baby_cry` is the runner-up (0.93 macro-F1, 3× faster) but only works if the input is downsampled to 8 kHz, zero-padded to 10 s and presented as 16 kHz — its training pipeline never resampled the HF dataset — so avoid it unless you reproduce that quirk deliberately. Every other reason model is a constant predictor or worse than the majority baseline. Show the reason as a low-confidence hint with "hungry" as the prior, and plan to replace it with your own classifier: AST (or CLAP) embeddings + balanced logistic regression, retrained as you collect labelled clips; donateacry alone supports ≈ 0.34 macro-F1 under honest cross-validation, which is the realistic bar.
3. **Mood / stress: no pretrained model exists; build an arousal index from librosa + the detector itself.** Per 5 s window: F0 median and range (pyin, 200–1000 Hz), voiced fraction, RMS level and its variability, cry-burst rate (onset count / s), spectral centroid; plus the AST probabilities for *Whimper < Crying/sobbing < Baby cry < Screaming / Wail, moan* as a severity ladder, or CLAP prompts ("a baby fussing" / "a baby crying" / "a baby screaming") if CLAP is the detector. Map to calm / fussing / crying / distressed with hand-tuned thresholds, then calibrate on your own recordings. Do not call it "pain".

## Caveats (read before quoting numbers)

- donateacry is **8 kHz**; all 16 kHz models were evaluated on upsampled audio. The AmeerHesham result shows models trained on this corpus may silently depend on the wrong sample rate — any production pipeline must pin the exact preprocessing (rate, padding, normalization) the model was trained with, and we verified each model's behaviour under both contracts.
- Reason models were trained on the same 457 clips they are scored on here; the cards' own "held-out" numbers are either training-set, SMOTE-balanced-before-split (AmeerHesham), or majority-class constants (Wiam v2/v3/v4/v7: identical accuracy at every epoch; config label order is probably also wrong — they output config index 3). qiaoen04 and dinhkhoi2101ltv are byte-identical re-uploads of Wiam models (same model.safetensors sha256).
- Detection "all" AUC uses donateacry as positives, so models trained on donateacry (Grimyow, Kibalama, manfye) are flattered there; judge detectors on the ESC-only column.
- manfye/baby-cry-detector: the ONNX graph and training feature means/stds are published but the feature extraction code is not; our port reproduces the sibling TypeScript runtime's conventions and lands 3.6–8.5 nats below the stored means per mel bin, so its result is a lower bound. The calibrated variant is not an out-of-the-box number.
- foduucom's README leaves spectral-contrast parameters undefined; n_bands=7/fmin=100 was inferred from the SVC's 194-dim input. Nerdy37 needs scikit-learn ≤ 1.5 and xgboost. Both pickles were loaded with an allow-listed unpickler (numpy/scipy/sklearn/xgboost/joblib only).
- Latencies are from a 2015-class laptop CPU; expect roughly 2–4× faster on a modern 4-core desktop. An earlier pass taken while another job held the CPU at 100 % was 1.5–2× slower (e.g. AST 4.7 s) — the idle numbers above are the ones to use.
- Negatives contain no speech/TV/white-noise/adult-crying clips (ESC-50 has none); add them before trusting a false-positive rate in a nursery.
- Labels in donateacry are parent-reported single reasons for 7 s snippets; the ceiling of any reason classifier is bounded by that label noise.
