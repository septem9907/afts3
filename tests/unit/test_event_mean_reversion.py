import math

import numpy as np
import pandas as pd
import pytest

from afts3.backtest.event.mean_reversion import (
    MeanReversionSettings,
    mr_orders,
    prepare_mean_reversion,
    run_mean_reversion,
)
from afts3.backtest.event.orders import ListOfOrders, OrderType, Trade
from afts3.backtest.event.pnl import perc_returns_from_trades, trades_frame
from afts3.backtest.event.simulator import Bar
from afts3.risk.volatility import VolEstimate

TICK = 0.25
GOOD = dict(multiplier=5, commission=0.6, spread=0.25, tick_size=0.25)
POSITIVE = ["multiplier", "tick_size", "weight", "capital", "risk_target", "idm"]
NON_NEGATIVE = ["commission", "spread"]


# ------------------------------------------------------------------ settings
@pytest.mark.parametrize("bad", [0, -1, math.nan, math.inf])
@pytest.mark.parametrize("field", POSITIVE)
def test_settings_validation_positive_fields(field, bad):
    with pytest.raises(ValueError, match=field):
        MeanReversionSettings(**{**GOOD, field: bad})


@pytest.mark.parametrize("bad", [-1, math.nan, math.inf])
@pytest.mark.parametrize("field", NON_NEGATIVE)
def test_settings_validation_non_negative_fields(field, bad):
    with pytest.raises(ValueError, match=field):
        MeanReversionSettings(**{**GOOD, field: bad})


def test_settings_accept_zero_costs_and_defaults():
    settings = MeanReversionSettings(**{**GOOD, "commission": 0, "spread": 0})
    assert (settings.weight, settings.capital) == (0.5, 100_000)
    assert (settings.risk_target, settings.idm) == (0.2, 1.4)


# -------------------------------------------------------------------- orders
def bar(price, position=0, equilibrium=100.0, price_vol=4.0, average_position=2.0):
    return Bar(
        date=pd.Timestamp("2020-01-02 10:00"),
        price=price,
        position=position,
        values={
            "equilibrium": equilibrium,
            "price_vol": price_vol,
            "average_position": average_position,
        },
    )


def summary(orders):
    return [(o.order_type, o.qty, o.limit_price) for o in orders]


def test_mr_orders_two_limits_hand_value():
    orders = mr_orders(bar(100.0), TICK)
    assert isinstance(orders, ListOfOrders)
    assert summary(orders) == [
        (OrderType.LIMIT, 1, 97.75),
        (OrderType.LIMIT, -1, 102.25),
    ]


def test_mr_orders_market_when_two_away():
    # price 92: forecast 18.6, optimal 3.72 contracts
    orders = mr_orders(bar(92.0), TICK)
    assert len(orders) == 1 and orders[0].order_type == OrderType.MARKET
    assert orders[0].qty == 4
    # holding 3: 0.72 contracts away, so limits for 4 and for 2 contracts
    orders = mr_orders(bar(92.0, position=3), TICK)
    assert summary(orders) == [
        (OrderType.LIMIT, 1, 91.5),
        (OrderType.LIMIT, -1, 95.75),
    ]


def test_forecast_beyond_cap_drops_limits():
    # average position 2: the cap (forecast 20) is 4 contracts
    long = mr_orders(bar(88.0, position=4), TICK)  # forecast 27.9
    assert len(long) == 1 and long[0].qty == -1
    assert long[0].order_type == OrderType.LIMIT
    short = mr_orders(bar(112.0, position=-4), TICK)  # forecast -27.9
    assert len(short) == 1 and short[0].qty == 1
    assert short[0].order_type == OrderType.LIMIT


def test_coinciding_limits_are_not_posted():
    # tick 10: both limits (97.85, 102.15) round to 100 (BUG-030)
    assert list(mr_orders(bar(100.0), 10.0)) == []
    # with a two-contract gap the market-order rule still works
    orders = mr_orders(bar(92.0), 10.0)
    assert len(orders) == 1 and orders[0].order_type == OrderType.MARKET


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
@pytest.mark.parametrize("name", ["equilibrium", "price_vol", "average_position"])
def test_no_orders_without_valid_inputs_non_finite(name, bad):
    assert mr_orders(bar(100.0), TICK)  # the base case does post orders
    values = {"equilibrium": 100.0, "price_vol": 4.0, "average_position": 2.0}
    values[name] = bad
    assert list(mr_orders(bar(100.0, **values), TICK)) == []


@pytest.mark.parametrize(
    "name, bad",
    [("price_vol", 0.0), ("price_vol", -1.0)]
    + [("average_position", 0.0), ("average_position", -1.0)],
)
def test_no_orders_without_valid_inputs_non_positive(name, bad):
    assert list(mr_orders(bar(100.0, **{name: bad}), TICK)) == []


# ---------------------------------------------------------------- the run
def make_market(days=400, seed=3):
    """Hourly random walk; the daily price is the last hourly price of the day."""
    rng = np.random.default_rng(seed)
    index = pd.date_range("2019-01-01", periods=days * 24, freq="h")
    hourly = pd.Series(100 + np.cumsum(rng.normal(0, 0.25, len(index))), index=index)
    daily_price = hourly.resample("D").last()
    daily = pd.DataFrame({"adjusted": daily_price, "current": daily_price})
    return daily, hourly


SETTINGS = MeanReversionSettings(
    multiplier=200, commission=0.6, spread=0.25, tick_size=0.25
)


def fx_for(daily):
    return pd.Series(1.0, index=daily.index)


def run(daily, hourly, settings=SETTINGS):
    inputs = prepare_mean_reversion(daily, hourly, fx_for(daily), settings)
    return run_mean_reversion(inputs)


def test_run_trades_and_shapes():
    daily, hourly = make_market()
    result = run(daily, hourly)
    assert len(result.trades) > 50
    assert list(result.trades.columns) == ["qty", "price"]
    assert result.trades["qty"].dtype == np.int64
    assert result.trades["price"].dtype == np.float64
    assert result.position.tolist() == result.trades["qty"].cumsum().tolist()
    assert result.forecast.index.equals(hourly.index)
    assert result.forecast.abs().max() <= 20
    assert result.trend_forecast is None and result.attenuation is None
    assert np.isnan(result.perc_return.iloc[0])
    assert result.perc_return.iloc[1:].notna().all()


def test_run_holds_position_over_missing_daily_values():
    daily, hourly = make_market()
    full = run(daily, hourly)
    gap = daily.copy()
    gap_days = gap.index[250:262]
    gap.loc[gap_days, :] = np.nan
    result = run(gap, hourly)
    start, end = gap_days[0], gap_days[-1] + pd.Timedelta(days=1)
    inside = result.trades.loc[start:end]
    # the strategy keeps trading on the last known values and never on NaN
    assert len(inside) > 0
    assert np.isfinite(result.trades["price"]).all()
    assert result.position.notna().all()
    assert np.isfinite(result.equilibrium.loc[start:end]).all()
    # nothing differs before the gap
    pd.testing.assert_frame_equal(
        result.trades.loc[: start - pd.Timedelta(hours=1)],
        full.trades.loc[: start - pd.Timedelta(hours=1)],
    )


def test_changing_a_day_does_not_change_that_days_orders():
    # BUG-028: day t's row holds a price from later that day, so nothing stamped
    # before midnight of t + 1 may depend on it
    daily, hourly = make_market()
    base = run(daily, hourly)
    day = daily.index[300]
    changed = daily.copy()
    changed.loc[day, "adjusted"] += 15.0
    changed.loc[day, "current"] *= 1.5
    other = run(changed, hourly)
    cutoff = day + pd.Timedelta(days=1)
    before, before_other = base.trades.loc[: cutoff - pd.Timedelta(1)], (
        other.trades.loc[: cutoff - pd.Timedelta(1)]
    )
    assert len(before) > 20
    pd.testing.assert_frame_equal(before, before_other)
    # the test has teeth: later trades do depend on the changed row
    assert not base.trades.loc[cutoff:].equals(other.trades.loc[cutoff:])


def test_no_trades_gives_empty_result():
    daily, hourly = make_market(days=30)
    one_bar = run(daily, hourly.iloc[:1])
    assert len(one_bar.trades) == 0
    assert isinstance(one_bar.trades.index, pd.DatetimeIndex)
    assert one_bar.trades["qty"].dtype == np.int64
    assert one_bar.position.empty and one_bar.perc_return.empty
    assert isinstance(one_bar.perc_return.index, pd.DatetimeIndex)
    assert len(one_bar.forecast) == 1


def test_hourly_before_daily_gives_no_trades():
    daily, hourly = make_market(days=30)
    later = daily.copy()
    later.index = later.index + pd.Timedelta(days=100)
    result = run(later, hourly)
    assert len(result.trades) == 0 and result.perc_return.empty
    assert result.equilibrium.isna().all()
    assert result.forecast.isna().all()


# ------------------------------------------------------------------- P&L
def constant_vol(index):
    values = pd.Series(1.0, index=index)
    return VolEstimate(
        values=values, current_price=values, use_perc_returns=False, annualised=False
    )


def two_trades():
    return trades_frame(
        [
            Trade(qty=2, fill_date=pd.Timestamp("2020-01-02 10:00"), price=100.0),
            Trade(qty=-2, fill_date=pd.Timestamp("2020-01-02 15:00"), price=101.0),
        ]
    )


def test_perc_returns_hand_value():
    trades = two_trades()
    daily = pd.date_range("2020-01-01", periods=3, freq="D")
    fx = pd.Series(1.0, index=daily)
    vol = constant_vol(daily)
    free = perc_returns_from_trades(trades, fx, 5, 1_000, vol, 0.0)
    assert np.isnan(free.iloc[0])
    assert free.iloc[1] == pytest.approx(0.01)
    costly = perc_returns_from_trades(trades, fx, 5, 1_000, vol, 0.5)
    assert np.isnan(costly.iloc[0])
    assert costly.iloc[1] == pytest.approx(0.01 - 0.001)


def test_trades_frame_types():
    frame = two_trades()
    assert frame["qty"].dtype == np.int64 and frame["price"].dtype == np.float64
    assert frame.index[0] == pd.Timestamp("2020-01-02 10:00")
    empty = trades_frame([])
    assert isinstance(empty.index, pd.DatetimeIndex) and empty.empty
    assert list(empty.columns) == ["qty", "price"]
    assert empty["qty"].dtype == np.int64
    daily = pd.date_range("2020-01-01", periods=3, freq="D")
    nothing = perc_returns_from_trades(
        empty, pd.Series(1.0, index=daily), 5, 1_000, constant_vol(daily), 0.5
    )
    assert nothing.empty and nothing.dtype == np.float64
    assert isinstance(nothing.index, pd.DatetimeIndex)
