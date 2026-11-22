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
from afts3.config.models import StrategyConfig
from afts3.forecasts import registry
from afts3.timeseries import align_to_index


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


def test_stages_compose_to_run_backtest(fake_repo):
    cfg = StrategyConfig(
        **{**NONE_CFG, "forecast_mode": "rules"},
        rules=[{"rule": "ewmac", "fast_span": 16}, {"rule": "carry", "span": 5}],
        position_management={"method": "buffering"},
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
