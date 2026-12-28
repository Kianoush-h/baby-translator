# Baby Translator

A web app that listens to a baby and tells the parent what is probably going on:
what the baby needs, the mood, and how stressed the cry sounds.

Author: Kianoush Haratiannejadi

## Status

Working app, version 0.3. Three improvement rounds are merged, each reviewed by
four independent reviewers and approved by the owner; every number below is
measured on held-out data and reproducible by a script in `scripts/`.

| Round | What it delivered |
| --- | --- |
| 1 | CLAP cry detector, intensity and mood, parent context, personal reason model, cry log, alerts, CSV, reconnects, privacy page, origin and token guards |
| 2 | Detector head for quiet phone recordings, roughness-based intensity index, personal model with a measured learning curve, HTTPS and installable app for phones |
| 3 | Dashboard: Live, Today, Baby and Settings tabs, interactive charts, test sounds |

<p>
<img src="docs/screenshots/r3-final-live-phone.png" alt="Live tab on a phone" width="230">
<img src="docs/screenshots/r3-final-today-phone.png" alt="Today tab on a phone" width="230">
</p>
<p>
<img src="docs/screenshots/r3-final-today-laptop.png" alt="Today tab on a laptop" width="480">
</p>

## Measured limits

| Question | Result | Where |
| --- | --- | --- |
| Is a baby crying? | AUC 0.99 on household sounds; 87 percent of quiet 8 kHz phone recordings caught; 0.1 percent false alarms on 1,960 everyday sounds | `research/detection-eval.md` |
| How intense is the cry? | Pain versus no-pain AUC 0.75 on pain-rated cries; not a pain measure, labelled as intensity | `docs/STRESS.md` |
| What does the baby want? | At chance across babies from sound alone; about 41 percent after 20 of the parent's confirmations against 33 by chance | `research/reason-experiments.md`, `research/personal-model.md` |

## What it shows

| Output | Meaning | Source |
| --- | --- | --- |
| Crying? | Is a baby crying right now | Cry detector on 1 s audio windows |
| Need | Hungry, pain, tired, discomfort, burping | Cry reason classifier |
| Mood | Calm, fussy, distressed | Combination of detector and stress score |
| Cry intensity | 0 to 100 | Roughness of the cry (spectral entropy, amplitude modulation, voicing, pitch spread) and two CLAP prompt pairs over the last 30 s; see [docs/STRESS.md](docs/STRESS.md) |

Everything runs on the parent's own device or a server they control. Audio is
analysed live and is not stored unless the parent chooses to save a clip.
What the parent can do on the screen is listed in [docs/FEATURES.md](docs/FEATURES.md).

## Repository layout

| Folder | Content |
| --- | --- |
| `docs/` | Plan, decisions, architecture |
| `research/` | Findings on open-source repos, datasets and pretrained models |
| `app/` | The web app (backend and browser client) |
| `scripts/` | Evaluation and data tools |
| `data/` | Local datasets, kept out of git |

## How to run

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). From a fresh clone:

```bash
cd app/backend
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -r requirements.lock -e .
.venv/Scripts/python.exe run.py --check   # prints the health report, exit 0 when fine
.venv/Scripts/python.exe run.py           # then open http://127.0.0.1:8000
```

On macOS or Linux the interpreter is `.venv/bin/python`. `requirements.lock`
pins every dependency including torch (CPU), transformers, scikit-learn and
the `phone` extra (cryptography, qrcode);
`uv pip compile pyproject.toml --extra dev --extra models --extra phone -o requirements.lock`
regenerates it.

Press "Start listening", allow the microphone, and the four cards update once a
second. The default detector is the cheap acoustic heuristic; for the real one
start with `BT_DETECTOR=clap`, which downloads the CLAP weights (about 600 MB)
to the Hugging Face cache on first use. `/api/health` and `run.py --check` say
whether the detector is ready and, if not, why.

## On a phone

Phone browsers give a page the microphone only over https (or on localhost), so
the server has to speak TLS. `--https` issues a self-signed certificate for this
machine's network address on first use (kept in `data/tls`, reissued when the
address changes) and listens on every interface; the token is still required.

```bash
cd app/backend
BT_TOKEN=<long random string> .venv/Scripts/python.exe run.py --https
```

The terminal prints the URL to open, `https://<this machine>:8000/#token=<the string>`,
the same URL as a QR code to scan with the phone's camera, and the address of
the certificate. The page reads the token from the fragment and drops it from
the address bar. Without a token the server refuses to listen outside loopback;
without `--https` the phone can load the page but not the microphone. Plain
`--host 0.0.0.0` without TLS still works for a laptop on the network. The
`cryptography` and `qrcode` packages (the `phone` extra, in `requirements.lock`)
are needed for `--https`. Step-by-step first run: [docs/PHONE-TEST.md](docs/PHONE-TEST.md).

### Trusting the certificate

The certificate is self-signed, so the phone has to be told once to trust it.
Do this on the same Wi-Fi as the server; the certificate address is printed at
start (`https://<this machine>:8000/baby-translator.crt`). The QR code reads
inverted (light modules on a dark terminal); if the camera does not pick it up,
type the URL.

| Step | iPhone (iOS 17, 18) | Android (13, 14, stock Settings; Samsung names in brackets) |
| --- | --- | --- |
| 1. Get the file | Safari: open the certificate address. Tap Allow on "This website is trying to download a configuration profile", then Close | Chrome: open the certificate address; Chrome saves `baby-translator.crt` in Downloads (allow the download if asked) |
| 2. Install | Settings, then Profile Downloaded at the top (or General, VPN & Device Management), Baby Translator (home server), Install, passcode, Install, Install, Done | Settings, Security & privacy, More security settings [Other security settings], Encryption & credentials, Install a certificate [Install from device storage], CA certificate, Install anyway, unlock, pick `baby-translator.crt` from Downloads |
| 3. Trust | Settings, General, About, Certificate Trust Settings, switch on Baby Translator (home server) under "Enable full trust for root certificates", Continue | Nothing more. Android shows a standing notice "Network may be monitored" for any user certificate; it refers to this one |
| 4. Open | Scan the QR code with the Camera app, or type the URL with `#token=…`. The address bar shows the lock, no warning | Scan the QR code with the camera or Google Lens, or type the URL. Chrome trusts user certificates, so the lock shows |
| Without step 2 to 3 | Safari offers "Show Details, visit this website": the page loads, but the live connection (wss) may be refused by iOS; install the certificate if the page says it cannot reach the server | Chrome's warning page, Advanced, Proceed to the address (unsafe): the page and the live connection work; the address bar says Not secure |
| Address changed | The terminal says "new: the phone must trust it again"; remove the old profile (Settings, General, VPN & Device Management) and repeat | Remove the old one under Encryption & credentials, Trusted credentials, User, and repeat |

### Adding it to the home screen

Once the page opens without a warning, it can be installed; the installed app
opens full screen and remembers the token.

| Phone | Steps |
| --- | --- |
| iPhone | Safari, Share button, Add to Home Screen, Add. Must be Safari; other iOS browsers cannot install |
| Android | Chrome, the three-dot menu, Add to Home screen (or Install app), Install |

The service worker keeps only the page, scripts, styles and icons, so the app
opens even when the server is down and says so; results, the live stream and
audio are never cached.

What the phone receives is the certificate only (`/baby-translator.crt`, public);
the private key stays in `data/tls` on the server machine. See
[docs/PRIVACY.md](docs/PRIVACY.md) for what else is stored and how to delete it.

## Settings

Environment variables read by the server:

| Variable | Default | Meaning |
| --- | --- | --- |
| `BT_DETECTOR` | `heuristic` | `clap` for the CLAP zero-shot detector (needs the `models` extra and the cached weights) |
| `BT_DETECTOR_HEAD` | `models/detector/head.joblib` | The supervised detection head on top of CLAP; `off` keeps the zero-shot prompts only, a path points at another head |
| `BT_THREADS` | `2` | Torch CPU threads for inference; keep it at 2 on a shared machine |
| `HF_HOME` | Hugging Face default | Folder holding the cached `laion/clap-htsat-unfused` weights |
| `BT_TOKEN` | unset | Access token required on the WebSocket and the data endpoints; needed for a non-loopback `--host` |
| `BT_ALLOWED_HOSTS` | unset | Extra host names the server may be reached as (comma separated) |
| `BT_TLS_CERT` | set by `run.py --https` | Path of the certificate served at `/baby-translator.crt`; not meant to be set by hand |

The CLAP detector uses a small supervised head when `models/detector/head.joblib`
is present and its `metrics.json` says it passed the ship rule (donateacry recall
0.871 against 0.746 zero-shot, no new false alarms; [research/detection-eval.md](research/detection-eval.md)).
The head is not in git; a fresh clone runs zero-shot until it is rebuilt with the
commands at the end of the round-2 section of that file (`scripts/detector_round2.py`).

`scripts/ws_latency.py` streams real cry windows to a running server and prints
the end-to-end latency per window and how many windows were skipped;
`scripts/noise_bench.py` scores the detectors on speech, television and noise.
Results: [docs/ROBUSTNESS.md](docs/ROBUSTNESS.md).

## Tests

```bash
app/backend/.venv/Scripts/python.exe -m pytest tests -q
```

The CLAP tests run only when the weights are in the cache (`HF_HOME`).

## Credits

| Part | Source | Licence |
| --- | --- | --- |
| Cry detector | [CLAP](https://huggingface.co/laion/clap-htsat-unfused) by LAION | CC0 model weights, downloaded on first use |
| Charts | [Chart.js](https://www.chartjs.org/) 4.4 | MIT, vendored |
| Motion | [GSAP](https://gsap.com/) 3.12 | GSAP standard licence, vendored |
| Font | [Atkinson Hyperlegible](https://www.brailleinstitute.org/freefont/) | SIL Open Font Licence, self-hosted |
| Test sounds | ESC-50 excerpts, see `tests/fixtures/README.md` | CC BY 3.0 and CC0 |
| Research data | EnesBabyCries1, hoyyu1, FSD50K, Fauchon pain-rated cries, donateacry; see `research/datasets.md` | Per set, research use |
