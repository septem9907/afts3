import numpy as np
import pandas as pd
import pytest

from afts3.forecasts.registry import RuleInputs, Universe, get_rule
from afts3.forecasts.rules.prices import (
    asset_class_price,
    normalised_price,
    relative_price,
)
from afts3.forecasts.rules.value import value, value_raw
from afts3.risk.volatility import VolEstimate

DAYS = 256


def _vol(values: pd.Series) -> VolEstimate:
    return VolEstimate(values, values, use_perc_returns=False, annualised=False)


def _universe(n: int = 800) -> tuple[RuleInputs, RuleInputs]:
    rng = np.random.default_rng(7)
    idx = pd.bdate_range("2015-01-05", periods=n)
    members = {}
    for code, drift in (("A", 0.3), ("B", -0.1)):
        price = pd.Series(1000 + (rng.normal(drift, 5, n)).cumsum(), idx)
        members[code] = RuleInputs(
            price, price, _vol(pd.Series(5.0, idx)), code=code, instrument=None
        )
    universe = Universe(members, {"A": "Equity", "B": "Equity"})
    return tuple(
        RuleInputs(m.adjusted_price, m.current_price, m.vol, code=c, universe=universe)
        for c, m in members.items()
    )


def test_value_negative_after_outperformance():
    idx = pd.bdate_range("2015-01-05", periods=3 * DAYS)
    rising = pd.Series(np.arange(len(idx), dtype=float), idx)  # steady outperformance
    forecast = value_raw(rising, horizon_years=1)
    # no look-back window yet: NaN shift -> NaN, min_periods=1 smoothing skips them
    assert forecast.iloc[:DAYS].isna().all()
    assert (forecast.iloc[DAYS:] < 0).all()
    # -(rp - rp.shift(256)) / 256 = -1 for a unit slope, and the EWM of a constant
    assert forecast.iloc[-1] == pytest.approx(-1.0)
    assert (value_raw(-rising, horizon_years=1).iloc[DAYS:] > 0).all()


def test_value_smoothing_uses_span():
    """BUG-019: the original's positional ``ewm(smooth)`` is ``com``."""
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2015-01-05", periods=2 * DAYS)
    rp = pd.Series(rng.normal(0, 1, len(idx)).cumsum(), idx)
    unsmoothed = -(rp - rp.shift(DAYS)) / DAYS
    got = value_raw(rp, horizon_years=1, smooth=32)
    pd.testing.assert_series_equal(got, unsmoothed.ewm(span=32, min_periods=1).mean())
    original = unsmoothed.ewm(com=32, min_periods=1).mean()
    assert not np.allclose(got.dropna(), original.dropna())


def test_value_scalar_applied_once():
    """BUG-017: the scalar (default 7.27) is applied once, inside the rule."""
    a, _ = _universe()
    peers = {
        c: normalised_price(
            a.universe.members[c].adjusted_price, a.universe.members[c].vol
        )
        for c in ("A", "B")
    }
    rp = relative_price(peers["A"], asset_class_price(peers))
    base = value_raw(rp, horizon_years=1)
    pd.testing.assert_series_equal(
        value(a, horizon_years=1), base * 7.27, check_names=False
    )
    pd.testing.assert_series_equal(
        value(a, horizon_years=1, scalar=2.0), base * 2.0, check_names=False
    )


def test_value_registered_with_universe_need():
    entry = get_rule("value")
    assert entry.needs == frozenset({"universe"})


def test_value_requires_universe():
    a, _ = _universe()
    bare = RuleInputs(a.adjusted_price, a.current_price, a.vol)
    with pytest.raises(ValueError, match="universe"):
        value(bare, horizon_years=1)


def test_value_one_member_class_is_nan():
    """A class of one has a relative price of exactly zero, so the forecast is NaN."""
    idx = pd.bdate_range("2015-01-05", periods=800)
    rng = np.random.default_rng(11)
    price = pd.Series(1000 + rng.normal(0.2, 5, len(idx)).cumsum(), idx)
    member = RuleInputs(price, price, _vol(pd.Series(5.0, idx)), code="A")
    universe = Universe({"A": member}, {"A": "Equity"})
    inputs = RuleInputs(price, price, member.vol, code="A", universe=universe)
    assert value(inputs, horizon_years=1).isna().all()
