"""Context is a feature vector for the learned model, never a hand-made weight."""

import numpy as np

from babytranslator.context import FEATURE_NAMES, Context


def test_empty_context_is_all_zero_with_no_known_flags():
    ctx = Context.from_dict({})
    assert ctx.is_empty()
    assert ctx.known() == []
    assert not ctx.features().any()


def test_features_follow_the_declared_order_and_scale():
    ctx = Context.from_dict({"age_months": 6, "hours_since_feed": 3, "teething_or_vaccine": True})
    f = dict(zip(FEATURE_NAMES, ctx.features()))
    assert f["age_months"] == 0.5 and f["age_months_known"] == 1
    assert f["hours_since_feed"] == 0.5 and f["hours_since_feed_known"] == 1
    assert f["hours_awake"] == 0 and f["hours_awake_known"] == 0
    assert f["teething_or_vaccine"] == 1


def test_large_values_are_capped():
    assert Context.from_dict({"hours_awake": 100}).features()[4] == 2.0


def test_known_list_is_readable():
    items = Context.from_dict({"age_months": 2, "hours_since_feed": 0.5, "hours_awake": 0}).known()
    assert items == ["2 months old", "30 min since the last feed", "asleep now"]


def test_bad_values_are_ignored():
    ctx = Context.from_dict({"hours_since_feed": "abc", "age_months": -3})
    assert ctx.hours_since_feed is None
    assert ctx.age_months == 0


def test_round_trip_dict():
    d = {"age_months": 4, "hours_since_feed": 1, "hours_awake": None,
         "hours_since_diaper": None, "teething_or_vaccine": False}
    assert Context.from_dict(d).to_dict() == d
    assert isinstance(Context.from_dict(d).features(), np.ndarray)


def test_non_finite_and_huge_values_are_unknown_or_clamped():
    ctx = Context.from_dict({"hours_since_feed": float("nan"), "hours_awake": float("inf"),
                             "hours_since_diaper": 1e308, "age_months": -1e308})
    assert ctx.hours_since_feed is None and ctx.hours_awake is None
    assert ctx.hours_since_diaper == 48.0 and ctx.age_months == 0.0
    assert Context.from_dict({"age_months": 400}).age_months == 36.0
    assert all(np.isfinite(ctx.features()))
