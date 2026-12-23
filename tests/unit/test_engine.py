import numpy as np
import pandas as pd
import pytest

from afts3.analytics.returns import aggregate_returns, perc_returns
from afts3.backtest.engine import (
    build_universe,
    compute_forecasts,
    compute_positions,
    compute_returns,
    manage_positions,
    prepare_inputs,
    run_backtest,
)
from afts3.backtest.synthetic import (
    synthetic_carry,
    synthetic_instrument,
    synthetic_prices,
)
from afts3.config.models import StrategyConfig
from afts3.forecasts import registry
from afts3.timeseries import align_to_index
from tests.fakes import CarryCalendarRepository, FakeRepository


def test_unknown_instrument(fake_repo):
    cfg = StrategyConfig(
        name="x",
        capital=1e6,
        risk_target=0.2,
        instruments={"NOPE": {"weight": 1}},
        forecast_mode="none",
    )
    with pytest.raises(ValueError, match="available"):
        run_backtest(cfg, fake_repo)


NONE_CFG = dict(
    name="t",
    capital=1e6,
    risk_target=0.2,
    idm=1.0,
    forecast_mode="none",
    instruments={"AAA": {"weight": 0.5}, "BBB": {"weight": 0.5}},
)


def test_engine_none_mode_positions_equal_average(fake_repo):
    r = run_backtest(StrategyConfig(**NONE_CFG), fake_repo)
    pd.testing.assert_frame_equal(r.traded_positions, r.average_positions)


def test_engine_union_calendar_and_fx(fake_repo):
    r = run_backtest(StrategyConfig(**NONE_CFG, costs_enabled=False), fake_repo)
    rets = r.instrument_returns
    assert r.portfolio_returns.index.equals(rets.dropna(how="all").index)
    only_a = rets["AAA"].notna() & rets["BBB"].isna()
    assert only_a.any()
    pd.testing.assert_series_equal(
        r.portfolio_returns[only_a], rets["AAA"][only_a], check_names=False
    )
    b = fake_repo.daily_prices("BBB")
    expected_b = perc_returns(
        r.traded_positions["BBB"].reindex(b.index),
        b["adjusted"],
        align_to_index(fake_repo.fx_rate("EUR"), b.index),
        5,
        1e6,
    )
    pd.testing.assert_series_equal(
        rets["BBB"].dropna(),
        expected_b.dropna(),
        check_names=False,
        check_freq=False,
    )


def test_engine_leading_nans(fake_repo):
    r = run_backtest(StrategyConfig(**NONE_CFG), fake_repo)
    assert r.positions.iloc[0].isna().all()
    assert not r.portfolio_returns.isna().any()


def test_costs_disabled_equals_gross(fake_repo):
    r = run_backtest(StrategyConfig(**NONE_CFG, costs_enabled=False), fake_repo)
    a = fake_repo.daily_prices("AAA")
    gross = perc_returns(
        r.traded_positions["AAA"].reindex(a.index),
        a["adjusted"],
        pd.Series(1.0, a.index),
        10,
        1e6,
    )
    pd.testing.assert_series_equal(
        r.instrument_returns["AAA"].dropna(),
        gross.dropna(),
        check_names=False,
        check_freq=False,
    )


def test_costs_reduce_returns(fake_repo):
    gross = run_backtest(StrategyConfig(**NONE_CFG, costs_enabled=False), fake_repo)
    net = run_backtest(StrategyConfig(**NONE_CFG), fake_repo)
    assert net.portfolio_returns.sum() < gross.portfolio_returns.sum()


def test_rules_mode_buffering_and_stats(fake_repo):
    cfg = StrategyConfig(
        **{**NONE_CFG, "forecast_mode": "rules"},
        rules=[
            {"rule": "ewmac", "fast_span": 16},
            {"rule": "ewmac", "fast_span": 32},
        ],
        position_management={"method": "buffering"},
    )
    r = run_backtest(cfg, fake_repo)
    assert r.forecasts is not None and list(r.forecasts.columns) == ["AAA", "BBB"]
    assert r.forecasts.abs().max().max() <= 20
    assert not r.traded_positions["AAA"].equals(r.positions["AAA"])
    assert set(r.stats) == {"AAA", "BBB", "aggregate"}
    assert set(r.vols) == {"AAA", "BBB"}


def test_trend_filter_long_only_no_negative_positions(fake_repo):
    cfg = StrategyConfig(**{**NONE_CFG, "forecast_mode": "trend_filter_long_only"})
    r = run_backtest(cfg, fake_repo)
    assert (r.positions.dropna(how="all").fillna(0) >= 0).all().all()


def test_carry_rule_runs_on_union_index(fake_repo):
    cfg = StrategyConfig(
        **{**NONE_CFG, "forecast_mode": "rules"},
        rules=[{"rule": "carry", "span": 5}],
    )
    r = run_backtest(cfg, fake_repo)
    assert r.forecasts is not None and r.forecasts["AAA"].notna().any()


CARRY_CFG = {
    **NONE_CFG,
    "forecast_mode": "rules",
    "rules": [{"rule": "carry", "span": 5}],
}


def test_unbuffered_carry_holds_position_over_carry_only_dates():
    from tests.fakes import CarryCalendarRepository

    repo = CarryCalendarRepository()
    r = run_backtest(StrategyConfig(**CARRY_CFG), repo)
    for code in ("AAA", "BBB"):
        prices = repo.daily_prices(code).index
        held = r.traded_positions[code]
        carry_only = repo.carry(code).index.difference(prices)
        assert len(carry_only) > 0
        first = held.first_valid_index()
        rets = r.instrument_returns[code].reindex(prices)
        assert not rets[prices > first].isna().any(), code
        working = held.index[held.index.isin(prices.union(carry_only))]
        previous = held.reindex(working).shift(1)
        late = carry_only[carry_only > first]
        pd.testing.assert_series_equal(held[late], previous[late], check_names=False)


def test_buffered_carry_result_unchanged():
    from tests.fakes import CarryCalendarRepository

    cfg = StrategyConfig(**CARRY_CFG, position_management={"method": "buffering"})
    r = run_backtest(cfg, CarryCalendarRepository())
    assert r.portfolio_returns.count() == 299
    assert r.portfolio_returns.sum() == pytest.approx(0.04867060289701927, rel=1e-12)
    assert r.traded_positions.sum().sum() == 467925.0
    assert r.instrument_returns.notna().sum().to_dict() == {"AAA": 298, "BBB": 298}


def test_missing_instrument_currency_is_an_error(fake_repo):
    table = fake_repo._catalogue
    table.loc[table["instrument_code"] == "BBB", "currency"] = None
    with pytest.raises(ValueError, match="currency for 'BBB'"):
        run_backtest(StrategyConfig(**NONE_CFG), fake_repo)


@pytest.fixture
def temp_rule():
    """Register ``_test_`` rules for one test and remove them afterwards."""
    names = []

    def add(name, func, needs=()):
        registry.register(name, needs=needs)(func)
        names.append(name)

    yield add
    for name in names:
        registry._unregister(name)


def _rule_cfg(rule, **changes):
    return StrategyConfig(
        **{**NONE_CFG, "forecast_mode": "rules", "fdm": 1.0, **changes},
        rules=[{"rule": rule}],
    )


def test_universe_rule_receives_universe(fake_repo, temp_rule):
    def peers(inputs):
        count = len(inputs.universe.peers(inputs.code))
        return pd.Series(float(count), index=inputs.adjusted_price.index)

    temp_rule("_test_peers", peers, needs=("universe",))
    fake_repo._catalogue["asset_class"] = "x"  # catalogue class, no override
    for overrides, expected in (({}, 2.0), ({"BBB": "y"}, 1.0)):
        cfg = _rule_cfg("_test_peers", asset_classes=overrides)
        r = run_backtest(cfg, fake_repo)
        for code in ("AAA", "BBB"):
            column = r.forecasts[code].dropna()
            assert len(column) > 0 and (column == expected).all()


def test_universe_rule_needs_asset_class(fake_repo, temp_rule):
    temp_rule(
        "_test_peers",
        lambda inputs: inputs.adjusted_price,
        needs=("universe",),
    )
    with pytest.raises(ValueError, match="'AAA'.*asset_classes"):
        run_backtest(_rule_cfg("_test_peers"), fake_repo)


def test_no_universe_unless_a_rule_needs_it(fake_repo):
    cfg = _rule_cfg("ewmac", asset_classes={"AAA": "x"})
    assert build_universe(cfg, prepare_inputs(cfg, fake_repo)) is None


@pytest.mark.parametrize(
    "management",
    [{"method": "buffering"}, {"method": "dynamic_optimisation"}],
)
def test_stages_compose_to_run_backtest(fake_repo, management):
    cfg = StrategyConfig(
        **{**NONE_CFG, "forecast_mode": "rules"},
        rules=[{"rule": "ewmac", "fast_span": 16}, {"rule": "carry", "span": 5}],
        position_management=management,
    )
    inputs = prepare_inputs(cfg, fake_repo)
    universe = build_universe(cfg, inputs)
    forecasts = compute_forecasts(cfg, inputs, universe)
    positions = compute_positions(cfg, inputs, forecasts)
    held = manage_positions(cfg, inputs, positions)
    returns = compute_returns(cfg, inputs, held)
    r = run_backtest(cfg, fake_repo)
    for code in cfg.instruments:
        for stage, column in (
            (positions, r.positions),
            (held, r.traded_positions),
            (returns, r.instrument_returns),
        ):
            pd.testing.assert_series_equal(
                stage[code],
                column[code].reindex(stage[code].index),
                check_freq=False,
                check_names=False,
            )
    portfolio = aggregate_returns(pd.concat(returns, axis=1, sort=True))
    pd.testing.assert_series_equal(portfolio, r.portfolio_returns)


def test_compute_forecasts_empty_unless_rules_mode(fake_repo):
    cfg = StrategyConfig(**NONE_CFG)
    assert compute_forecasts(cfg, prepare_inputs(cfg, fake_repo), None) == {}


def test_forecast_on_foreign_index_is_aligned(fake_repo, temp_rule):
    def wide(inputs):
        idx = inputs.adjusted_price.index
        extra = idx.union(idx + pd.Timedelta(hours=12))
        return pd.Series(10.0, index=extra)

    temp_rule("_test_wide", wide)
    cfg = _rule_cfg("_test_wide", costs_enabled=False)
    inputs = prepare_inputs(cfg, fake_repo)
    forecasts = compute_forecasts(cfg, inputs, None)
    positions = compute_positions(cfg, inputs, forecasts)
    r = run_backtest(cfg, fake_repo)
    for code in ("AAA", "BBB"):
        prices = fake_repo.daily_prices(code).index
        assert not forecasts[code].index.equals(prices)
        assert positions[code].index.equals(prices)
        assert r.instrument_returns[code].dropna().index.isin(prices).all()
    assert not r.portfolio_returns.isna().any()


def _rules_cfg(**changes):
    return StrategyConfig(
        **{**NONE_CFG, "forecast_mode": "rules", "fdm": 1.0, **changes},
        rules=[{"rule": "ewmac", "fast_span": 16}, {"rule": "ewmac", "fast_span": 32}],
    )


def _optimised(**management):
    return _rules_cfg(
        capital=1e5,
        position_management={"method": "dynamic_optimisation", **management},
    )


@pytest.mark.parametrize("method", ["none", "buffering"])
def test_round_positions_rounds_every_method(fake_repo, method):
    base = _rules_cfg(position_management={"method": method})
    plain = run_backtest(base, fake_repo)
    rounded = run_backtest(base.with_updates(round_positions=True), fake_repo)
    if method == "none":  # buffering already returns whole contracts
        assert (plain.traded_positions.dropna() % 1 != 0).any().any()
        assert not rounded.portfolio_returns.equals(plain.portfolio_returns)
    pd.testing.assert_frame_equal(
        rounded.traded_positions, plain.traded_positions.round()
    )
    pd.testing.assert_frame_equal(rounded.positions, plain.positions)


def test_round_positions_default_keeps_results(fake_repo):
    cfg = _rules_cfg(position_management={"method": "none"})
    assert cfg.round_positions is False
    inputs = prepare_inputs(cfg, fake_repo)
    positions = compute_positions(cfg, inputs, compute_forecasts(cfg, inputs, None))
    held = run_backtest(cfg, fake_repo).traded_positions
    assert (held.dropna() % 1 != 0).any().any()
    for code in cfg.instruments:
        pd.testing.assert_series_equal(
            held[code].dropna(),
            positions[code].dropna(),
            check_names=False,
            check_freq=False,
        )


def test_round_positions_after_buffering_rounds_a_fractional_band_value(fake_repo):
    cfg = _rules_cfg(position_management={"method": "buffering"})
    inputs = prepare_inputs(cfg, fake_repo)
    positions = {c: pd.Series(2.4, index=i.adjusted.index) for c, i in inputs.items()}
    # the band (10% of ~1000 contracts) is wide, so buffering keeps the first 2.4
    for code, column in manage_positions(cfg, inputs, positions).items():
        assert (column == 2.4).all(), code
    rounded = cfg.with_updates(round_positions=True)
    for code, column in manage_positions(rounded, inputs, positions).items():
        assert (column == 2.0).all(), code


def test_dynamic_optimisation_positions_are_whole_and_on_union(fake_repo):
    r = run_backtest(_optimised(), fake_repo)
    held = r.traded_positions
    union = fake_repo.daily_prices("AAA").index.union(
        fake_repo.daily_prices("BBB").index
    )
    assert held.index.equals(union)
    assert held.notna().all().all()
    assert (held == held.round()).all().all()
    assert (held.iloc[0] == 0).all()
    assert (held != 0).any().all()


class _OneInstrumentCarryOnly(CarryCalendarRepository):
    """Only AAA has carry-only dates (Saturdays); BBB's carry is on its price dates."""

    def carry(self, code):
        if code == "BBB":
            return FakeRepository.carry(self, code)
        return super().carry(code)


def test_optimiser_with_carry_rule_holds_over_carry_only_dates():
    repo = _OneInstrumentCarryOnly()
    cfg = _optimised().with_updates(rules=[{"rule": "carry", "span": 5}])
    inputs = prepare_inputs(cfg, repo)
    positions = compute_positions(cfg, inputs, compute_forecasts(cfg, inputs, None))
    prices = inputs["AAA"].adjusted.index
    carry_only = positions["AAA"].index.difference(prices)
    assert len(carry_only) > 0 and positions["BBB"].index.equals(
        inputs["BBB"].adjusted.index
    )
    with_rows = manage_positions(cfg, inputs, positions)
    priced = {
        code: column[column.index.isin(prices)] for code, column in positions.items()
    }
    without = manage_positions(cfg, inputs, priced)
    on_prices = with_rows["AAA"].index.isin(prices)
    for code in cfg.instruments:
        pd.testing.assert_series_equal(
            with_rows[code][on_prices],
            without[code].reindex(prices),
            check_freq=False,
            check_names=False,
        )
    assert (without["AAA"] != 0).any()


class _Truncated:
    """A repository whose daily prices stop after ``end`` (FX and carry are kept)."""

    def __init__(self, repo, end):
        self._repo, self._end = repo, pd.Timestamp(end)

    def __getattr__(self, name):
        return getattr(self._repo, name)

    def daily_prices(self, code):
        frame = self._repo.daily_prices(code)
        return frame[frame.index <= self._end]


def test_plain_optimiser_is_causal(fake_repo):
    cfg = _optimised()
    full = run_backtest(cfg, fake_repo).traded_positions
    end = full.index[200]
    short = run_backtest(cfg, _Truncated(fake_repo, end)).traded_positions
    assert len(short) > 150
    pd.testing.assert_frame_equal(short, full.loc[short.index], check_freq=False)


class _LateVolJump(FakeRepository):
    """Prices swing violently after day 250, so the final vol is huge."""

    def daily_prices(self, code):
        frame = super().daily_prices(code)
        step = frame["adjusted"].diff().fillna(0.0)
        step[250:] *= 20
        price = 100 + step.cumsum()
        return pd.DataFrame({"adjusted": price, "current": price}, index=frame.index)


def test_cost_penalty_sees_final_vol():
    """NOTE-015: costs are deflated by the final vol, so the penalty looks ahead."""
    cfg = _optimised(cost_multiplier=10).with_updates(
        instruments={"AAA": {"cost_per_contract": 5}, "BBB": {"cost_per_contract": 5}}
    )
    repo = _LateVolJump()
    full = run_backtest(cfg, repo).traded_positions
    end = full.index[240]
    short = run_backtest(cfg, _Truncated(repo, end)).traded_positions
    before = full.loc[short.index]
    assert (before != short).any().any()
    plain = cfg.with_updates(position_management={"cost_multiplier": 0})
    full0 = run_backtest(plain, repo).traded_positions
    short0 = run_backtest(plain, _Truncated(repo, end)).traded_positions
    pd.testing.assert_frame_equal(short0, full0.loc[short0.index], check_freq=False)


def test_missing_cost_with_penalty(fake_repo):
    fake_repo._catalogue["cost_per_contract"] = None
    cfg = _optimised(cost_multiplier=1)
    with pytest.raises(ValueError, match="cost_per_contract"):
        run_backtest(cfg.with_updates(costs_enabled=False), fake_repo)
    free = _optimised().with_updates(costs_enabled=False)
    assert run_backtest(free, fake_repo).traded_positions.notna().all().all()


def test_costs_disabled_keeps_the_penalty(fake_repo):
    cfg = _optimised(cost_multiplier=10).with_updates(
        instruments={"AAA": {"cost_per_contract": 5}, "BBB": {"cost_per_contract": 5}}
    )
    on = run_backtest(cfg, fake_repo).traded_positions
    off = run_backtest(cfg.with_updates(costs_enabled=False), fake_repo)
    pd.testing.assert_frame_equal(off.traded_positions, on)
    free = run_backtest(
        cfg.with_updates(position_management={"cost_multiplier": 0}), fake_repo
    ).traded_positions
    assert (on != 0).any().all() and not free.equals(on)


class _Early(FakeRepository):
    """All data before the optimiser's 2000-01-01 start."""

    def daily_prices(self, code):
        frame = super().daily_prices(code)
        return frame.set_axis(frame.index - pd.DateOffset(years=30))

    def fx_rate(self, currency):
        rate = super().fx_rate(currency)
        return rate.set_axis(rate.index - pd.DateOffset(years=30))


def test_no_dates_after_start():
    with pytest.raises(ValueError, match="2000-01-01"):
        run_backtest(_optimised(), _Early())


class _InteriorNaNPrice(FakeRepository):
    """AAA has no current price on one day (as US5 does 205 times)."""

    GAP = 150

    def daily_prices(self, code):
        frame = super().daily_prices(code)
        if code == "AAA":
            frame.iloc[self.GAP, frame.columns.get_loc("current")] = float("nan")
        return frame


def test_interior_nan_price_does_not_liquidate():
    """BUG-025: a gap holds the last known price instead of zeroing the position."""
    repo = _InteriorNaNPrice()
    held = run_backtest(_optimised(), repo).traded_positions["AAA"]
    gap = repo.daily_prices("AAA").index[repo.GAP]
    after = held.index[held.index > gap][0]
    assert held[gap] != 0
    assert held[after] != 0 and abs(held[after] - held[gap]) < 0.5 * abs(held[gap])


class _NaNLastPrice(FakeRepository):
    """AAA has no current price on its last day, so its final vol is NaN."""

    def daily_prices(self, code):
        frame = super().daily_prices(code)
        if code == "AAA":
            frame.iloc[-1, frame.columns.get_loc("current")] = float("nan")
        return frame


def _held_by_stages(config, repo):
    """``manage_positions``' output, without ``compute_returns``."""
    inputs = prepare_inputs(config, repo)
    universe = build_universe(config, inputs)
    forecasts = compute_forecasts(config, inputs, universe)
    positions = compute_positions(config, inputs, forecasts)
    return manage_positions(config, inputs, positions)


def test_nan_last_price_without_penalty_still_trades():
    """The optimiser trades without a penalty when the final vol is NaN."""
    held = _held_by_stages(_optimised(), _NaNLastPrice())
    assert all((series != 0).any() for series in held.values())


def test_compute_returns_raises_on_nan_final_vol():
    cfg = _optimised()
    assert cfg.costs_enabled
    repo = _NaNLastPrice()
    inputs = prepare_inputs(cfg, repo)
    held = _held_by_stages(cfg, repo)
    with pytest.raises(ValueError, match=r"'AAA'.*cost_per_contract.*final vol"):
        compute_returns(cfg, inputs, held)
    free = compute_returns(cfg.with_updates(costs_enabled=False), inputs, held)
    assert free["AAA"].notna().any()  # costs off: no deflated cost, no error


def test_nan_costs_with_penalty_raise():
    cfg = _optimised(cost_multiplier=10)
    # stop at manage_positions: the optimiser's own guard (`_unit_cost`), not the one
    # of `compute_returns`
    with pytest.raises(ValueError, match=r"'AAA'.*cost_multiplier is 10.*cost_per"):
        _held_by_stages(cfg, _NaNLastPrice())


def test_tracking_error_buffer_trades_less(fake_repo):
    def traded(buffer):
        held = run_backtest(_optimised(tracking_error_buffer=buffer), fake_repo)
        return held.traded_positions.diff().abs().sum().sum()

    assert traded(0.05) < traded(0.0)


class _ShortCalendar(FakeRepository):
    """Prices on 1999-12-24 to 2000-01-03: dates after the start, but the weekly
    grid (7-day bins from the first price) has no bin from 2000-01-01 on."""

    DAYS = pd.DatetimeIndex(
        ["1999-12-24", "1999-12-27", "1999-12-28", "1999-12-29", "1999-12-30"]
        + ["1999-12-31", "2000-01-03"],
        name="date",
    )

    def daily_prices(self, code):
        return super().daily_prices(code).iloc[: len(self.DAYS)].set_axis(self.DAYS)

    def fx_rate(self, currency):
        rate = super().fx_rate(currency)
        return rate.set_axis(rate.index - pd.DateOffset(years=30))


def test_no_covariance_grid_is_a_dates_error():
    with pytest.raises(ValueError, match="2000-01-01"):
        run_backtest(_optimised(), _ShortCalendar())


class _EndedThenStarted(FakeRepository):
    """From 2000: AAA ends, BBB starts more than 3 weeks later, CCC spans both."""

    def __init__(self):
        super().__init__()
        rng = np.random.default_rng(8)
        for code, start, periods in (
            ("AAA", "2000-01-03", 300),
            ("BBB", "2001-06-04", 300),
            ("CCC", "2000-01-03", 700),
        ):
            days = pd.DatetimeIndex(
                pd.bdate_range(start, periods=periods).to_numpy(), name="date"
            )
            price = 100 + np.cumsum(rng.normal(0, 1, periods))
            self._daily[code] = pd.DataFrame(
                {"adjusted": price, "current": price.copy()}, index=days
            )
        self._eur = pd.Series(1.1, index=self._daily["BBB"].index[::2], name="rate")
        self._eur.index.name = "date"
        self._catalogue = pd.DataFrame(
            {
                "instrument_code": ["AAA", "BBB", "CCC"],
                "currency": ["USD", "EUR", "USD"],
                "multiplier": [10.0, 5.0, 10.0],
                "cost_per_contract": [1.0, 2.0, 1.0],
            }
        )


def test_instrument_that_ended_does_not_freeze_the_others():
    """BUG-026: AAA's end must not stop BBB (a newcomer) from being held."""
    cfg = _optimised().with_updates(
        instruments={
            "AAA": {"weight": 1 / 3},
            "BBB": {"weight": 1 / 3},
            "CCC": {"weight": 1 / 3},
        }
    )
    repo = _EndedThenStarted()
    held = run_backtest(cfg, repo).traded_positions
    bbb_start = repo.daily_prices("BBB").index[0]
    assert repo.daily_prices("AAA").index[-1] < bbb_start - pd.Timedelta(weeks=3)
    after = held.loc[held.index >= bbb_start + pd.Timedelta(weeks=12)]
    assert (after["BBB"] != 0).any()
    assert (after.diff().abs().sum(axis=1) > 0).sum() > 5


class SyntheticRepository(FakeRepository):
    """AAA and CCC (USD, 10 and 20), VIX_C1/VIX_C2 (one catalogue record VIX)."""

    def __init__(self, multipliers=(10.0, 20.0)):
        super().__init__()
        rng = np.random.default_rng(9)
        days = pd.DatetimeIndex(
            pd.bdate_range("2020-01-01", periods=300).to_numpy(), name="date"
        )
        self._daily = {}
        for code, first in (("AAA", 0), ("CCC", 20), ("VIX_C1", 0), ("VIX_C2", 5)):
            price = 100 + np.cumsum(rng.normal(0, 1, len(days) - first))
            self._daily[code] = pd.DataFrame(
                {"adjusted": price, "current": price + 0.5},
                index=days[first:],
            )
        self._catalogue = pd.DataFrame(
            {
                "instrument_code": ["AAA", "CCC", "VIX"],
                "currency": ["USD", "USD", "USD"],
                "multiplier": [multipliers[0], multipliers[1], 1000.0],
                "cost_per_contract": [1.0, 2.0, 3.0],
                "asset_class": ["Bond", "Bond", "Vol"],
            }
        )


def _synth_cfg(components, code="AAA_CCC", cost=1.5, **changes):
    return StrategyConfig(
        **{
            "name": "rv",
            "capital": 1e6,
            "risk_target": 0.1,
            "instruments": {
                code: {
                    "weight": 1,
                    **({} if cost is None else {"cost_per_contract": cost}),
                }
            },
            "forecast_mode": "rules",
            "rules": [{"rule": "carry", "span": 5}],
            "vol": {"use_perc_returns": False},
            "synthetic": {
                code: {"components": [{"code": c, "ratio": r} for c, r in components]}
            },
            **changes,
        }
    )


def test_synthetic_inputs_match_pure_functions():
    repo = SyntheticRepository()
    pairs = [("AAA", -1.0), ("CCC", 1.5)]
    item = prepare_inputs(_synth_cfg(pairs), repo)["AAA_CCC"]
    adjusted = {c: repo.daily_prices(c)["adjusted"] for c, _ in pairs}
    current = {c: repo.daily_prices(c)["current"] for c, _ in pairs}
    prices = synthetic_prices(adjusted, current, pairs, code="AAA_CCC")
    pd.testing.assert_series_equal(item.adjusted, prices["adjusted"])
    pd.testing.assert_series_equal(item.current, prices["current"])
    carry = synthetic_carry(
        {c: repo.carry(c) for c, _ in pairs}, pairs, prices.index, code="AAA_CCC"
    )
    pd.testing.assert_frame_equal(item.carry, carry)
    catalogue = repo.catalogue()
    expected = synthetic_instrument(
        "AAA_CCC", [(catalogue.get(c), r) for c, r in pairs]
    )
    assert item.instrument == expected
    assert item.multiplier == 10.0  # the base's
    assert item.cost_per_contract == 1.5
    assert (item.fx == 1.0).all()
    assert item.adjusted.index[0] == repo.daily_prices("CCC").index[0]


def test_synthetic_start_cuts_the_adjusted_price():
    cfg = _synth_cfg([("AAA", -1.0), ("CCC", 1.5)]).with_updates(
        synthetic={"AAA_CCC": {"start": "2020-06-01"}}
    )
    item = prepare_inputs(cfg, SyntheticRepository())["AAA_CCC"]
    assert item.adjusted.index[0] >= pd.Timestamp("2020-06-01")


def test_synthetic_code_shadowing_catalogue_raises():
    with pytest.raises(ValueError, match="VIX.*catalogue"):
        prepare_inputs(
            _synth_cfg([("AAA", -1.0), ("CCC", 1.5)], code="VIX"), SyntheticRepository()
        )


def test_unknown_instrument_message_lists_synthetic_codes():
    cfg = _synth_cfg([("AAA", -1.0), ("CCC", 1.5)])
    cfg = StrategyConfig.model_validate(
        {**cfg.model_dump(), "instruments": {"NOPE": {"weight": 1}}}
    )
    with pytest.raises(ValueError, match="AAA_CCC"):
        prepare_inputs(cfg, SyntheticRepository())


def test_vix_series_components_resolve():
    repo = SyntheticRepository()
    for first in ("VIX_C1", "VIX_C2"):
        other = "VIX_C2" if first == "VIX_C1" else "VIX_C1"
        item = prepare_inputs(_synth_cfg([(first, -1.0), (other, 1.0)]), repo)[
            "AAA_CCC"
        ]
        assert item.multiplier == 1000.0
        assert item.instrument.asset_class == "Vol"


def test_unknown_component_raises():
    with pytest.raises(KeyError, match="NOPE"):
        prepare_inputs(
            _synth_cfg([("AAA", -1.0), ("NOPE", 1.0)]), SyntheticRepository()
        )


def test_synthetic_base_without_multiplier_raises():
    repo = SyntheticRepository(multipliers=(float("nan"), 20.0))
    with pytest.raises(ValueError, match="multiplier"):
        prepare_inputs(_synth_cfg([("AAA", -1.0), ("CCC", 1.5)]), repo)
    # the config can supply it
    cfg = _synth_cfg([("AAA", -1.0), ("CCC", 1.5)])
    cfg = StrategyConfig.model_validate(
        {
            **cfg.model_dump(),
            "instruments": {
                "AAA_CCC": {"weight": 1, "multiplier": 7, "cost_per_contract": 1}
            },
        }
    )
    assert prepare_inputs(cfg, repo)["AAA_CCC"].multiplier == 7.0


def test_synthetic_without_cost_raises_when_costs_enabled():
    repo = SyntheticRepository()
    cfg = _synth_cfg([("AAA", -1.0), ("CCC", 1.5)], cost=None)
    inputs = prepare_inputs(cfg, repo)
    assert inputs["AAA_CCC"].cost_per_contract is None
    with pytest.raises(ValueError, match="cost_per_contract.*AAA_CCC"):
        run_backtest(cfg, repo)
    free = run_backtest(cfg.with_updates(costs_enabled=False), repo)
    assert free.portfolio_returns.notna().any()


def test_synthetic_backtest_runs_with_ordinary_instrument():
    cfg = _synth_cfg([("AAA", -1.0), ("CCC", 1.5)])
    cfg = StrategyConfig.model_validate(
        {
            **cfg.model_dump(),
            "instruments": {
                "AAA_CCC": {"weight": 0.5, "cost_per_contract": 1.5},
                "AAA": {"weight": 0.5},
            },
        }
    )
    repo = SyntheticRepository()
    result = run_backtest(cfg, repo)
    assert {"AAA_CCC", "AAA"} <= set(result.instrument_returns.columns)
    alone = run_backtest(
        _synth_cfg([("AAA", -1.0), ("CCC", 1.5)]).with_updates(
            instruments={"AAA": {"weight": 0.5}}
        ),
        repo,
    )
    pd.testing.assert_series_equal(
        result.instrument_returns["AAA"].dropna(),
        alone.instrument_returns["AAA"].dropna(),
    )


def test_universe_rule_needs_explicit_class_for_a_synthetic(temp_rule):
    # I1: a synthetic must not join its base's asset class by default
    temp_rule("_test_peers", lambda inputs: inputs.adjusted_price, needs=("universe",))
    repo = SyntheticRepository()
    base = _synth_cfg([("AAA", -1.0), ("CCC", 1.5)], forecast_mode="rules").model_dump()
    cfg = StrategyConfig.model_validate(
        {
            **base,
            "rules": [{"rule": "_test_peers"}],
            "fdm": 1.0,
            "instruments": {
                "AAA_CCC": {"weight": 0.5, "cost_per_contract": 1.5},
                "AAA": {"weight": 0.5},
            },
        }
    )
    with pytest.raises(ValueError, match="'AAA_CCC'.*asset_classes"):
        run_backtest(cfg, repo)
    ok = cfg.with_updates(asset_classes={"AAA_CCC": "Spread"})
    universe = build_universe(ok, prepare_inputs(ok, repo))
    assert "AAA_CCC" not in universe.peers("AAA")


def test_synthetic_code_resolving_to_a_series_raises():
    # M6: VIX_C2 is a data series that the catalogue resolves to VIX
    with pytest.raises(ValueError, match="VIX_C2.*catalogue"):
        prepare_inputs(
            _synth_cfg([("AAA", -1.0), ("CCC", 1.5)], code="VIX_C2"),
            SyntheticRepository(),
        )


def test_unused_synthetic_definition_is_checked():
    # M8: an entry not listed under instruments is still validated
    cfg = _synth_cfg([("AAA", -1.0), ("CCC", 1.5)]).with_updates(
        synthetic={
            "UNUSED": {
                "components": [
                    {"code": "AAA", "ratio": 1},
                    {"code": "NOPE", "ratio": 1},
                ]
            }
        }
    )
    with pytest.raises(KeyError, match="NOPE"):
        prepare_inputs(cfg, SyntheticRepository())
