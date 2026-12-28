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
    assert model.status() == {"confirmations": 0, "needed": 5, "personal": False, "population": False}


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
    assert model.status() == {"confirmations": 8, "needed": 6, "personal": True, "population": False}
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
