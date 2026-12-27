# Open-source repositories

Tested locally on 27 December 2026 in isolated Python 3.12 environments, all
on the same 457-clip donateacry corpus with a fixed 92-clip test split. Full
report with per-repository details and confusion matrices:
[repos-full.md](repos-full.md).

Reference point: always answering "hungry" scores accuracy 0.84, balanced
accuracy 0.20, macro-F1 0.18. Any model below that line has learnt nothing.

## Ranked

| # | Repository | Stars | Licence | Runs | Best honest result | Latency | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | PaperClipss/InfantCry (CRNN, FastAPI, web and mobile client) | 3 | MIT | Model yes; backend needs Postgres and login | Fine-tuned 3 epochs: balanced accuracy 0.27, under-trained | 0.1 s | Keep as engineering base |
| 2 | AbrarAhmed111/mamtaai-ml (XGBoost on 133 features, FastAPI) | 7 | MIT | After a one-line fix | Balanced accuracy 0.58 but trained on donateacry itself | 0.25 s | Borrow service layout and feedback loop |
| 3 | giulbia/baby_cry_detection (SVM cry detector) | 287 | BSD | Yes | Retrained at 8 kHz: precision 0.87, recall 0.50 | 0.1 s | Drop, keep the windowing idea |
| 4 | echoCodeScript Infant-Cry-Classification-ML-Model | 29 | None | Notebook only | XGBoost balanced accuracy 0.37; the claimed 99.8 percent came from leakage | 0.3 s | Drop |
| 5 | nghiemmmm/Infant-Cry-Classification (AST, 9 classes) | 1 | None | With shims | Balanced accuracy 0.22; near zero on unseen clips | 5 s | Drop |
| 6 | Chiranth The-Silent-Cry-Decoder | 1 | MIT | No weights, needs training | Not measurable | | Drop |
| 7 | martha92/babycry (Keras 2 CRNN) | 35 | None | Not as published | Balanced accuracy 0.15 even on its own training data | 2.7 s | Drop |
| 8 | kartik-samnotra/EmbedAug (Chillanto CNN) | 2 | None | Yes | Retrained: balanced accuracy 0.25 | 5 ms | Drop |
| 9 | SrijanShovit/CrySense (spectrogram CNNs) | 23 | None | Notebooks only | Balanced accuracy 0.20, majority collapse | 20 ms | Drop |

## What this means

- No public repository classifies cry reasons out of the box. Every shipped
  model is either trained on the same corpus it is scored on or scores at
  chance on clips it has not seen.
- The 457-clip donateacry corpus is too small and too imbalanced to train or
  judge a reason model. The EnesBabyCries1 set from the dataset survey is the
  way forward.
- Cry detection is easier: even a small SVM reaches precision 0.87 once trained
  at the right sample rate.

## Kept

| Repository | What we take |
| --- | --- |
| InfantCry | CRNN model definition, FastAPI layout, web and mobile client structure, all MIT |
| mamtaai-ml | Streaming endpoint, noise-reduction and feature service, retrain-from-feedback loop |
| baby_cry_detection | 5 s window with majority vote as a cry gate |
