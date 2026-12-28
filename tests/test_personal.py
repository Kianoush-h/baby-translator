"""Personal model: the shrunk centroid, the measured threshold and the learning-curve script."""

import sys
from pathlib import Path

import numpy as np
import pytest

from babytranslator.context import REASONS, Context
from babytranslator.feedback import FeedbackStore
from babytranslator.personal import Prior, ShrunkCentroid
from babytranslator.reasons import EXPECTED, MIN_CONFIRMATIONS, PRIOR_PATH, PersonalReasonModel, load_prior

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import personal_curve  # noqa: E402

CLASSES = ("hunger", "discomfort", "loneliness")
DIM = 6


def separable(label: str, rng, scale: float = 0.2) -> np.ndarray:
    x = np.zeros(DIM, dtype=np.float32)
    x[CLASSES.index(label)] = 1.0
    return x + rng.normal(0, scale, DIM).astype(np.float32)


# --- shrunk centroid ----------------------------------------------------------
def test_without_confirmations_the_model_is_the_prior_and_uniform():
    prior = Prior.identity(DIM)
    model = ShrunkCentroid(CLASSES, prior, k=2.0).fit(np.zeros((0, DIM), dtype=np.float32), np.array([]))
    probs = model.predict_proba(np.ones((1, DIM)))[0]
    assert np.allclose(probs, 1 / 3)
    assert np.allclose(model.centroids, 0.0)


def test_centroids_move_from_the_prior_toward_the_baby():
    rng = np.random.default_rng(0)
    pop_x = np.vstack([separable(c, rng, 0.5) for c in CLASSES for _ in range(50)])
    pop_y = np.array([c for c in CLASSES for _ in range(50)])
    prior = Prior.from_population(pop_x, pop_y, keep_centroids=False)
    baby_mean = np.array([3, 0, 0, 0, 0, 0], dtype=np.float32)
    few = ShrunkCentroid(CLASSES, prior, k=4.0).fit(np.vstack([baby_mean] * 2), np.array(["hunger"] * 2))
    many = ShrunkCentroid(CLASSES, prior, k=4.0).fit(np.vstack([baby_mean] * 400), np.array(["hunger"] * 400))
    target = prior.standardise(baby_mean[None, :])[0]
    assert np.linalg.norm(many.centroids[0] - target) < np.linalg.norm(few.centroids[0] - target)
    assert np.linalg.norm(many.centroids[0] - target) < 0.02 * np.linalg.norm(target)   # 400 of 404 weight
    # the two reasons never confirmed stay at the anchor
    assert np.allclose(many.centroids[1:], 0.0)


def test_single_confirmed_reason_predicts_that_reason_with_valid_probabilities():
    rng = np.random.default_rng(1)
    x = np.vstack([separable("hunger", rng) for _ in range(5)])
    model = ShrunkCentroid(CLASSES, Prior.identity(DIM), k=2.0).fit(x, np.array(["hunger"] * 5))
    probs = model.predict_proba(separable("hunger", rng)[None, :])[0]
    assert model.predict(separable("hunger", rng)[None, :])[0] == "hunger"
    assert abs(probs.sum() - 1) < 1e-6 and probs.argmax() == 0 and probs.min() > 0


def test_separable_babies_are_learnt_and_temperature_sets_sharpness():
    rng = np.random.default_rng(2)
    x = np.vstack([separable(c, rng) for c in CLASSES for _ in range(8)])
    y = np.array([c for c in CLASSES for _ in range(8)])
    test = np.vstack([separable(c, rng) for c in CLASSES for _ in range(10)])
    truth = np.array([c for c in CLASSES for _ in range(10)])
    soft = ShrunkCentroid(CLASSES, None, k=1.0, temperature=2.0).fit(x, y)
    sharp = ShrunkCentroid(CLASSES, None, k=1.0, temperature=50.0).fit(x, y)
    assert (soft.predict(test) == truth).mean() > 0.9
    assert sharp.predict_proba(test).max(axis=1).mean() > soft.predict_proba(test).max(axis=1).mean()


def test_prior_round_trips_through_json_and_identity_dimensions():
    rng = np.random.default_rng(3)
    x = np.hstack([rng.normal(2, 3, (60, 4)), np.zeros((60, 2))]).astype(np.float32)
    y = np.array(["hunger", "discomfort", "loneliness"] * 20)
    prior = Prior.from_population(x, y, identity_from=4)
    assert np.allclose(prior.mean[4:], 0) and np.allclose(prior.std[4:], 1) and prior.std[:4].min() > 1
    again = Prior.from_dict(prior.to_dict())
    assert np.allclose(again.mean, prior.mean) and np.allclose(again.std, prior.std)
    assert set(again.centroids) == set(CLASSES)


# --- the app's threshold and prior ------------------------------------------
def test_shipped_prior_matches_the_embedding_plus_context_and_carries_settings():
    prior, settings = load_prior(PRIOR_PATH)
    assert prior is not None and len(prior.mean) == 512 + len(Context().features())
    assert settings["k"] == 2.0 and settings["temperature"] == 2.0 and prior.centroids == {}
    assert np.allclose(prior.mean[512:], 0) and np.allclose(prior.std[512:], 1)


def test_personal_model_waits_for_the_measured_threshold(tmp_path):
    rng = np.random.default_rng(4)
    store = FeedbackStore(tmp_path)
    model = PersonalReasonModel(store, None)
    assert model.min_confirmations == MIN_CONFIRMATIONS == 20
    assert model.status()["expected"] == dict(EXPECTED, at=20)
    ctx = Context(age_months=2)

    def emb(reason):
        e = np.zeros(512, dtype=np.float32)
        e[REASONS.index(reason)] = 0.5
        return e + rng.normal(0, 0.05, 512).astype(np.float32)

    for i in range(19):
        reason = "hungry" if i % 2 else "discomfort"
        store.save(reason, ctx, {}, None, 16000, emb(reason))
    model.refresh()
    assert model.status()["personal"] is False and model.status()["confirmations"] == 19
    store.save("hungry", ctx, {}, None, 16000, emb("hungry"))
    model.refresh()
    status = model.status()
    assert status["personal"] is True and status["confirmations"] == 20
    assert model._personal.prior is not None               # the shipped prior applies at 521 features
    dist = model.distribution(np.zeros(16000), 16000, ctx.features(), emb("discomfort"))
    assert max(dist, key=dist.get) == "discomfort" and abs(sum(dist.values()) - 1) < 1e-9
    assert 0.35 < dist["discomfort"] < 0.95                # calibrated, not a saturated 1.0


# --- the curve script on a synthetic corpus ---------------------------------
def synthetic_bouts(n_babies: int = 3, per_baby: int = 16, seed: int = 5) -> list[dict]:
    rng = np.random.default_rng(seed)
    bouts = []
    for b in range(n_babies):
        for i in range(per_baby):
            label = CLASSES[(i + b) % 3]
            bouts.append({"baby": f"B{b}", "split": "train", "file": f"B{b}_{i:02d}.wav", "label": label,
                          "time": f"2025010100{i:02d}", "x": separable(label, rng)})
    return bouts


def test_bout_time_parses_both_file_name_forms():
    assert personal_curve.bout_time("BM29_M_2_F_F_10102019_2058.wav") == "201910102058"
    assert personal_curve.bout_time("BM29_M_2_I_I_101020192_058.wav") == "201910102058"
    with pytest.raises(ValueError):
        personal_curve.bout_time("nonsense.wav")


def test_learning_curve_splits_in_time_and_scores_each_learner():
    bouts = synthetic_bouts()
    learners = {"logistic": personal_curve.fit_logistic, "centroid": personal_curve.fit_centroid,
                "shrunk": personal_curve.make_shrunk(2.0, "mean")}
    curve = personal_curve.learning_curve(bouts, learners, ns=(5, 10, 15), classes=CLASSES)
    assert curve["n"][5]["chance"]["babies"] == 3 and curve["n"][10]["chance"]["babies"] == 3
    assert curve["n"][15]["chance"]["babies"] == 0           # 16 bouts leave only one for the test
    for name in learners:
        assert curve["n"][10][name]["mean"] > 0.9, name
    assert curve["n"][10]["chance"]["mean"] == 0.333
    assert curve["n"][10]["majority"]["mean"] < 0.5
    rendered = personal_curve.table(curve, list(learners))
    assert rendered.splitlines()[0].startswith("| N | babies | chance | majority |")
    assert "| 15 | 0 |" in rendered


def test_random_order_pools_seeds_and_ceiling_uses_every_other_bout():
    bouts = synthetic_bouts(per_baby=20)
    learners = {"shrunk": personal_curve.make_shrunk(2.0, "mean")}
    priors = {b: personal_curve.population_prior(bouts, b) for b in {x["baby"] for x in bouts}}
    pooled = personal_curve.random_order_curve(bouts, learners, priors, seeds=range(2))
    assert pooled["n"][5]["shrunk"]["babies"] == 6              # 3 babies times 2 seeds
    ceiling = personal_curve.leave_one_bout_out(bouts, learners, min_bouts=15, classes=CLASSES, priors=priors)
    assert ceiling["shrunk"]["babies"] == 3 and ceiling["shrunk"]["mean"] > 0.9


def test_shrinkage_choice_and_temperature_run_on_the_synthetic_corpus():
    bouts = synthetic_bouts(per_baby=20)
    (anchor, k), scores = personal_curve.choose_shrinkage(bouts, {"B0", "B1", "B2"}, ns=(5, 10), grid=(1.0, 4.0))
    assert anchor in ("class", "mean") and k in (1.0, 4.0) and len(scores) == 4
    temperature, losses = personal_curve.choose_temperature(bouts, k, anchor, n=10, grid=(1.0, 20.0))
    assert temperature in (1.0, 20.0) and all(v is not None for v in losses.values())
