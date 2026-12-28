"""Detector regression on fixed clips, fed the way the app feeds audio (1 s windows).

The nine ESC-10 excerpts in tests/fixtures ship with the repository; the
hoyyu1 speech, cat and silence clips live in the lab folder and are skipped
when it is absent. Expected numbers come from research/detection-eval.md.
The cry fixtures are also heard band-limited to 4 kHz, the way an 8 kHz phone
recording arrives, because that is what the shipped head was built for.
"""

import os
from pathlib import Path

import numpy as np
import pytest

from babytranslator.detectors import ClapDetector, THRESHOLD, load_head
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
    assert len([n for n in names if n.startswith("not_")]) == 5
    assert sum(p.stat().st_size for p in FIXTURES.glob("*.wav")) < 1_000_000


def band_limited(audio: np.ndarray, rate: int = 8000) -> np.ndarray:
    """16 kHz audio heard through a `rate` Hz recording: nothing above rate / 2 survives."""
    from scipy.signal import resample_poly

    down = resample_poly(audio, rate // 1000, SR // 1000)
    return resample_poly(down, SR // 1000, rate // 1000).astype(np.float32)[: len(audio)]


def detector_threshold() -> float:
    """The shipped head's threshold when one ships, else the zero-shot one."""
    head = load_head()
    return head[1] if head else THRESHOLD


def test_threshold_is_the_evaluated_one():
    assert ClapDetector().threshold == detector_threshold()
    assert Pipeline(detector=ClapDetector(), sr=SR).cry_threshold == detector_threshold()


def test_shipped_head_metrics_meet_the_ship_rule():
    """When a head is present and in use, the metrics stored next to it say it passed every condition."""
    import json
    from babytranslator.detectors import HEAD_PATH

    if load_head() is None:
        pytest.skip("no shipped head")
    info = json.loads(HEAD_PATH.with_name("metrics.json").read_text(encoding="utf-8"))
    rule, ev = info["ship_rule"], info["evaluation"]
    assert info["ships"] is True
    assert ev["donateacry"]["recall"] >= rule["donateacry_recall_min"]
    assert ev["hoyyu1_fp_max"] <= rule["hoyyu1_fp_max"]
    assert ev["esc50"]["false_positive_rate"] <= rule["esc50_fp_max"]
    assert info["threshold"] == pytest.approx(ClapDetector().threshold)


def test_every_cry_fixture_is_detected(fixture_probs):
    t = detector_threshold()
    misses = {n: round(p, 3) for n, p in fixture_probs.items() if n.startswith("cry_") and p < t}
    assert not misses, misses


def test_every_cry_fixture_is_detected_band_limited_to_4_khz():
    t = detector_threshold()
    probs = {p.name: smoothed_probability(band_limited(load(p))) for p in sorted(FIXTURES.glob("cry_*.wav"))}
    misses = {n: round(p, 3) for n, p in probs.items() if p < t}
    assert not misses, misses


def test_no_household_fixture_is_detected(fixture_probs):
    t = detector_threshold()
    hits = {n: round(p, 3) for n, p in fixture_probs.items() if n.startswith("not_") and p >= t}
    assert not hits, hits


def test_no_household_fixture_is_detected_band_limited_to_4_khz():
    """A narrow band must not read as a cry by itself."""
    t = detector_threshold()
    probs = {p.name: smoothed_probability(band_limited(load(p))) for p in sorted(FIXTURES.glob("not_*.wav"))}
    hits = {n: round(p, 3) for n, p in probs.items() if p >= t}
    assert not hits, hits


@pytest.mark.skipif(not all((HOYYU / n).exists() for n in LAB_NEGATIVES), reason="hoyyu1 clips not on this machine")
def test_speech_cat_and_silence_stay_below_threshold():
    probs = {n: round(smoothed_probability(load(HOYYU / n)), 3) for n in LAB_NEGATIVES}
    assert all(p < detector_threshold() for p in probs.values()), probs
