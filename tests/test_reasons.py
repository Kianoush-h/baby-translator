"""Personal reason model: uniform until taught, then learns from confirmations."""

import numpy as np

from babytranslator.context import REASONS, Context
from babytranslator.feedback import FeedbackStore
from babytranslator.reasons import PersonalReasonModel

DIM = 8


def fake_embedding(reason: str, rng) -> np.ndarray:
    base = np.zeros(DIM, dtype=np.float32)
    base[REASONS.index(reason)] = 3.0
    return base + rng.normal(0, 0.3, DIM).astype(np.float32)


def test_uniform_without_embedding_or_models(tmp_path):
    model = PersonalReasonModel(FeedbackStore(tmp_path), None, min_confirmations=5)
    dist = model.distribution(np.zeros(16000), 16000, Context().features())
    assert all(abs(v - 1 / len(REASONS)) < 1e-9 for v in dist.values())
    status = model.status()
    assert {k: status[k] for k in ("confirmations", "needed", "personal", "population")} == \
        {"confirmations": 0, "needed": 5, "personal": False, "population": False}
    assert status["method"] == "shrunk_centroid" and status["expected"]["at"] == 5
    assert 0 < status["expected"]["low"] <= status["expected"]["accuracy"] <= status["expected"]["high"] < 1


def test_learns_from_confirmations(tmp_path):
    rng = np.random.default_rng(0)
    store = FeedbackStore(tmp_path)
    model = PersonalReasonModel(store, None, min_confirmations=6)
    ctx = Context.from_dict({"age_months": 3})
    for i in range(8):
        reason = "hungry" if i % 2 else "lonely"
        store.save(reason, ctx, {}, None, 16000, fake_embedding(reason, rng))
    assert model.status()["personal"] is False
    model.refresh()
    status = model.status()
    assert (status["confirmations"], status["needed"], status["personal"], status["population"]) == (8, 6, True, False)
    dist = model.distribution(np.zeros(16000), 16000, ctx.features(), fake_embedding("hungry", rng))
    assert max(dist, key=dist.get) == "hungry"
    assert abs(sum(dist.values()) - 1) < 1e-9
    assert all(v > 0 for v in dist.values())


def test_single_class_confirmations_do_not_make_a_model(tmp_path):
    rng = np.random.default_rng(1)
    store = FeedbackStore(tmp_path)
    for _ in range(10):
        store.save("tired", Context(), {}, None, 16000, fake_embedding("tired", rng))
    model = PersonalReasonModel(store, None, min_confirmations=5)
    assert model.status()["personal"] is False


def _write_head(folder, test_balanced_accuracy: float):
    import joblib
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    import json

    rng = np.random.default_rng(2)
    x = np.vstack([fake_embedding(r, rng) for r in ("hungry", "lonely") for _ in range(10)])
    x = np.hstack([x, np.zeros((len(x), len(Context().features())), dtype=np.float32)])
    y = np.array(["hungry"] * 10 + ["lonely"] * 10)
    scaler = StandardScaler().fit(x)
    clf = LogisticRegression(max_iter=500).fit(scaler.transform(x), y)
    joblib.dump({"scaler": scaler, "clf": clf, "labels": ["hungry", "lonely"]}, folder / "reason_head.joblib")
    (folder / "metrics.json").write_text(json.dumps(
        {"labels": ["hunger", "loneliness"], "test": {"balanced_accuracy": test_balanced_accuracy}}), encoding="utf-8")
    return folder / "reason_head.joblib"


def test_population_head_at_chance_is_not_used(tmp_path):
    head = _write_head(tmp_path, test_balanced_accuracy=0.52)   # two classes, chance 0.5
    model = PersonalReasonModel(FeedbackStore(tmp_path / "fb"), head, min_confirmations=5)
    assert model.status()["population"] is False
    dist = model.distribution(np.zeros(16000), 16000, Context().features(), fake_embedding("hungry", np.random.default_rng(3)))
    assert all(abs(v - 1 / len(REASONS)) < 1e-9 for v in dist.values())


def test_population_head_above_chance_is_used(tmp_path):
    head = _write_head(tmp_path, test_balanced_accuracy=0.7)
    model = PersonalReasonModel(FeedbackStore(tmp_path / "fb"), head, min_confirmations=5)
    assert model.status()["population"] is True
    dist = model.distribution(np.zeros(16000), 16000, Context().features(), fake_embedding("hungry", np.random.default_rng(3)))
    assert max(dist, key=dist.get) == "hungry"


def test_population_head_without_metrics_is_not_used(tmp_path):
    head = _write_head(tmp_path, test_balanced_accuracy=0.9)
    (tmp_path / "metrics.json").unlink()
    assert PersonalReasonModel(FeedbackStore(tmp_path / "fb"), head).status()["population"] is False
