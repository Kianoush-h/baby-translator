"""Detector regression on fixed clips, fed the way the app feeds audio (1 s windows).

The eight ESC-10 excerpts in tests/fixtures ship with the repository; the
hoyyu1 speech, cat and silence clips live in the lab folder and are skipped
when it is absent. Expected numbers come from research/detection-eval.md.
"""

import os
from pathlib import Path

import numpy as np
import pytest

from babytranslator.detectors import ClapDetector, THRESHOLD
from babytranslator.pipeline import Pipeline

SR = 16000
FIXTURES = Path(__file__).resolve().parent / "fixtures"
HOYYU = Path(os.environ.get("BABY_LAB", "C:/Users/ASUS/Desktop/baby-lab")) / "data" / "hf_hoyyu1_infant-cry-detection" / "extracted" / "negative"
HF_HOME = os.environ.get("HF_HOME", str(Path.home() / ".cache" / "huggingface"))
CACHED = any(Path(HF_HOME).rglob("models--laion--clap-htsat-unfused")) if Path(HF_HOME).exists() else False
LAB_NEGATIVES = ("vox_1.wav", "domestic_1.wav", "meow_1.wav", "silence_646.wav", "non_speech_1.wav")

pytestmark = pytest.mark.skipif(not CACHED, reason="CLAP weights not in the local cache")


def load(path: Path) -> np.ndarray:
    import soundfile as sf
    from scipy.signal import resample_poly

    audio, sr = sf.read(path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != SR:
        from math import gcd
        g = gcd(SR, sr)
        audio = resample_poly(audio, SR // g, sr // g).astype(np.float32)
    return audio


def smoothed_probability(audio: np.ndarray) -> float:
    """What the pipeline reports after hearing the clip second by second."""
    pipe = Pipeline(detector=ClapDetector(), sr=SR)
    for i in range(0, len(audio) - SR + 1, SR):
        result = pipe.analyse(audio[i : i + SR])
    return result.cry_prob


@pytest.fixture(scope="module")
def fixture_probs() -> dict[str, float]:
    return {p.name: smoothed_probability(load(p)) for p in sorted(FIXTURES.glob("*.wav"))}


def test_fixture_set_is_complete():
    names = sorted(p.name for p in FIXTURES.glob("*.wav"))
    assert len([n for n in names if n.startswith("cry_")]) == 4
    assert len([n for n in names if n.startswith("not_")]) == 4
    assert sum(p.stat().st_size for p in FIXTURES.glob("*.wav")) < 1_000_000


def test_threshold_is_the_evaluated_one():
    assert ClapDetector().threshold == THRESHOLD
    assert Pipeline(detector=ClapDetector(), sr=SR).cry_threshold == THRESHOLD


def test_every_cry_fixture_is_detected(fixture_probs):
    misses = {n: round(p, 3) for n, p in fixture_probs.items() if n.startswith("cry_") and p < THRESHOLD}
    assert not misses, misses


def test_no_household_fixture_is_detected(fixture_probs):
    hits = {n: round(p, 3) for n, p in fixture_probs.items() if n.startswith("not_") and p >= THRESHOLD}
    assert not hits, hits


@pytest.mark.skipif(not all((HOYYU / n).exists() for n in LAB_NEGATIVES), reason="hoyyu1 clips not on this machine")
def test_speech_cat_and_silence_stay_below_threshold():
    probs = {n: round(smoothed_probability(load(HOYYU / n)), 3) for n in LAB_NEGATIVES}
    assert all(p < THRESHOLD for p in probs.values()), probs
