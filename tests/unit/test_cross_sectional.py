import numpy as np
import pandas as pd
import pytest

from afts3.backtest.engine import run_backtest
from afts3.config.models import StrategyConfig
from afts3.forecasts.registry import RuleInputs, Universe, get_rule
from afts3.forecasts.rules.carry import carry_forecast
from afts3.forecasts.rules.cross_sectional import (
    cross_sectional_carry,
    cross_sectional_momentum,
    median_class_carry,
)
from afts3.forecasts.rules.prices import (
    asset_class_price,
    asset_class_trend,
    normalised_price,
    normalised_trend,
    relative_price,
)
from afts3.forecasts.scaling import EWMAC_SCALARS
from afts3.risk.volatility import VolEstimate


def _vol(values: pd.Series) -> VolEstimate:
    return VolEstimate(values, values, use_perc_returns=False, annualised=False)


def test_normalised_price_hand_values():
    idx = pd.date_range("2021-01-04", periods=4, freq="B")
    price = pd.Series([100.0, 102.0, 101.0, np.nan], index=idx)
    vol = _vol(pd.Series([2.0, 2.0, 2.0, 2.0], index=idx))
    # returns 100 * diff / 2: NaN -> 0, 100, -50, NaN -> 0; cumulated
    expected = pd.Series([0.0, 100.0, 50.0, 50.0], index=idx)
    pd.testing.assert_series_equal(normalised_price(price, vol), expected)


def test_asset_class_price_two_members():
    d = pd.date_range("2021-01-04", periods=4, freq="B")
    a = pd.Series([0.0, 10.0, 20.0, 30.0], index=d)
    b = pd.Series([0.0, 4.0, 12.0], index=d[[0, 1, 3]])  # missing d[2]
    cls = asset_class_price({"A": a, "B": b})
    # B forward-filled to [0, 4, 4, 12]: returns A [-, 10, 10, 10], B [-, 4, 0, 8],
    # so a member missing a day contributes 0; mean [-, 7, 5, 9], cumulated
    expected = pd.Series([np.nan, 7.0, 12.0, 21.0], index=d)
    pd.testing.assert_series_equal(cls, expected, check_freq=False)


def test_relative_prices_antisymmetric_for_two_members():
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2021-01-04", periods=50)
    a = pd.Series(np.cumsum(rng.normal(size=50)), index=idx)
    b = pd.Series(np.cumsum(rng.normal(size=50)), index=idx)
    a.iloc[0] = b.iloc[0] = 0.0
    cls = asset_class_price({"A": a, "B": b})
    rel_a, rel_b = relative_price(a, cls), relative_price(b, cls)
    np.testing.assert_allclose(rel_a.to_numpy(), -rel_b.to_numpy(), atol=1e-12)


def test_relative_price_zero_is_nan_and_class_aligned_forward():
    d = pd.date_range("2021-01-04", periods=3, freq="B")
    own = pd.Series([0.0, 1.0, 5.0], index=d)
    cls = pd.Series([0.0, 1.0], index=d[:2])  # no class value on the last date
    rel = relative_price(own, cls)
    assert np.isnan(rel.iloc[0]) and np.isnan(rel.iloc[1])  # exact zeros
    assert rel.iloc[2] == 4.0  # class price carried forward


def test_rules_registered_with_needs():
    assert get_rule("normalised_trend").needs == frozenset()
    assert get_rule("asset_class_trend").needs == frozenset({"universe"})
    assert get_rule("cross_sectional_momentum").needs == frozenset({"universe"})


def _inputs(code, seed, n=400):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n)
    price = pd.Series(100 + np.cumsum(rng.normal(size=n)), index=idx)
    return RuleInputs(price, price, _vol(pd.Series(1.0, index=idx)), code=code)


def test_universe_rules_need_a_universe():
    inputs = _inputs("A", 1)
    for rule in (asset_class_trend, cross_sectional_momentum):
        with pytest.raises(ValueError, match="universe"):
            rule(inputs, fast_span=16)
    assert len(normalised_trend(inputs, fast_span=16)) == len(inputs.adjusted_price)


def test_asset_class_rule_includes_the_instrument_itself():
    a, b = _inputs("A", 1), _inputs("B", 2)
    universe = Universe({"A": a, "B": b}, {"A": "x", "B": "x"})
    inputs = RuleInputs(
        a.adjusted_price, a.current_price, a.vol, code="A", universe=universe
    )
    both = asset_class_trend(inputs, fast_span=16)
    alone = asset_class_trend(
        RuleInputs(
            a.adjusted_price,
            a.current_price,
            a.vol,
            code="A",
            universe=Universe({"A": a, "B": b}, {"A": "x", "B": "y"}),
        ),
        fast_span=16,
    )
    assert not np.allclose(both.dropna(), alone.reindex(both.dropna().index))


def _single_member_config(rule):
    return StrategyConfig(
        name="t",
        capital=1e6,
        risk_target=0.2,
        idm=1.0,
        forecast_mode="rules",
        fdm=1.0,
        asset_classes={"AAA": "x", "BBB": "y"},
        instruments={"AAA": {"weight": 0.5}, "BBB": {"weight": 0.5}},
        rules=[{"rule": rule, "fast_span": 16}],
    )


def test_cross_sectional_single_member_class(fake_repo):
    # every class has one member: the relative price is zero (NaN), so the forecast
    # is NaN or numerically zero, and the run completes
    result = run_backtest(_single_member_config("cross_sectional_momentum"), fake_repo)
    for code in ("AAA", "BBB"):
        forecast = result.forecasts[code]
        assert len(forecast) > 0
        # the zero relative price becomes NaN, so the forecast is all NaN (or 0)
        assert (forecast.isna() | (forecast == 0)).all()
        assert np.isfinite(result.instrument_returns[code].dropna()).all()


# ------------------------------------------------------- cross-sectional carry (ch20)


def _carry_frame(carry_price: float, n: int = 10) -> pd.DataFrame:
    idx = pd.date_range("2020", periods=n, freq="B")
    return pd.DataFrame(
        {
            "price": 100.0,
            "carry": carry_price,
            "price_contract": pd.array([20200300] * n, "Int64"),
            "carry_contract": pd.array([20200600] * n, "Int64"),
        },
        index=idx,
    )


def _carry_universe(carries: dict[str, pd.DataFrame], classes: dict[str, str]):
    members = {}
    for code, frame in carries.items():
        price = frame["price"]
        # 10% annual vol on price 100: 10 points, so 1 point of carry = -0.4 a year
        vol = VolEstimate(pd.Series(0.1, price.index), price, True, True)
        members[code] = RuleInputs(price, price, vol, frame, code=code)
    universe = Universe(members, classes)
    return {
        code: RuleInputs(
            m.adjusted_price,
            m.current_price,
            m.vol,
            m.carry,
            code=code,
            universe=universe,
        )
        for code, m in members.items()
    }, universe


def test_cross_sectional_carry_registered_with_needs():
    assert get_rule("cross_sectional_carry").needs == frozenset({"carry", "universe"})


def test_cross_sectional_carry_two_members_antisymmetric():
    rng = np.random.default_rng(5)
    idx = pd.date_range("2020", periods=300, freq="B")
    frames = {}
    for code, drift in (("A", 0.2), ("B", 0.7)):
        price = pd.Series(100 + np.cumsum(rng.normal(0, 0.5, 300)), idx)
        frames[code] = pd.DataFrame(
            {
                "price": price,
                "carry": price + rng.normal(drift, 0.3, 300),
                "price_contract": pd.array([20200300] * 300, "Int64"),
                "carry_contract": pd.array([20200600] * 300, "Int64"),
            },
            index=idx,
        )
    inputs, _ = _carry_universe(frames, {"A": "x", "B": "x"})
    a = get_rule("cross_sectional_carry").func(inputs["A"], span=30)
    b = get_rule("cross_sectional_carry").func(inputs["B"], span=30)
    assert a.notna().sum() > 100
    np.testing.assert_allclose(a.to_numpy(), -b.to_numpy(), atol=1e-9, equal_nan=True)


def test_cross_sectional_carry_pins_bug_018_behaviour_on_hand_values():
    # forecasts x30: A = -12, B = -20 (capped from -24), C = +20 (capped from +24)
    inputs, _ = _carry_universe(
        {"A": _carry_frame(101.0), "B": _carry_frame(102.0), "C": _carry_frame(98.0)},
        {"A": "x", "B": "x", "C": "x"},
    )
    # BUG-018 (open): the median of the capped forecasts is -12, so A is exactly 0
    # (NaN); B is -20 - (-12) = -8 and C is 20 - (-12) = 32, each times 50, uncapped
    a = cross_sectional_carry(inputs["A"], span=5)
    b = cross_sectional_carry(inputs["B"], span=5)
    c = cross_sectional_carry(inputs["C"], span=5)
    assert a.isna().all()
    assert b.tolist() == pytest.approx([-8.0 * 50] * 10)
    assert c.tolist() == pytest.approx([32.0 * 50] * 10)
    # an explicit scalar replaces the default 50
    custom = cross_sectional_carry(inputs["B"], span=5, scalar=2.0)
    assert custom.tolist() == pytest.approx([-16.0] * 10)


def test_median_class_carry_uses_span():
    rng = np.random.default_rng(8)
    n = 200
    idx = pd.date_range("2020", periods=n, freq="B")
    frames = {}
    for code, drift in (("A", 0.1), ("B", 0.5), ("C", 0.9)):
        price = pd.Series(100 + np.cumsum(rng.normal(0, 0.5, n)), idx)
        frames[code] = pd.DataFrame(
            {
                "price": price,
                "carry": price + rng.normal(drift, 0.4, n),
                "price_contract": pd.array([20200300] * n, "Int64"),
                "carry_contract": pd.array([20200600] * n, "Int64"),
            },
            index=idx,
        )
    inputs, universe = _carry_universe(frames, {"A": "x", "B": "x", "C": "y"})
    fast = median_class_carry(universe, "A", span=5)
    slow = median_class_carry(universe, "A", span=90)
    assert not np.allclose(fast.dropna(), slow.dropna())
    # the median is over the class peers' own capped carry forecasts, itself included
    expected = pd.concat(
        [carry_forecast(inputs[c], span=5) for c in ("A", "B")], axis=1
    ).median(axis=1)
    pd.testing.assert_series_equal(fast, expected)


def test_cross_sectional_carry_needs_carry_and_universe():
    inputs, _ = _carry_universe({"A": _carry_frame(101.0)}, {"A": "x"})
    own = inputs["A"]
    with pytest.raises(ValueError, match="carry"):
        cross_sectional_carry(
            RuleInputs(own.adjusted_price, own.current_price, own.vol)
        )
    with pytest.raises(ValueError, match="universe"):
        cross_sectional_carry(
            RuleInputs(own.adjusted_price, own.current_price, own.vol, own.carry)
        )


# ---------------------------------------------------------------------- scalar contract


def test_normalised_trend_config_scalar_replaces_the_table():
    config = _single_member_config("normalised_trend").with_updates(
        rules=[{"rule": "normalised_trend", "fast_span": 16, "scalar": 8.0}]
    )
    assert config.rules[0].params == {"fast_span": 16, "scalar": 8.0}
    base = _inputs("A", 3)
    # a larger vol keeps the forecasts clear of the cap (BUG-021: size depends on it)
    inputs = RuleInputs(
        base.adjusted_price,
        base.current_price,
        _vol(pd.Series(100.0, index=base.adjusted_price.index)),
        code="A",
    )
    table = normalised_trend(inputs, fast_span=16)
    custom = normalised_trend(inputs, **config.rules[0].params)
    ratio = 8.0 / EWMAC_SCALARS[16]
    uncapped = custom.abs() < 20  # rows where neither forecast was capped
    assert uncapped.sum() > 50
    np.testing.assert_allclose(
        custom[uncapped].to_numpy(), (table * ratio)[uncapped].to_numpy()
    )


def test_trend_price_rules_default_scalar_is_the_table():
    a, b = _inputs("A", 1), _inputs("B", 2)
    universe = Universe({"A": a, "B": b}, {"A": "x", "B": "x"})
    inputs = RuleInputs(
        a.adjusted_price, a.current_price, a.vol, code="A", universe=universe
    )
    table = EWMAC_SCALARS[16]
    for rule in (normalised_trend, asset_class_trend, cross_sectional_momentum):
        default = rule(inputs, fast_span=16)
        explicit = rule(inputs, fast_span=16, scalar=table)
        pd.testing.assert_series_equal(default, explicit)
        assert not default.dropna().eq(rule(inputs, fast_span=16, scalar=1.0)).all()


def test_universe_error_names_the_calling_rule():
    inputs = _inputs("A", 1)
    with pytest.raises(ValueError, match="^cross_sectional_momentum rule needs"):
        cross_sectional_momentum(inputs, fast_span=16)
    with pytest.raises(ValueError, match="^value rule needs"):
        get_rule("value").func(inputs)
