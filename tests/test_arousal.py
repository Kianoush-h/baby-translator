"""Cry intensity: roughness measures, the component scaling and the StressEstimator index."""

import os
from pathlib import Path

import numpy as np
import pytest

from babytranslator import roughness
from babytranslator.features import extract
from babytranslator.pipeline import COMPONENTS, DISTRESSED_AROUSAL, StressEstimator

from test_pipeline import SR, cry_like, noise, rough_cry

HF_HOME = os.environ.get("HF_HOME", str(Path.home() / ".cache" / "huggingface"))
CACHED = any(Path(HF_HOME).rglob("models--laion--clap-htsat-unfused")) if Path(HF_HOME).exists() else False


def test_noise_is_rougher_than_a_harmonic_tone():
    tone = roughness.measure(cry_like(level=0.3), SR)
    hiss = roughness.measure(noise(level=0.3), SR)
    assert tone.voiced_frames > 10
    assert hiss.entropy > tone.entropy
    assert hiss.flatness > tone.flatness
    assert tone.hnr_db > 5


def test_amplitude_modulation_raises_am_roughness():
    clean = roughness.am_roughness(cry_like(level=0.3), SR)
    rough = roughness.am_roughness(rough_cry(level=0.3), SR)
    assert rough > 3 * clean
    assert 0.0 <= clean <= 1.0 and 0.0 <= rough <= 1.0


def test_silence_measures_are_zero():
    m = roughness.measure(np.zeros(SR, dtype=np.float32), SR)
    assert m.voiced_frames == 0
    assert m.as_dict() == {n: 0.0 for n in roughness.NAMES}
    assert roughness.am_roughness(np.zeros(SR, dtype=np.float32), SR) == 0.0


def test_scaled_maps_the_enes_percentiles_to_the_unit_range():
    for name, (lo, hi) in roughness.SCALE.items():
        assert roughness.scaled(name, lo) == 0.0
        assert roughness.scaled(name, hi) == 1.0
        assert roughness.scaled(name, (lo + hi) / 2) == pytest.approx(0.5)
        assert roughness.scaled(name, lo - 1) == 0.0 and roughness.scaled(name, hi + 1) == 1.0


def test_components_are_none_before_any_cry_window():
    est = StressEstimator()
    assert est.arousal() == 0.0
    assert all(v is None for v in est.components().values())
    stress, mood = est.update(False, extract(noise(), SR))
    assert (stress, mood) == (0, "calm")


def test_index_is_the_mean_of_the_available_components():
    est = StressEstimator()
    feats = extract(cry_like(level=0.3), SR)
    for _ in range(5):
        est.update(True, feats, rough={"entropy": 0.525, "am": 0.0875})   # the Enes midpoints
    c = est.components()
    assert c["rough_prompt"] is None and c["distress_prompt"] is None   # no CLAP: four components
    assert c["entropy"] == pytest.approx(0.5, abs=0.01) and c["am"] == pytest.approx(0.5, abs=0.01)
    expected = np.mean([c[k] for k in COMPONENTS if c[k] is not None])
    assert est.arousal() == pytest.approx(expected)
    est.update(True, feats, rough={"entropy": 0.525, "am": 0.0875},
               pairs={"rough_prompt": 0.653, "distress_prompt": 0.883})
    c = est.components()
    assert c["rough_prompt"] == pytest.approx(1.0) and c["distress_prompt"] == pytest.approx(1.0)
    assert len([k for k in COMPONENTS if c[k] is not None]) == 6


def test_pitch_loudness_and_bursts_are_reported_but_not_in_the_index():
    est = StressEstimator()
    loud = extract(cry_like(level=0.9, f0=650.0), SR)
    for _ in range(5):
        est.update(True, loud, rough={"entropy": 0.41, "am": 0.026})
    c = est.components()
    assert c["pitch"] > 0.8 and c["loud"] > 0.8
    assert est.arousal() < 0.1          # steady clean tone: every index component near 0
    assert set(COMPONENTS).isdisjoint({"pitch", "loud", "burst", "model"})


def test_mood_line_sits_at_the_enes_median_cry():
    assert DISTRESSED_AROUSAL == 0.5


@pytest.mark.skipif(not CACHED, reason="CLAP weights not in the local cache")
def test_pair_scores_rank_a_rough_cry_above_a_clean_tone():
    from babytranslator.detectors import AROUSAL_PAIRS, ClapDetector

    det = ClapDetector()
    det.load()
    clean = det.weights.pair_scores(det.embed(cry_like(3.0, level=0.3), SR))
    harsh = det.weights.pair_scores(det.embed(np.tile(rough_cry(level=0.3), 3), SR))
    assert set(clean) == set(AROUSAL_PAIRS)
    assert all(0.0 <= v <= 1.0 for v in clean.values())
    assert harsh["rough_prompt"] > clean["rough_prompt"]
