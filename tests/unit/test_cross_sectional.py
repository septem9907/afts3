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
    trend_forecast_of,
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


# ------------------------------------------- inputs computed once per run (once)

CLASSES = {"A": "x", "B": "x", "C": "x", "D": "y", "E": "y", "F": "z"}
UNIVERSE_RULES = (
    ("asset_class_trend", {"fast_span": 16}),
    ("asset_class_trend", {"fast_span": 32}),
    ("cross_sectional_momentum", {"fast_span": 16}),
    ("cross_sectional_carry", {"span": 90}),
    ("cross_sectional_carry", {"span": 30}),
    ("value", {"horizon_years": 1}),
)


def _world(seed: int, classes: dict[str, str] = CLASSES, n: int = 700) -> Universe:
    """Members with different start dates and gaps, each with carry data."""
    rng = np.random.default_rng(seed)
    full = pd.bdate_range("2018-01-01", periods=n)
    members = {}
    for i, code in enumerate(classes):
        idx = full[i * 15 :]  # a different start date for each member
        idx = idx.delete(list(range(40 + 7 * i, 60 + 7 * i, 2)))  # and some gaps
        price = pd.Series(100 + np.cumsum(rng.normal(0.02, 1.0, len(idx))), idx)
        vol = VolEstimate(
            pd.Series(rng.uniform(0.8, 1.2, len(idx)) / 10, idx), price, True, True
        )
        carry = pd.DataFrame(
            {
                "price": price,
                "carry": price + rng.normal(0.5, 0.3, len(idx)),
                "price_contract": pd.array([20200300] * len(idx), "Int64"),
                "carry_contract": pd.array([20200600] * len(idx), "Int64"),
            },
            index=idx,
        )
        members[code] = RuleInputs(price, price, vol, carry, code=code)
    return Universe(members, dict(classes))


def _inputs_of(universe: Universe, code: str) -> RuleInputs:
    m = universe.members[code]
    return RuleInputs(
        m.adjusted_price, m.current_price, m.vol, m.carry, code=code, universe=universe
    )


def _run_all(universe: Universe, fresh: bool) -> dict[tuple, pd.Series]:
    """Every rule for every instrument; ``fresh`` gives each call its own Universe."""
    out = {}
    for code in universe.members:
        for rule, params in UNIVERSE_RULES:
            u = (
                Universe(universe.members, universe.asset_classes)
                if fresh
                else universe
            )
            out[(code, rule, tuple(params.items()))] = get_rule(rule).func(
                _inputs_of(u, code), **params
            )
    return out


def test_once_computes_a_key_once_and_stores_nothing_on_error():
    universe = Universe({}, {})
    calls = []

    def compute() -> pd.Series:
        calls.append(1)
        return pd.Series([1.0])

    first = universe.once(("k", 1), compute)
    again = universe.once(("k", 1), compute)
    assert len(calls) == 1 and again.equals(first)
    assert universe.once(("k", 2), compute).equals(first)
    assert len(calls) == 2

    def boom() -> pd.Series:
        calls.append(1)
        raise ValueError("boom")

    for _ in range(2):
        with pytest.raises(ValueError, match="boom"):
            universe.once(("bad",), boom)
    assert len(calls) == 4  # nothing was stored, so it ran (and failed) again
    assert universe.once(("bad",), compute).tolist() == [1.0]


def test_universe_store_is_per_instance_hidden_and_keeps_positional_construction():
    members = {"A": RuleInputs(None, None, None)}  # type: ignore[arg-type]
    one, two = Universe(members, {"A": "x"}), Universe(members, {"A": "x"})
    one.once(("k",), lambda: pd.Series([1.0]))
    assert two.once(("k",), lambda: pd.Series([2.0])).tolist() == [2.0]
    assert "once" not in repr(one).lower() and "store" not in repr(one).lower()


def test_each_input_is_computed_once_per_run(monkeypatch):
    import afts3.forecasts.rules.cross_sectional as cs
    import afts3.forecasts.rules.prices as prices

    counts = {"norm": 0, "cls": 0, "carry": 0}
    real = (prices.normalised_price, prices.asset_class_price, cs.carry_forecast)

    def norm(*a, **k):
        counts["norm"] += 1
        return real[0](*a, **k)

    def cls(*a, **k):
        counts["cls"] += 1
        return real[1](*a, **k)

    def carry(*a, **k):
        counts["carry"] += 1
        return real[2](*a, **k)

    monkeypatch.setattr(prices, "normalised_price", norm)
    monkeypatch.setattr(prices, "asset_class_price", cls)
    monkeypatch.setattr(cs, "carry_forecast", carry)
    classes = {c: CLASSES[c] for c in "ABCDEF"}
    classes["F"] = "y"  # 6 instruments in 2 classes
    universe = _world(1, classes)
    for code in classes:
        for span in (16, 32, 64):
            asset_class_trend(_inputs_of(universe, code), fast_span=span)
    assert counts == {"norm": 6, "cls": 2, "carry": 0}

    for code in classes:
        for span in (90, 90.0, 30):
            cross_sectional_carry(_inputs_of(universe, code), span=span)
    assert counts["carry"] == 12  # 6 instruments x 2 spans (90 and 90.0 are one key)
    for code in classes:  # the class median is computed once per class and span
        median_class_carry(universe, code, 90)
    assert counts["carry"] == 12 and counts["norm"] == 6


def test_keys_of_different_kinds_spans_and_classes_never_collide():
    universe = _world(2)
    for code in ("A", "D"):
        inputs = _inputs_of(universe, code)
        asset_class_trend(inputs, fast_span=16)
        cross_sectional_carry(inputs, span=90)
        cross_sectional_carry(inputs, span=30)
    keys = list(universe._store)
    kinds = {k[0] for k in keys}
    assert kinds == {
        "normalised_price",
        "asset_class_price",
        "carry_forecast",
        "median_class_carry",
    }
    assert ("asset_class_price", "x") in keys and ("asset_class_price", "y") in keys
    assert ("median_class_carry", "x", 90) in keys
    assert ("median_class_carry", "x", 30) in keys


def test_forecasts_equal_those_of_a_fresh_universe_per_call_exactly(monkeypatch):
    # classes of three members (different starts and gaps), two, and one
    universe = _world(3)
    shared = _run_all(universe, fresh=False)
    with monkeypatch.context() as m:  # the oracle stores nothing, in any Universe
        m.setattr(Universe, "once", lambda self, key, compute: compute())
        fresh = _run_all(_world(3), fresh=True)
    assert shared.keys() == fresh.keys()
    for key in fresh:
        pd.testing.assert_series_equal(shared[key], fresh[key], check_exact=True)
    assert any(s.notna().sum() > 100 for s in shared.values())


def test_runs_on_different_data_never_share_a_value(monkeypatch):
    one, two = _world(4), _world(5)
    first = _run_all(one, fresh=False)
    second = _run_all(two, fresh=False)  # after the first run: no value may leak
    with monkeypatch.context() as m:
        m.setattr(Universe, "once", lambda self, key, compute: compute())
        expected = _run_all(_world(5), fresh=True)
    for key in expected:
        pd.testing.assert_series_equal(second[key], expected[key], check_exact=True)
    assert not first[("A", "asset_class_trend", (("fast_span", 16),))].equals(
        second[("A", "asset_class_trend", (("fast_span", 16),))]
    )
    assert one._store.keys() == two._store.keys()
    assert all(one._store[k] is not two._store[k] for k in one._store)


def test_own_value_comes_from_inputs_when_they_differ_from_the_member():
    universe = _world(6)
    member = universe.members["A"]
    cross_sectional_momentum(_inputs_of(universe, "A"), fast_span=16)  # warm the store
    cross_sectional_carry(_inputs_of(universe, "A"), span=90)
    other_vol = VolEstimate(
        member.vol.daily_price_terms() * 2, member.adjusted_price, True, True
    )
    other = RuleInputs(
        member.adjusted_price * 1.5,
        member.current_price,
        other_vol,
        member.carry,
        code="A",
        universe=universe,
    )
    norm = {
        c: normalised_price(m.adjusted_price, m.vol)
        for c, m in universe.members.items()
    }
    own = normalised_price(other.adjusted_price, other.vol)  # not the member's
    cls_price = asset_class_price({c: norm[c] for c in universe.peers("A")})
    want = trend_forecast_of(relative_price(own, cls_price), other, 16)
    got = cross_sectional_momentum(other, fast_span=16)
    pd.testing.assert_series_equal(got, want, check_exact=True)
    assert not got.equals(cross_sectional_momentum(_inputs_of(universe, "A"), 16))

    own_carry = carry_forecast(other, 90)  # not the member's
    median = pd.concat(
        [carry_forecast(universe.members[c], 90) for c in universe.peers("A")],
        axis=1,
        sort=True,
    ).median(axis=1)
    relative = own_carry - median.reindex(own_carry.index).ffill()
    want = relative.mask(relative == 0, np.nan) * 50.0
    got = cross_sectional_carry(other, span=90)
    pd.testing.assert_series_equal(got, want, check_exact=True)
    assert not got.equals(cross_sectional_carry(_inputs_of(universe, "A"), span=90))


def test_no_rule_changes_a_stored_series_or_an_input_in_place(monkeypatch):
    copies: dict[tuple, pd.Series] = {}
    real_once = Universe.once

    def spy(self, key, compute):
        value = real_once(self, key, compute)
        copies.setdefault((id(self), key), value.copy())
        return value

    monkeypatch.setattr(Universe, "once", spy)
    universe = _world(7)
    before = {
        c: (m.adjusted_price.copy(), m.carry.copy())
        for c, m in universe.members.items()
    }
    _run_all(universe, fresh=False)
    assert universe._store
    for key, value in universe._store.items():
        pd.testing.assert_series_equal(
            value, copies[(id(universe), key)], check_exact=True
        )
    for code, (price, carry) in before.items():
        pd.testing.assert_series_equal(universe.members[code].adjusted_price, price)
        pd.testing.assert_frame_equal(universe.members[code].carry, carry)


def test_missing_carry_raises_for_every_instrument_that_asks_and_stores_nothing():
    universe = _world(8)
    m = universe.members["B"]
    members = dict(universe.members)
    members["B"] = RuleInputs(m.adjusted_price, m.current_price, m.vol, None, code="B")
    broken = Universe(members, universe.asset_classes)
    for _ in range(2):
        with pytest.raises(ValueError, match="^cross_sectional_carry rule needs carry"):
            cross_sectional_carry(_inputs_of(broken, "B"), span=90)
        for code in ("A", "C"):  # peers of B: the error names the member
            with pytest.raises(ValueError, match="needs carry data for 'B'"):
                cross_sectional_carry(_inputs_of(broken, code), span=90)
    assert ("median_class_carry", "x", 90) not in broken._store
    # a class without the gap still works
    assert cross_sectional_carry(_inputs_of(broken, "D"), span=90).notna().any()


def test_universe_errors_still_name_the_rule_when_the_store_is_warm():
    universe = _world(9)
    asset_class_trend(_inputs_of(universe, "A"), fast_span=16)
    plain = _inputs_of(universe, "A")
    no_uni = RuleInputs(plain.adjusted_price, plain.current_price, plain.vol, code="A")
    with pytest.raises(ValueError, match="^asset_class_trend rule needs"):
        asset_class_trend(no_uni, fast_span=16)


def test_all_members_of_a_class_get_the_same_peers_in_the_same_order():
    universe = _world(10)
    for cls in set(CLASSES.values()):
        lists = {tuple(universe.peers(c)) for c in CLASSES if CLASSES[c] == cls}
        assert len(lists) == 1


def test_median_class_carry_sort_true_equals_the_old_default_concat():
    # the old call was pd.concat(forecasts, axis=1), which sorted the union of
    # differing dates by default (deprecated: an error here); sort=True says so
    import warnings

    universe = _world(11)
    members = [universe.members[c] for c in universe.peers("A")]
    assert len({m.adjusted_price.index[0] for m in members}) == 3  # different dates
    forecasts = [carry_forecast(m, 90) for m in members]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        old = pd.concat(forecasts, axis=1).median(axis=1)
    new = median_class_carry(universe, "A", 90)
    # same index, order and values; only the index's freq label can differ (the old
    # call kept the first member's, the sorted union has none)
    pd.testing.assert_series_equal(new, old, check_exact=True, check_freq=False)
    assert new.index.is_monotonic_increasing
    assert new.index.equals(old.index)


def test_own_carry_is_recomputed_when_only_the_carry_or_only_the_vol_differs():
    # carry_forecast reads only inputs.carry and inputs.vol
    universe = _world(12)
    m = universe.members["A"]
    cross_sectional_carry(_inputs_of(universe, "A"), span=90)  # warm the store
    bumped = m.carry.assign(carry=m.carry["carry"] + 1.0)
    other_vol = VolEstimate(m.vol.daily_price_terms() * 2, m.adjusted_price, True, True)
    for carry, vol in ((bumped, m.vol), (m.carry, other_vol)):
        inputs = RuleInputs(
            m.adjusted_price, m.current_price, vol, carry, code="A", universe=universe
        )
        own = carry_forecast(inputs, 90)
        median = median_class_carry(universe, "A", 90)
        relative = own - median.reindex(own.index).ffill()
        want = relative.mask(relative == 0, np.nan) * 50.0
        got = cross_sectional_carry(inputs, span=90)
        pd.testing.assert_series_equal(got, want, check_exact=True)
        assert not own.equals(carry_forecast(m, 90))


def test_a_failing_class_price_stores_nothing_and_every_member_gets_the_error():
    universe = _world(13)
    members = dict(universe.members)
    m = members["B"]
    members["B"] = RuleInputs(None, None, m.vol, m.carry, code="B")  # type: ignore
    broken = Universe(members, universe.asset_classes)
    for _ in range(2):
        for code in ("A", "B", "C"):
            with pytest.raises(AttributeError):
                asset_class_trend(_inputs_of(broken, code), fast_span=16)
    assert ("asset_class_price", "x") not in broken._store
    assert ("normalised_price", "B") not in broken._store
    assert asset_class_trend(_inputs_of(broken, "D"), fast_span=16).notna().any()


def test_a_class_named_like_an_instrument_code_does_not_mix_up_values(monkeypatch):
    classes = {"A": "B", "B": "B", "C": "A", "D": "A", "E": "C"}
    universe = _world(14, classes)
    shared = _run_all(universe, fresh=False)
    with monkeypatch.context() as m:
        m.setattr(Universe, "once", lambda self, key, compute: compute())
        fresh = _run_all(_world(14, classes), fresh=True)
    for key in fresh:
        pd.testing.assert_series_equal(shared[key], fresh[key], check_exact=True)
    assert ("asset_class_price", "B") in universe._store
    assert ("normalised_price", "B") in universe._store


def test_cross_sectional_momentum_own_price_needs_both_price_and_vol_to_match():
    universe = _world(15)
    m = universe.members["A"]
    cross_sectional_momentum(_inputs_of(universe, "A"), fast_span=16)  # warm the store
    other_price = m.adjusted_price * 1.5
    other_vol = VolEstimate(m.vol.daily_price_terms() * 2, m.adjusted_price, True, True)
    norm = {
        c: normalised_price(x.adjusted_price, x.vol)
        for c, x in universe.members.items()
    }
    cls_price = asset_class_price({c: norm[c] for c in universe.peers("A")})
    for price, vol in ((other_price, m.vol), (m.adjusted_price, other_vol)):
        inputs = RuleInputs(
            price, m.current_price, vol, m.carry, code="A", universe=universe
        )
        want = trend_forecast_of(
            relative_price(normalised_price(price, vol), cls_price), inputs, 16
        )
        got = cross_sectional_momentum(inputs, fast_span=16)
        pd.testing.assert_series_equal(got, want, check_exact=True)
        assert not got.equals(cross_sectional_momentum(_inputs_of(universe, "A"), 16))


def test_writing_into_a_returned_series_never_changes_the_stored_value():
    universe = _world(16)
    before = cross_sectional_carry(_inputs_of(universe, "A"), span=90)
    median = median_class_carry(universe, "A", 90)
    stored = universe._store[("median_class_carry", "x", 90)].copy()
    median.iloc[:] = 123.0  # write into the returned median
    median.loc[median.index[5]] = -7.0
    once_series = universe.once(("median_class_carry", "x", 90), lambda: median)
    once_series.iloc[:] = 55.0  # and into a Series returned by once
    for series in (median, once_series):
        with pytest.raises(ValueError, match="read-only"):
            series.to_numpy()[0] = 1.0  # pandas 3: a read-only view
        with pytest.raises(ValueError, match="read-only"):
            series.values[0] = 1.0  # noqa: PD011
    pd.testing.assert_series_equal(
        universe._store[("median_class_carry", "x", 90)], stored, check_exact=True
    )
    after = cross_sectional_carry(_inputs_of(universe, "A"), span=90)
    pd.testing.assert_series_equal(after, before, check_exact=True)
    again = median_class_carry(universe, "B", 90)
    pd.testing.assert_series_equal(again, stored, check_exact=True)


def test_compute_forecasts_computes_each_input_once_for_the_whole_run(
    fake_repo, monkeypatch
):
    import afts3.forecasts.rules.cross_sectional as cs
    import afts3.forecasts.rules.prices as prices
    from afts3.backtest.engine import (
        build_universe,
        compute_forecasts,
        prepare_inputs,
    )

    counts = {"norm": 0, "cls": 0, "carry": 0}
    real = (prices.normalised_price, prices.asset_class_price, cs.carry_forecast)

    def counted(name, func):
        def wrapper(*a, **k):
            counts[name] += 1
            return func(*a, **k)

        return wrapper

    monkeypatch.setattr(prices, "normalised_price", counted("norm", real[0]))
    monkeypatch.setattr(prices, "asset_class_price", counted("cls", real[1]))
    monkeypatch.setattr(cs, "carry_forecast", counted("carry", real[2]))
    config = StrategyConfig(
        name="t",
        capital=1e6,
        risk_target=0.2,
        idm=1.0,
        forecast_mode="rules",
        fdm=1.0,
        asset_classes={"AAA": "x", "BBB": "x"},
        instruments={"AAA": {"weight": 0.5}, "BBB": {"weight": 0.5}},
        rules=[
            {"rule": "asset_class_trend", "fast_span": 16},
            {"rule": "cross_sectional_momentum", "fast_span": 16},
            {"rule": "cross_sectional_carry", "span": 90},
        ],
    )
    inputs = prepare_inputs(config, fake_repo)
    universe = build_universe(config, inputs)
    forecasts = compute_forecasts(config, inputs, universe)
    assert set(forecasts) == {"AAA", "BBB"}
    # 2 instruments in one class: one normalised price each, one class price, one
    # carry forecast each (the own value and the median share them)
    assert counts == {"norm": 2, "cls": 1, "carry": 2}
