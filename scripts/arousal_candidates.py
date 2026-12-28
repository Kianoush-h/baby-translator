"""Round 2 arousal candidates (#29): fixed in advance, scaled on EnesBabyCries1, scored once on Fauchon.

Stages, each cached under --out so a rerun is cheap:
  sample   426 three-second cry windows, 2 bouts per EnesBabyCries1 baby, with the
           roughness measures and the CLAP embedding of each; gives the 10th and
           90th percentiles that scale every component (roughness.SCALE)
  fauchon  CLAP embedding (whole clip) and roughness measures of the 80 stimuli
  report   every single component and the pre-specified combinations: AUC pain
           vs bath with a bootstrap interval over babies, within-baby wins,
           Spearman against the listeners; split halves by baby parity; a
           leave-one-baby-out logistic head on the embeddings as the ceiling
           of what the embedding carries (fit on Fauchon, so never shipped)

The shipped pipeline numbers come from scripts/eval_stress.py; this script is
the study behind the choice of components, docs/STRESS.md has its table.

Usage:
  python -X utf8 scripts/arousal_candidates.py --out data/eval/arousal
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
from collections import defaultdict
from math import gcd
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
os.environ.setdefault("BT_THREADS", "2")
from babytranslator import roughness  # noqa: E402
from babytranslator.detectors import AROUSAL_PAIRS, LEVELS, ClapDetector, CLAP_SR  # noqa: E402
from babytranslator.features import extract  # noqa: E402

LAB = Path(os.environ.get("BABY_LAB", "C:/Users/ASUS/Desktop/baby-lab"))
ENES = LAB / "data" / "osf_EnesBabyCries1" / "bouts"
FAUCHON = LAB / "data" / "zenodo_Fauchon_BabyCriesPain" / "extracted" / "Fauchon_BabyCriesIRMpain"
MANIFEST = Path(__file__).resolve().parents[1] / "data" / "manifests" / "enes_bouts.csv"
SR = 16000
COMBINATIONS = {
    "A six components (shipped)": ["rough_prompt", "distress_prompt", "entropy", "am", "spread", "voiced_rough"],
    "B prompt pairs only": ["rough_prompt", "distress_prompt"],
    "C acoustic only": ["entropy", "am", "spread", "voiced_rough"],
    "D pairs, entropy, am": ["rough_prompt", "distress_prompt", "entropy", "am"],
    "E round 1 arousal (ladder and acoustic)": ["model_ladder", "acoustic_r1"],
    "F round 1 arousal plus the new four": ["model_ladder", "acoustic_r1", "rough_prompt", "distress_prompt", "entropy", "am"],
}


def read(path: Path, sr_out: int) -> np.ndarray:
    import soundfile as sf
    from scipy.signal import resample_poly

    audio, sr = sf.read(path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != sr_out:
        g = gcd(sr_out, sr)
        audio = resample_poly(audio, sr_out // g, sr // g).astype(np.float32)
    return audio


def pair_prob(det: ClapDetector, X: np.ndarray, pair: tuple[str, str]) -> np.ndarray:
    T = det.text_embeddings(pair).detach().numpy()
    Xn = X / np.linalg.norm(X, axis=1, keepdims=True)
    logits = Xn @ T.T * float(det.weights.model.logit_scale_a.exp().detach())
    return 1.0 / (1.0 + np.exp(-(logits[:, 1] - logits[:, 0])))


def ladder(det: ClapDetector, X: np.ndarray) -> np.ndarray:
    """Expected level of the shipped fuss / cry / scream prompts, two-way over the cry prompts only."""
    prompts = tuple(p for _, ps in LEVELS for p in ps)
    T = det.text_embeddings(prompts).detach().numpy()
    Xn = X / np.linalg.norm(X, axis=1, keepdims=True)
    logits = Xn @ T.T * float(det.weights.model.logit_scale_a.exp().detach())
    probs = np.exp(logits - logits.max(1, keepdims=True))
    probs /= probs.sum(1, keepdims=True)
    out = np.zeros(len(X))
    i = 0
    for w, ps in LEVELS:
        out += w * probs[:, i : i + len(ps)].sum(1)
        i += len(ps)
    return out


def stage_sample(out: Path, det: ClapDetector) -> list[dict]:
    path = out / "enes_sample.json"
    if path.exists() and (out / "enes_sample_clap.npz").exists():
        return json.loads(path.read_text(encoding="utf-8"))
    rng = random.Random(0)
    by_baby: dict[str, list[dict]] = defaultdict(list)
    with open(MANIFEST, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            by_baby[r["baby"]].append(r)
    rows, embs = [], []
    for baby, bouts in sorted(by_baby.items()):
        rng.shuffle(bouts)
        for r in bouts[:2]:
            audio = read(ENES / r["file"], SR)
            audio48 = read(ENES / r["file"], CLAP_SR)
            kept = 0
            for s in range(0, len(audio) - 3 * SR + 1, 6 * SR):
                w = audio[s : s + 3 * SR]
                f = extract(w, SR)
                if f.rms_db < -40 or f.voiced_ratio < 0.2:
                    continue
                m = roughness.measure(w, SR)
                d = {"file": r["file"], "baby": baby, "split": r["split"], "cause": r["cause"], "start": s / SR, "end": s / SR + 3,
                     "rms_db": round(f.rms_db, 1), "f0_hz": round(f.f0_hz), "voiced_ratio": round(f.voiced_ratio, 3)}
                d.update({k: round(v, 4) for k, v in m.as_dict().items()})
                d["am"] = round(roughness.am_roughness(w, SR), 4)
                rows.append(d)
                embs.append(det.weights.embed(audio48[s * 3 : s * 3 + 3 * CLAP_SR]))
                kept += 1
                if kept >= 15:
                    break
        print("sample", baby, len(rows), flush=True)
    path.write_text(json.dumps(rows, indent=0), encoding="utf-8")
    np.savez(out / "enes_sample_clap.npz", x=np.array(embs))
    return rows


def stage_fauchon(out: Path, det: ClapDetector) -> list[dict]:
    path = out / "fauchon_candidates.json"
    if path.exists() and (out / "fauchon_clap.npz").exists():
        return json.loads(path.read_text(encoding="utf-8"))
    recs, embs = [], []
    for p in sorted((FAUCHON / "BabyCries").glob("*.wav")):
        parts = p.stem.split("_")
        if parts[-1] not in ("360", "500"):
            continue
        audio = read(p, SR)
        m = roughness.measure(audio, SR)
        d = {"file": p.name, "baby": int(parts[0]), "context": "vaccine" if "P" in parts[1:-2] else "bath", "pitch_hz": int(parts[-1])}
        d.update(m.as_dict())
        d["am"] = roughness.am_roughness(audio, SR)
        # the round 1 acoustic ingredients, from 1 s windows as the pipeline sees them
        f0s, voiced = [], []
        for i in range(0, len(audio) - SR + 1, SR):
            f = extract(audio[i : i + SR], SR)
            if f.f0_hz > 0:
                f0s.append(f.f0_hz)
            voiced.append(f.voiced_ratio)
        f0 = np.array(f0s) if f0s else np.array([0.0])
        d["spread"] = min(1.0, float(np.percentile(f0, 75) - np.percentile(f0, 25)) / 250.0) if len(f0) > 1 else 0.0
        d["voiced_rough"] = min(1.0, max(0.0, 1.0 - float(np.mean(voiced)) / 0.7))
        d["pitch"] = min(1.0, max(0.0, (float(np.median(f0)) - 300.0) / 400.0))
        recs.append(d)
        embs.append(det.weights.embed(read(p, CLAP_SR)[: CLAP_SR * 10]))
        print("fauchon", p.name, flush=True)
    path.write_text(json.dumps(recs, indent=1), encoding="utf-8")
    np.savez(out / "fauchon_clap.npz", whole=np.array(embs))
    return recs


def listeners() -> tuple[dict, dict]:
    by: dict[tuple, list[float]] = defaultdict(list)
    refs: dict[tuple, dict[str, float]] = {}
    with open(FAUCHON / "OpenData" / "behavioral_data.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            key = (int(r["baby_id"]), r["cry_context"], int(r["pitch"]))
            refs[key] = {"F0CV": float(r["F0CV"]), "harm": float(r["harm"]), "PC1": float(r["PC1"])}
            if r["rating"] not in ("", "NA"):
                by[key].append(float(r["rating"]))
    return {k: float(np.mean(v)) for k, v in by.items()}, refs


def stage_report(out: Path, det: ClapDetector, sample: list[dict], recs: list[dict]) -> None:
    from scipy.stats import spearmanr
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score

    ex = np.load(out / "enes_sample_clap.npz")["x"]
    X = np.load(out / "fauchon_clap.npz")["whole"]
    rate, refs = listeners()
    y = np.array([r["context"] == "vaccine" for r in recs])
    babies = np.array([r["baby"] for r in recs])
    pitch = np.array([r["pitch_hz"] for r in recs])
    L = np.array([rate[(r["baby"], r["context"], r["pitch_hz"])] for r in recs])
    rng = np.random.default_rng(0)

    # scale from the Enes sample; the shipped values in roughness.SCALE are these, rounded
    enes = {"entropy": np.array([r["entropy"] for r in sample]), "am": np.array([r["am"] for r in sample])}
    for name, pair in AROUSAL_PAIRS.items():
        enes[name] = pair_prob(det, ex, pair)
    scale = {k: tuple(np.percentile(v, [10, 90])) for k, v in enes.items()}
    print("Enes sample percentiles (10th, 90th):", {k: tuple(round(float(x), 3) for x in v) for k, v in scale.items()})
    print("shipped roughness.SCALE:", roughness.SCALE)

    def u(name, v):
        lo, hi = scale[name]
        return np.clip((v - lo) / (hi - lo), 0, 1)

    comp = {
        "rough_prompt": u("rough_prompt", pair_prob(det, X, AROUSAL_PAIRS["rough_prompt"])),
        "distress_prompt": u("distress_prompt", pair_prob(det, X, AROUSAL_PAIRS["distress_prompt"])),
        "entropy": u("entropy", np.array([r["entropy"] for r in recs])),
        "am": u("am", np.array([r["am"] for r in recs])),
        "spread": np.array([r["spread"] for r in recs]),
        "voiced_rough": np.array([r["voiced_rough"] for r in recs]),
        "model_ladder": ladder(det, X),
        "neg_hnr": -np.array([r["hnr_db"] for r in recs]),
        "flatness": np.array([r["flatness"] for r in recs]),
        "jitter": np.array([r["jitter"] for r in recs]),
        "shimmer": np.array([r["shimmer"] for r in recs]),
    }
    # round 1 acoustic arousal, as it was weighted, without loudness and bursts (level-normalised 6 s clips: both 0 here)
    comp["acoustic_r1"] = 0.3 * np.array([r["pitch"] for r in recs]) + 0.15 * comp["spread"] + 0.2 * comp["voiced_rough"]
    for name, key in (("ref F0CV", "F0CV"), ("ref harmonicity", "harm"), ("ref roughness PC1", "PC1")):
        comp[name] = np.array([refs[(r["baby"], r["context"], r["pitch_hz"])][key] for r in recs])
    comp["listeners"] = L

    def report(name, v, mask=None):
        m = np.ones(len(v), bool) if mask is None else mask
        wins = total = 0
        for i in np.where(y & m)[0]:
            j = np.where((babies == babies[i]) & (pitch == pitch[i]) & ~y)[0][0]
            wins += v[i] > v[j]
            total += 1
        ub = np.unique(babies[m])
        aucs = []
        for _ in range(1000):
            draw = rng.choice(ub, size=len(ub), replace=True)
            idx = np.concatenate([np.where(babies == b)[0] for b in draw])
            aucs.append(roc_auc_score(y[idx], v[idx]))
        rho = spearmanr(v[m], L[m]).statistic
        print(f"{name:44s} {v[~y & m].mean():7.3f} {v[y & m].mean():7.3f} {roc_auc_score(y[m], v[m]):.3f} "
              f"[{np.percentile(aucs, 2.5):.2f}-{np.percentile(aucs, 97.5):.2f}] {wins:3d}/{total:<3d} {rho:6.3f}")

    print(f"\n{'number':44s} {'bath':>7s} {'pain':>7s} {'AUC':>5s} {'95%':>11s} {'within':>7s} {'rho':>6s}")
    for k, v in comp.items():
        report(k, v)
    print("-- pre-specified combinations, equal weight")
    for name, keys in COMBINATIONS.items():
        report(name, np.mean([comp[k] for k in keys], axis=0))
    print("-- split halves by baby parity")
    for name, keys in COMBINATIONS.items():
        for half, mask in (("even", babies % 2 == 0), ("odd", babies % 2 == 1)):
            report(f"{name} [{half}]", np.mean([comp[k] for k in keys], axis=0), mask)
    print("-- leave-one-baby-out logistic head on the CLAP embedding (fit on Fauchon: a ceiling, never shipped)")
    Xn = X / np.linalg.norm(X, axis=1, keepdims=True)
    for C in (0.1, 1.0, 10.0):
        pred = np.zeros(len(X))
        for b in np.unique(babies):
            tr = babies != b
            pred[~tr] = LogisticRegression(C=C, max_iter=2000).fit(Xn[tr], y[tr]).decision_function(Xn[~tr])
        report(f"LOBO logistic C={C}", pred)
    print("-- convergent validity on the Enes sample (Spearman)")
    names = list(enes)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            print(f"  {a} ~ {b}: {spearmanr(enes[a], enes[b]).statistic:.2f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/eval/arousal")
    ap.add_argument("--stage", choices=("sample", "fauchon", "report", "all"), default="all")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    det = ClapDetector()
    det.load()
    sample = stage_sample(out, det) if args.stage in ("sample", "all", "report") else None
    recs = stage_fauchon(out, det) if args.stage in ("fauchon", "all", "report") else None
    if args.stage in ("report", "all"):
        stage_report(out, det, sample, recs)


if __name__ == "__main__":
    main()
