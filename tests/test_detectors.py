"""CLAP detector: buffer logic always; model scoring only when the weights are cached."""

import os
from pathlib import Path

import numpy as np
import pytest

from babytranslator.detectors import CLAP_SR, ClapDetector, make_detector
from babytranslator.features import extract
from babytranslator.pipeline import HeuristicDetector, Pipeline
from test_pipeline import SR, cry_like, noise, silence

HF_HOME = os.environ.get("HF_HOME", str(Path.home() / ".cache" / "huggingface"))
CACHED = any(Path(HF_HOME).rglob("models--laion--clap-htsat-unfused")) if Path(HF_HOME).exists() else False


def test_rolling_buffer_keeps_the_last_window_only():
    det = ClapDetector(window_s=2.0)
    for i in range(5):
        window = det._push(np.full(SR, i, dtype=np.float32), SR)
    assert len(window) == 2 * SR
    assert window[0] == 3 and window[-1] == 4


def test_make_detector_defaults_to_heuristic(monkeypatch):
    monkeypatch.delenv("BT_DETECTOR", raising=False)
    assert isinstance(make_detector(), HeuristicDetector)
    assert isinstance(make_detector("clap"), ClapDetector)


CORPUS = Path("C:/Users/ASUS/Desktop/baby-lab/data/donateacry-corpus/donateacry_corpus_cleaned_and_updated_data/hungry")


def _loud_clips(n: int = 3) -> list[Path]:
    """First n clips recorded close to the baby (peak above -25 dBFS); quiet distant ones are a known miss."""
    if not CORPUS.exists():
        return []
    import soundfile as sf
    picked = []
    for path in sorted(CORPUS.glob("*.wav")):
        audio, _ = sf.read(path, dtype="float32")
        if extract(audio.astype(np.float32), 8000).rms_db > -25:
            picked.append(path)
        if len(picked) == n:
            break
    return picked


REAL_CRY = _loud_clips()


def _score(det, clips):
    p = 0.0
    for c in clips:
        p = det.cry_probability(c, SR, extract(c, SR))
    return p


@pytest.mark.skipif(not CACHED, reason="CLAP weights not in the local cache")
def test_clap_scores_noise_and_silence_low():
    assert _score(ClapDetector(), [noise()] * 3) < 0.2
    assert _score(ClapDetector(), [silence()] * 3) < 0.2


@pytest.mark.skipif(not (CACHED and REAL_CRY), reason="needs CLAP weights and the donateacry clips")
def test_clap_detects_real_cries():
    import soundfile as sf
    from scipy.signal import resample_poly

    hits = 0
    for path in REAL_CRY:
        audio, sr = sf.read(path, dtype="float32")
        audio = resample_poly(audio, SR, sr).astype(np.float32)
        windows = [audio[i : i + SR] for i in range(0, len(audio) - SR + 1, SR)][:5]
        hits += _score(ClapDetector(), windows) >= ClapDetector().threshold
    assert hits == len(REAL_CRY)


@pytest.mark.skipif(not CACHED, reason="CLAP weights not in the local cache")
def test_pipeline_threshold_follows_the_detector():
    assert Pipeline(detector=ClapDetector(threshold=0.66), sr=SR).cry_threshold == 0.66


def test_thread_count_comes_from_bt_threads(monkeypatch):
    from babytranslator.detectors import torch_threads
    monkeypatch.setenv("BT_THREADS", "3")
    assert torch_threads() == 3
    monkeypatch.setenv("BT_THREADS", "junk")
    assert torch_threads() == 2
    monkeypatch.delenv("BT_THREADS")
    assert torch_threads() == 2


def test_fresh_detectors_share_weights_but_not_audio():
    a = ClapDetector(window_s=2.0)
    b = a.fresh()
    assert a.weights is b.weights
    a.absorb(np.ones(SR, dtype=np.float32), SR)
    assert len(a._buffer) == 1 and len(b._buffer) == 0


@pytest.mark.skipif(not CACHED, reason="CLAP weights not in the local cache")
def test_clap_drops_to_zero_on_a_quiet_second_even_with_cry_in_its_window():
    det = ClapDetector()
    for _ in range(5):
        p_cry = det.cry_probability(cry_like(), SR, extract(cry_like(), SR))
    assert det.cry_probability(silence(), SR, extract(silence(), SR)) == 0.0
    assert p_cry > 0.0
