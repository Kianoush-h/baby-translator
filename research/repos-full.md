# Baby-cry repos: local evaluation (27 Dec 2026)

Environment: Windows 11, Python 3.12 venvs (uv-managed interpreter + stdlib `venv`; `uv venv` launchers and several freshly released unsigned DLLs - scikit-learn 1.10, xgboost 3.5, TensorFlow 2.18+ - are blocked by Windows Smart App Control, so older signed-reputation versions were pinned), CPU only (GTX 960M unused). Pretrained-model evaluations were running on the same CPU throughout, so every latency and training-time figure here is an upper bound.
Data: donateacry cleaned corpus, 457 WAV clips, 8 kHz mono, ~7 s (hungry 382, discomfort 27, tired 24, belly_pain 16, burping 8). Fixed stratified 80/20 split, seed 42 -> 365 train / 92 test (77 hungry, 5 discomfort, 5 tired, 3 belly_pain, 2 burping). Majority baseline on the test split: accuracy 0.837, balanced accuracy 0.20, macro-F1 0.18.
All helper/eval scripts are in `scripts/`; raw results in `out/*.json`; repos untouched in `repos/`.

## Ranked summary

| # | repo | stars | last commit | licence | what | installs | runs | weights | best honest result on donateacry | latency / 7 s clip (CPU) | quality | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | PaperClipss/InfantCry | 3 | 2026-11-20 | MIT | Reason classification | yes | yes | yes | bal-acc 0.2729 / macro-F1 0.2573 (fine-tuned, 92-clip test) | model forward 61.9 ms per 7 s clip (batched, CPU) | 4/5 | **KEEP** |
| 2 | AbrarAhmed111/mamtaai-ml | 7 | 2026-08-27 | MIT | Reason classification | yes | partly | yes | bal-acc 0.5848 / macro-F1 0.4227 (shipped model, 92-clip test, **leaked**) | 250.7 ms median API round-trip per 7 s clip (noise reduction + 133 fea | 3/5 | **BORROW** |
| 3 | giulbia/baby_cry_detection | 287 | 2019-08-04 | 'new BSD' in setup.py | Cry **detection** (cry vs silence / noise / baby-laugh) | yes | yes | no | detector P 0.8696 / R 0.5 (retrained @8 kHz) | 112.0 ms per 5 s clip (features + SVM, CPU) at 44.1 kHz | 3/5 | **DROP** |
| 4 | echoCodeScript/Infant-Cry-Classification-ML-Model | 29 | 2023-05-12 | none | Reason classification | yes | yes | no | bal-acc 0.3707 / macro-F1 0.3758 (XGBoost, holdout) | 322.6 ms feature extraction per 7 s clip (tonnetz dominates) + <1 ms c | 1/5 | **DROP** |
| 5 | nghiemmmm/Infant-Cry-Classification | 1 | 2026-08-10 | none | Reason classification | partly/no | yes | no | bal-acc 0.223 / macro-F1 0.1479 (shipped AST, 92-clip test, mostly **leaked**) | 5312.1 ms per 7 s clip on CPU (measured with other jobs running | 2/5 | **DROP** |
| 6 | Chiranth-Janardhan-moger/The-Silent-Cry-Decoder | 1 | 2026-08-19 | MIT | Reason classification | partly/no | no | no | not run | n/a (Whisper-small encoder alone is ~1 s per clip on CPU) | 3/5 | **DROP** |
| 7 | martha92/babycry | 35 | 2023-12-05 | none | Reason classification | partly/no | partly | yes | bal-acc 0.1456 / macro-F1 0.0566 (shipped .h5, all clips, **leaked**) | 2709.4 ms per clip (CPU, incl. librosa load at 44.1 kHz) | 1/5 | **DROP** |
| 8 | kartik-samnotra/EmbedAug-Classification | 2 | 2025-08-01 | none | Different task | yes | yes | yes | bal-acc 0.2488 / macro-F1 0.2293 (retrained CNN, 92-clip test) | 5.35 ms per clip (model only, batched) | 2/5 | **DROP** |
| 9 | SrijanShovit/CrySense | 23 | 2023-12-28 | none | Reason classification | partly/no | no | no | bal-acc 0.1974 / macro-F1 0.181 (reproduced CNN, 92-clip test) | 19.59 ms per clip (model only) | 1/5 | **DROP** |

## Recommendation

1. **KEEP PaperClipss/InfantCry** as the engineering base: MIT, PyTorch CRNN that runs in tens of milliseconds on CPU, FastAPI backend, web and Capacitor mobile clients already wired to a `/api/analysis` upload endpoint. Replace its PostgreSQL/auth layer with something lighter and retrain the CRNN on our data (its Dunstan-trained weights are useless on donateacry: balanced accuracy 0.15 zero-shot).
2. **BORROW from AbrarAhmed111/mamtaai-ml**: the service layout (routers/services), the SSE streaming progress endpoint, noise reduction + 133-feature audio service, and the retrain-from-feedback loop. Its shipped XGBoost gives the best numbers here but it was trained on donateacry, so treat them as an upper bound, and fix its `tags_metadata` bug before anything else.
3. Optional third: **giulbia/baby_cry_detection** only as a pattern for a cheap cry/no-cry gate (5 s windows + majority vote) in front of the reason classifier; retrain it at the target sample rate.

Everything else is DROP: martha92 (un-runnable, no licence), echoCodeScript and CrySense (leaked 99 % claims, at or below the majority baseline on the real corpus), nghiemmmm (350 MB AST from a personal Drive, seconds per clip, no licence), Silent-Cry-Decoder (no weights, Whisper-heavy), EmbedAug (different dataset/task).

The uncomfortable finding for the new project: with 457 clips of which 382 are 'hungry', **no approach tested here gets a trustworthy balanced accuracy much above 0.4-0.5** for the five needs; the non-hungry classes have 8-27 examples. 'Mood' and 'stress' are not labelled in this corpus at all. Plan for more / better-labelled data (or a cry/no-cry + intensity front end) before promising need, mood and stress.

---

## 1. PaperClipss/InfantCry

- **Stars:** 3  **Last commit:** 2026-11-20  **Licence:** MIT
- **What it does:** Reason classification, 5 classes = Dunstan Baby Language sounds mapped to needs (hunger, sleepiness, burping, gas/lower-wind pain, physical discomfort) - a 1:1 map onto donateacry's 5 labels
- **Framework:** PyTorch CRNN (3 conv blocks -> 2-layer BiLSTM-128 -> temporal attention -> linear) on 80-band log-mel at 16 kHz, 7 s; FastAPI backend (PostgreSQL + argon2 sessions), vanilla-JS web frontend, Capacitor mobile app, mock Express server
- **Installs:** Model code: yes (CPU torch 2.16). Backend as published: **no** - `psycopg`/`psycopg_pool`/`passlib` not in a requirements file, and it hard-requires `DATABASE_URL` to a PostgreSQL server with a `cry_analysis` schema, seeding an admin user with a default password; the frontend has a Tailscale URL hard-coded as `API_BASE` and every call needs a login token.
- **Runs:** Model: yes. API: the repo's own inference module served over HTTP through a 12-line FastAPI wrapper I wrote (no DB) returned predictions for uploaded WAVs; the repo's Express mock server (`frontend/server.js`) starts and answers `/api/analysis` with canned data ('The ML model was not called'). The real backend was not started (needs Postgres).
- **Pretrained weights:** Yes: `model/crnn/crnn_semantic_weighted_no_aug_best.pth` (39 MB, epoch 20, reported val macro-F1 0.912 on its Dunstan split). Trained on 1 552 Dunstan clips, **not** donateacry - a genuine cross-corpus test.
- **Evaluation:** Zero-shot on all 457 donateacry clips (labels mapped 1:1): accuracy **0.0175**, balanced accuracy **0.151**, macro-F1 **0.0076** (n=457) - it calls almost everything 'burping' (357/382 hungry clips). On the 92-clip test split: bal-acc 0.2026. Dunstan vocalisations do not transfer, and donateacry's 8 kHz band leaves the top half of its 16 kHz mel range empty.

Fine-tuning its CRNN with its own recipe (weighted CE, AdamW, ReduceLROnPlateau; reduced to <=15 epochs / 15 min wall-clock per run, on a CPU shared with other evaluation jobs) on the donateacry train split:
- from its checkpoint: accuracy **0.7174**, balanced accuracy **0.2729**, macro-F1 **0.2573** (n=92); 3 epochs in 1091 s CPU, inner-val macro-F1 0.241
- from scratch: accuracy **0.837**, balanced accuracy **0.2**, macro-F1 **0.1822** (n=92); 6 epochs in 1004 s CPU, inner-val macro-F1 0.182

Zero-shot, all 457 clips:

| true \ pred | belly_pain | burping | discomfort | hungry | tired |
|---|---|---|---|---|---|
| **belly_pain** | 0 | 13 | 3 | 0 | 0 |
| **burping** | 0 | 6 | 1 | 0 | 1 |
| **discomfort** | 0 | 27 | 0 | 0 | 0 |
| **hungry** | 1 | 357 | 18 | 2 | 4 |
| **tired** | 0 | 21 | 3 | 0 | 0 |

Fine-tuned from checkpoint, 92-clip test split:

| true \ pred | belly_pain | burping | discomfort | hungry | tired |
|---|---|---|---|---|---|
| **belly_pain** | 1 | 0 | 0 | 2 | 0 |
| **burping** | 0 | 0 | 0 | 2 | 0 |
| **discomfort** | 0 | 0 | 1 | 4 | 0 |
| **hungry** | 1 | 0 | 11 | 64 | 1 |
| **tired** | 1 | 0 | 1 | 3 | 0 |

- **Inference latency:** model forward 61.9 ms per 7 s clip (batched, CPU); 69.3 ms incl. librosa load + log-mel (measured while other jobs were running)
- **Code quality / reusability:** 4/5 - Clean, small, typed PyTorch module with an explicit preprocessing config in the checkpoint; FastAPI backend with auth/feedback tables; web + Capacitor mobile clients. Minus: backend needs Postgres, no requirements file, hard-coded remote URL in the frontend, misleading default admin password.
- **Verdict: KEEP** - Best engineering base for a web app: MIT, PyTorch, FastAPI, frontend and mobile scaffolding already there, and the CRNN is cheap enough for CPU inference. The shipped weights are useless for donateacry; the model must be (re)trained on our data.

## 2. AbrarAhmed111/mamtaai-ml

- **Stars:** 7  **Last commit:** 2026-08-27  **Licence:** MIT
- **What it does:** Reason classification, 5 classes (hungry, tired, discomfort, pain, overstimulated); README/API text also advertises diaper_change, colic, attention which the model does not have
- **Framework:** XGBoost (3.2) on 133 hand features (13 MFCC mean/std/delta stats, pitch, spectral, chroma, contrast, duration, spectrogram stats) at 22.05 kHz with noise reduction; FastAPI with audio/classification/streaming routers, SSE progress, train/improve/upload endpoints; also a wav2vec2 fine-tuning script (weights not shipped)
- **Installs:** Mostly: `requirements-prod.txt` installs on 3.12 (xgboost pinned to 3.2.0 because 3.5 is blocked by Smart App Control; fastapi must be <1 or any version - see bug). Kaggle/HF upload scripts need accounts and were not touched. Trained-model pkl is in the repo.
- **Runs:** `api/main.py` cannot start on any FastAPI version: it passes a non-existent `tags_metadata=` kwarg to `FastAPI()` (should be `openapi_tags`). Mounting its own routers in a plain FastAPI app works; `/api/classification/model-info` and `/predict-from-audio` answered for all 457 clips.
- **Pretrained weights:** Yes: `models/baby_cry_classifier_v1.0.0.pkl` (11 MB, XGBoost, 15 606 training samples; self-reported test acc 0.713). Training sources listed in `prepare_all_datasets.py` **include donateacry and the Infant Cry Audio Corpus (which contains donateacry)**, so our evaluation is optimistic.
- **Evaluation:** Through its own API on all 457 clips (pain->belly_pain; burping has no class): accuracy **0.7899**, balanced accuracy **0.5052**, macro-F1 **0.3589** (n=457); raw counts {'discomfort': 65, 'pain': 15, 'hungry': 333, 'overstimulated': 1, 'tired': 43}. On the 92-clip test split: accuracy **0.8152**, balanced accuracy **0.5848**, macro-F1 **0.4227** (n=92). Best numbers of the set, but the model has seen these files.

| true \ pred | belly_pain | burping | discomfort | hungry | tired | other(overstimulated) |
|---|---|---|---|---|---|---|
| **belly_pain** | 7 | 0 | 4 | 4 | 0 | 1 |
| **burping** | 1 | 0 | 4 | 1 | 2 | 0 |
| **discomfort** | 1 | 0 | 19 | 2 | 5 | 0 |
| **hungry** | 6 | 0 | 31 | 322 | 23 | 0 |
| **tired** | 0 | 0 | 7 | 4 | 13 | 0 |
| **other(overstimulated)** | 0 | 0 | 0 | 0 | 0 | 0 |

- **Inference latency:** 250.7 ms median API round-trip per 7 s clip (noise reduction + 133 features + XGBoost, CPU, other jobs running)
- **Code quality / reusability:** 3/5 - Well-structured service layout (routers/services/config), Dockerfile, docs, retraining-from-feedback and SSE streaming; but the entry point is broken, routes are duplicated three times in `classification.py`, and dataset provenance is a pile of Kaggle sets.
- **Verdict: BORROW** - Take the FastAPI service layout, the SSE streaming endpoint and the 133-feature/noise-reduction audio service as a reference; do not trust the shipped model or its metrics.

## 3. giulbia/baby_cry_detection

- **Stars:** 287  **Last commit:** 2019-08-04 (repo pushed 2023-08-27)  **Licence:** 'new BSD' in setup.py, no LICENSE file
- **What it does:** Cry **detection** (cry vs silence / noise / baby-laugh), 4 ESC-50 classes; the 5 s window + majority vote over a 9 s recording is the deployment idea
- **Framework:** scikit-learn SVM (RBF, GridSearchCV) on 18 averaged librosa features (ZCR, RMS, 13 MFCC, centroid, rolloff, bandwidth)
- **Installs:** Yes, unmodified on Python 3.12 / librosa 1.0.1 / scikit-learn 1.6.1 (only pin needed: sklearn 1.6.1 because Smart App Control blocks sklearn 1.10's unsigned .pyd). Ships 432 ESC-50 training clips (ogg+wav).
- **Runs:** Yes: `train_set.py` (84 s feature extraction) and `train_model.py` (38 s grid search) ran as-is.
- **Pretrained weights:** No pretrained model in the repo (README says so); I trained it with its own pipeline.
- **Evaluation:** Own 4-class ESC-50 split (25 %): acc 0.963 (its own GridSearch result, 4 classes). As a detector on 40 donateacry cries (8 per class) + 50 synthetic negatives (white/pink/brown noise, vibrato tones, chords, Windows-TTS speech): precision 0.0, recall **0.0**, F1 0.0 - every donateacry cry was labelled 'Noise'. Cause: donateacry is 8 kHz and the absolute spectral centroid/rolloff/bandwidth features are sample-rate dependent (the model's own ESC-50 cries also flip to 'Noise' once band-limited to 8 kHz). Retraining the identical pipeline at 8 kHz (my script): own split acc 0.935; detector precision 0.8696, recall **0.5**, F1 0.6349, confusion [[47 TN, 3 FP],[20 FN, 20 TP]]. Cross-corpus transfer is poor either way.

Detector, rows=true [not-cry, cry], cols=pred: original 44.1 kHz model `[[50, 0], [40, 0]]`; retrained @8 kHz `[[47, 3], [20, 20]]`

- **Inference latency:** 112.0 ms per 5 s clip (features + SVM, CPU) at 44.1 kHz; 46.8 ms incl. file load at 8 kHz
- **Code quality / reusability:** 3/5 - Small, readable, packaged, has tests folder; 2017-era code (py2.7 egg path in rpi script), hard-coded relative output folders, 18 hand features only.
- **Verdict: DROP** - Solid teaching example but the detector does not transfer to 8 kHz phone recordings and has no reason classes. Only the 5 s window + majority vote idea is worth copying.

## 4. echoCodeScript/Infant-Cry-Classification-ML-Model

- **Stars:** 29  **Last commit:** 2023-05-12  **Licence:** none
- **What it does:** Reason classification, 5 donateacry classes (belly_pain, burping, discomfort, hungry, tired)
- **Framework:** scikit-learn / XGBoost on 193 averaged librosa features (40 MFCC + 12 chroma + 128 mel + 7 contrast + 6 tonnetz) at 16 kHz; one Jupyter notebook
- **Installs:** Yes (notebook only; no module, no requirements). Feature code copied verbatim into my script; librosa 1.0 returns 8 contrast bands so the vector is 194-d.
- **Runs:** Yes - its exact feature extractor and the five classifiers from the notebook, on the real corpus with a stratified 80/20 split (seed 42) and 5-fold CV.
- **Pretrained weights:** No.
- **Evaluation:** The notebook's 99.8 % came from a ~2 000-file augmented copy of the corpus that was split **after** augmentation (its test set has 103 belly_pain clips; the corpus has 16). On the real 457 clips:

| model | holdout acc | holdout bal-acc | holdout macro-F1 | CV acc | CV bal-acc | CV macro-F1 |
|---|---|---|---|---|---|---|
| KNN(k=4) | 0.8152 | 0.2589 | 0.2594 | 0.8118 | 0.2421 | 0.2326 |
| SVM-linear(C=1) | 0.6087 | 0.311 | 0.227 | 0.6718 | 0.3189 | 0.2833 |
| RandomForest(100) | 0.8261 | 0.1974 | 0.181 | 0.8359 | 0.2069 | 0.1959 |
| XGBoost(default) | 0.8587 | 0.3707 | 0.3758 | 0.8337 | 0.2441 | 0.2606 |
| RF(100,class_weight=balanced) | 0.8261 | 0.1974 | 0.181 | 0.8359 | 0.2 | 0.1821 |
| SVM-rbf scaled balanced | 0.6087 | 0.4232 | 0.2891 | 0.5996 | 0.3687 | 0.2946 |
| always 'hungry' | 0.837 | 0.2 | 0.1822 | | | |

RandomForest (the notebook's headline model) predicts 'hungry' for essentially everything; XGBoost is the best of the set at macro-F1 0.38 on the holdout but only 0.26 in CV.

XGBoost, 80/20 holdout:

| true \ pred | belly_pain | burping | discomfort | hungry | tired |
|---|---|---|---|---|---|
| **belly_pain** | 2 | 0 | 0 | 1 | 0 |
| **burping** | 0 | 0 | 0 | 2 | 0 |
| **discomfort** | 0 | 0 | 1 | 4 | 0 |
| **hungry** | 0 | 0 | 1 | 76 | 0 |
| **tired** | 1 | 0 | 0 | 4 | 0 |

- **Inference latency:** 322.6 ms feature extraction per 7 s clip (tonnetz dominates) + <1 ms classifier
- **Code quality / reusability:** 1/5 - Single notebook, Windows path hard-coded, no module, no licence, leaked evaluation.
- **Verdict: DROP** - Hand-crafted mean features barely beat the majority baseline on this corpus; nothing reusable beyond librosa calls.

## 5. nghiemmmm/Infant-Cry-Classification

- **Stars:** 1  **Last commit:** 2026-08-10  **Licence:** none (fork of MIT-licensed YuanGongND/ast without the licence file)
- **What it does:** Reason classification, 9 donateacry tags (bp, bu, ch, dc, dk, hu, lo, sc, ti)
- **Framework:** Audio Spectrogram Transformer (DeiT-base-384 backbone, 87 M params), 128-bin kaldi fbank, 704 frames; PyTorch + timm; focal loss, mixup, SpecAugment, balanced sampler
- **Installs:** Not as published: pins `timm==0.4.5` (incompatible with torch 2.x), `inference.py` hard-codes a Colab Drive path for the AudioSet checkpoint, and no requirements versions. I ran it with timm 1.0 plus a 3-line shim (version string, `vit_deit_*` -> `deit_*` names, `strict_img_size=False`), building the model without pretrained init because the fine-tuned state dict is complete.
- **Runs:** Yes after the shim; all state-dict keys matched.
- **Pretrained weights:** Not in the repo; `best_audio_model.pth` (350 MB) is a personal Google Drive link in the README. Downloaded with gdown and loaded with `weights_only=True`. Its train list is 315 donateacry files (incl. augmented copies) and its eval list 79 donateacry files, so most of our corpus is its training data.
- **Evaluation:** On the fixed 92-clip test split: accuracy **0.1957**, balanced accuracy **0.223**, macro-F1 **0.1479** (n=92); raw 9-class counts {'dk': 52, 'hu': 17, 'dc': 11, 'lo': 6, 'ti': 3, 'bp': 2, 'ch': 1}. Clips in its own train list: 12 (accuracy **0.5833**, balanced accuracy **0.65**, macro-F1 **0.3854** (n=12)); clips not in its train list: 80 (accuracy **0.1375**, balanced accuracy **0.0306**, macro-F1 **0.032** (n=80)).

| true \ pred | belly_pain | burping | discomfort | hungry | tired | other(dont_know) | other(lonely) | other(scared) |
|---|---|---|---|---|---|---|---|---|
| **belly_pain** | 1 | 0 | 0 | 1 | 0 | 1 | 0 | 0 |
| **burping** | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 |
| **discomfort** | 0 | 0 | 2 | 0 | 0 | 3 | 0 | 0 |
| **hungry** | 1 | 0 | 10 | 14 | 2 | 44 | 6 | 0 |
| **tired** | 0 | 0 | 0 | 1 | 1 | 3 | 0 | 0 |
| **other(dont_know)** | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **other(lonely)** | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **other(scared)** | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

- **Inference latency:** 5312.1 ms per 7 s clip on CPU (measured with other jobs running; AST-base is far too heavy for CPU serving)
- **Code quality / reusability:** 2/5 - Thin fork of the official AST repo with Vietnamese README and Colab notebooks; training recipe is sound (focal loss, balancing) but nothing is reproducible without the author's Drive files.
- **Verdict: DROP** - No licence, 350 MB personal-Drive weights, several seconds per clip on CPU, and evaluation inflated by training on the same corpus. If a transformer is ever wanted, start from the upstream AST repo or an HF AST checkpoint instead.

## 6. Chiranth-Janardhan-moger/The-Silent-Cry-Decoder

- **Stars:** 1  **Last commit:** 2026-08-19  **Licence:** MIT (badge says ODbL)
- **What it does:** Reason classification, 5 donateacry classes (hungry, belly_pain, tired, discomfort, burping)
- **Framework:** PyTorch 3-stream fusion: EfficientNet-B0 on 224x224 mel image + BiLSTM-attention on 125-d MFCC/delta features + frozen Whisper-small encoder (HF transformers); FastAPI + PWA frontend
- **Installs:** Code imports cleanly in principle (torch, torchvision, transformers, librosa) but was not installed: no checkpoint is shipped and training would download `openai/whisper-small` (~1 GB) and run EfficientNet + Whisper on 457 clips, well past the 15-min CPU budget.
- **Runs:** Not run (no weights; `inference.py` warns it will use uninitialised weights if `checkpoints/best_model.pth` is missing).
- **Pretrained weights:** No.
- **Evaluation:** None.

- **Inference latency:** n/a (Whisper-small encoder alone is ~1 s per clip on CPU)
- **Code quality / reusability:** 3/5 - Tidy, documented, config-driven source tree; README links point at the author's local disk (`file:///D:/...`); includes 'placement interview' study notes, so it is a portfolio project.
- **Verdict: DROP** - Interesting fusion idea (Whisper embeddings as a third stream) but unverified, heavy, and without weights. Could be re-read if we ever try SSL embeddings.

## 7. martha92/babycry

- **Stars:** 35  **Last commit:** 2023-12-05  **Licence:** none
- **What it does:** Reason classification, 9 donateacry tags (hu, bu, bp, dc, ti, lo, ch, sc, dk); README says '8 categories'
- **Framework:** Keras 2.2.4 CRNN (Conv2D-BN-pool -> LSTM-128 -> TimeDistributed dense), frame-wise softmax, majority over 381 frames; 2-channel 40-band log-mel at 44.1 kHz
- **Installs:** Partly. Scripts are Colab/laptop-specific (hard-coded /home and /Users paths, missing `utils` module and `keras_self_attention`, .npz features not shipped, `evaluation_folder` lists are 1-10 lines). Nothing in the repo can be run end-to-end.
- **Runs:** Only the shipped `.h5` could be exercised: it does not load in Keras 3; it loads with legacy `tf_keras` 2.17 (TensorFlow-CPU 2.17.1 - the only TF version Smart App Control let run). I rebuilt the log-mel front end from `loadAudio_features_norm.py` (per-file normalisation is not in the repo, z-score assumed, mono duplicated to 2 channels).
- **Pretrained weights:** Yes: `Work_in_progress/best_accuracy/babycry_model_wip3_model.h5` (11 MB, Keras 2.2.4). Trained on donateacry itself.
- **Evaluation:** On all 457 donateacry clips (which are its training data, so this should be an upper bound): accuracy **0.1094**, balanced accuracy **0.1456**, macro-F1 **0.0566** (n=457). Raw 9-class prediction counts: {'dc': 160, 'dk': 126, 'bp': 36, 'lo': 67, 'hu': 45, 'ti': 12, 'bu': 5, 'sc': 6}. Scoring near chance on its own training data means my reconstructed front end does not match the author's unpublished normalisation/feature dump; the number says the model is unreproducible, not how good it was.

| true \ pred | belly_pain | burping | discomfort | hungry | tired | other(lonely) | other(scared) | other(dont_know) |
|---|---|---|---|---|---|---|---|---|
| **belly_pain** | 3 | 0 | 6 | 0 | 0 | 2 | 0 | 5 |
| **burping** | 1 | 0 | 2 | 2 | 0 | 2 | 0 | 1 |
| **discomfort** | 0 | 0 | 11 | 3 | 0 | 5 | 0 | 8 |
| **hungry** | 29 | 5 | 135 | 35 | 11 | 56 | 5 | 106 |
| **tired** | 3 | 0 | 6 | 5 | 1 | 2 | 1 | 6 |
| **other(lonely)** | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **other(scared)** | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **other(dont_know)** | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

- **Inference latency:** 2709.4 ms per clip (CPU, incl. librosa load at 44.1 kHz)
- **Code quality / reusability:** 1/5 - Course project dump: 2.5 GB of audio in git, work-in-progress folders, hard-coded paths, missing modules, no licence, no requirements.
- **Verdict: DROP** - Un-runnable as published and no licence; the CRNN-with-attention idea is generic and better implemented elsewhere (InfantCry).

## 8. kartik-samnotra/EmbedAug-Classification

- **Stars:** 2  **Last commit:** 2025-08-01  **Licence:** none
- **What it does:** Different task: Baby Chillanto 5 classes (asphyxia, deaf, hunger, normal, pain) - pathology, not needs
- **Framework:** PyTorch 2-conv CNN with an 'EmbedAug' feature-masking layer; torchaudio MelSpectrogram (64 mels, assumed 16 kHz, first 64 frames, raw power)
- **Installs:** Yes (torch + torchaudio; no requirements file). Uses `torchaudio.load`, which in torchaudio 2.9 needs torchcodec - I loaded with soundfile instead. Repo does not resample, so 8 kHz input is silently mis-scaled.
- **Runs:** Yes: checkpoint zero-shot and a 25-epoch retrain of its CNN on donateacry.
- **Pretrained weights:** Yes: `outputs/best_model.pth` (8 MB, Baby Chillanto).
- **Evaluation:** Zero-shot Chillanto labels on donateacry: {'normal': 436, 'hunger': 16, 'pain': 4, 'deaf': 1} (by true label: {'belly_pain': {'normal': 15, 'hunger': 1}, 'burping': {'normal': 8}, 'discomfort': {'normal': 25, 'hunger': 2}, 'hungry': {'normal': 365, 'pain': 4, 'hunger': 12, 'deaf': 1}, 'tired': {'normal': 23, 'hunger': 1}}). Retrained on donateacry, 92-clip test split: accuracy **0.7283**, balanced accuracy **0.2488**, macro-F1 **0.2293** (n=92) (train 584 s).

| true \ pred | belly_pain | burping | discomfort | hungry | tired |
|---|---|---|---|---|---|
| **belly_pain** | 0 | 0 | 0 | 3 | 0 |
| **burping** | 0 | 0 | 0 | 2 | 0 |
| **discomfort** | 0 | 0 | 2 | 3 | 0 |
| **hungry** | 2 | 3 | 6 | 65 | 1 |
| **tired** | 0 | 0 | 0 | 5 | 0 |

- **Inference latency:** 5.35 ms per clip (model only, batched)
- **Code quality / reusability:** 2/5 - Small and readable, but no resampling, raw (non-log) mel, hard crop to ~2 s, no licence.
- **Verdict: DROP** - Wrong task (pathology dataset), weak preprocessing; the EmbedAug trick is a 10-line regulariser that can be re-implemented if wanted.

## 9. SrijanShovit/CrySense

- **Stars:** 23  **Last commit:** 2023-12-28  **Licence:** none
- **What it does:** Reason classification, 5 donateacry classes (the repo contains the same 457-clip corpus plus one augmented copy)
- **Framework:** Kaggle notebooks: mel-spectrogram PNG -> Keras CNN / DenseNet121 / ResNet50 / EfficientNet (TensorFlow)
- **Installs:** Notebooks only; no module, no requirements, no weights. Broken feature-extraction CLI (`args.file` vs `--file_path`, `hasattr(locals(), ...)`).
- **Runs:** Not as published. I reproduced the CNN notebook recipe (Resizing 64x64 -> Normalization -> Conv64 -> Conv128 -> pool -> Dense) on log-mel arrays with a stratified split and class weights (its own notebook output shows every class predicted 'hungry'; its READMEs' 84-86 % 'accuracy' is the hungry share of the data).
- **Pretrained weights:** No.
- **Evaluation:** My reproduction, 92-clip test split: accuracy **0.8261**, balanced accuracy **0.1974**, macro-F1 **0.181** (n=92) (train 360 s CPU).

| true \ pred | belly_pain | burping | discomfort | hungry | tired |
|---|---|---|---|---|---|
| **belly_pain** | 0 | 0 | 0 | 3 | 0 |
| **burping** | 0 | 0 | 0 | 2 | 0 |
| **discomfort** | 0 | 0 | 0 | 5 | 0 |
| **hungry** | 0 | 1 | 0 | 76 | 0 |
| **tired** | 0 | 0 | 0 | 5 | 0 |

- **Inference latency:** 19.59 ms per clip (model only)
- **Code quality / reusability:** 1/5 - Open-source-program contribution repo: EDA notebooks, four near-identical image-classifier notebooks, templated READMEs, duplicated dataset in git.
- **Verdict: DROP** - Nothing to reuse; the image-CNN-on-spectrogram-PNG approach collapses to the majority class on this data.
