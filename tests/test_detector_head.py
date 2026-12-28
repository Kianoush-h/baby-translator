"""The optional detection head: loaded only when its metrics say it ships."""

import json

import numpy as np
import pytest

from babytranslator.detectors import THRESHOLD, ClapDetector, ClapWeights, load_head


def _write_head(folder, ships: bool, threshold: float = 0.37):
    import joblib
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    rng = np.random.default_rng(0)
    x = rng.normal(size=(40, 513)).astype(np.float32)
    y = (x[:, -1] > 0).astype(int)          # the fake head trusts the last column
    head = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500)).fit(x, y)
    joblib.dump({"head": head, "threshold": threshold}, folder / "head.joblib")
    (folder / "metrics.json").write_text(json.dumps({"ships": ships, "threshold": threshold}), encoding="utf-8")
    return folder / "head.joblib"


def test_head_that_did_not_ship_is_ignored(tmp_path, monkeypatch):
    monkeypatch.delenv("BT_DETECTOR_HEAD", raising=False)
    assert load_head(_write_head(tmp_path, ships=False)) is None


def test_missing_head_means_zero_shot(tmp_path, monkeypatch):
    monkeypatch.delenv("BT_DETECTOR_HEAD", raising=False)
    assert load_head(tmp_path / "head.joblib") is None
    assert ClapDetector().threshold == THRESHOLD


def test_shipped_head_sets_threshold_and_probability(tmp_path, monkeypatch):
    monkeypatch.delenv("BT_DETECTOR_HEAD", raising=False)
    head = load_head(_write_head(tmp_path, ships=True, threshold=0.37))
    assert head is not None and head[1] == pytest.approx(0.37)
    weights = ClapWeights()
    weights.head = head
    det = ClapDetector(weights=weights)
    assert det.threshold == pytest.approx(0.37)
    assert ClapDetector(threshold=0.66, weights=weights).threshold == 0.66
    assert det.fresh().threshold == pytest.approx(0.37)


def test_env_off_disables_the_head(tmp_path, monkeypatch):
    monkeypatch.setenv("BT_DETECTOR_HEAD", "off")
    assert load_head(_write_head(tmp_path, ships=True)) is None
