import math
from fractions import Fraction

import numpy as np
import pandas as pd
import pytest

from afts3.backtest.event.mean_reversion import (
    MeanReversionSettings,
    mr_orders,
    mr_orders_with_overlays,
    prepare_mean_reversion,
    run_mean_reversion,
)
from afts3.backtest.event.orders import ListOfOrders, OrderType, Trade
from afts3.backtest.event.pnl import perc_returns_from_trades, trades_frame
from afts3.backtest.event.simulator import Bar
from afts3.forecasts.rules.mean_reversion import mr_forecast
from afts3.risk.volatility import VolEstimate
from afts3.timeseries import known_next_day, values_before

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
    """(type, qty, limit price); a market order has no price (None)."""
    return [
        (o.order_type, o.qty, None if math.isnan(o.limit_price) else o.limit_price)
        for o in orders
    ]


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


def test_single_limit_left_by_the_cap_is_posted_even_if_pair_coincides():
    # the coincidence check runs after the +-20 filter, as in the original: with
    # tick 10 the pair (buy 5, sell 3 contracts) rounds to 90 at both levels, but
    # the forecast 27.9 drops the buy, so the sell is posted
    orders = mr_orders(bar(88.0, position=4), 10.0)
    assert summary(orders) == [(OrderType.LIMIT, -1, 90.0)]
    orders = mr_orders(bar(112.0, position=-4), 10.0)
    assert summary(orders) == [(OrderType.LIMIT, 1, 110.0)]
    # within +-20 both would remain and coincide: nothing
    assert list(mr_orders(bar(100.0), 10.0)) == []


def test_forecast_exactly_at_the_cap_keeps_both_limits():
    # price_vol 9.3 makes the forecast exactly +-20.0 (no rounding error)
    at_cap = mr_orders(bar(80.0, position=4, price_vol=9.3), TICK)
    assert summary(at_cap) == [(OrderType.LIMIT, 1, 75.0), (OrderType.LIMIT, -1, 85.0)]
    below = mr_orders(bar(120.0, position=-4, price_vol=9.3), TICK)
    assert [(o.qty, o.limit_price) for o in below] == [(1, 115.0), (-1, 125.0)]
    # a hair beyond drops the limit that adds to the position
    assert [o.qty for o in mr_orders(bar(79.99, position=4, price_vol=9.3), TICK)] == [
        -1
    ]
    assert [
        o.qty for o in mr_orders(bar(120.01, position=-4, price_vol=9.3), TICK)
    ] == [1]


def test_trade_size_rounds_half_to_even():
    # optimal position +-2.5 contracts exactly (np.round: banker's rounding)
    up = mr_orders(bar(97.5, price_vol=9.3, average_position=10.0), TICK)
    assert [(o.order_type, o.qty) for o in up] == [(OrderType.MARKET, 2)]
    down = mr_orders(bar(102.5, price_vol=9.3, average_position=10.0), TICK)
    assert [(o.order_type, o.qty) for o in down] == [(OrderType.MARKET, -2)]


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


# ------------------------------------------------------------------ overlays
def obar(price, position=0, trend=1.0, attenuation=1.0, **kwargs):
    """A bar for ``mr_orders_with_overlays`` (default values as ``bar``)."""
    plain = bar(price, position, **kwargs)
    return Bar(
        date=plain.date,
        price=plain.price,
        position=plain.position,
        values={
            **plain.values,  # noqa: PD011 (a mapping)
            "trend_sign": trend,
            "attenuation": attenuation,
        },
    )


def test_overlay_closes_position_against_trend():
    long = mr_orders_with_overlays(obar(100.0, position=2, trend=-1.0), TICK)
    assert summary(long) == [(OrderType.MARKET, -2, None)]
    short = mr_orders_with_overlays(obar(100.0, position=-1, trend=1.0), TICK)
    assert summary(short) == [(OrderType.MARKET, 1, None)]
    # the close comes before everything else, whatever the forecast says
    deep = mr_orders_with_overlays(obar(80.0, position=2, trend=-1.0), TICK)
    assert summary(deep) == [(OrderType.MARKET, -2, None)]


def test_overlay_never_posts_order_against_trend():
    # BUG-029: flat, price at the equilibrium (forecast 0)
    up = mr_orders_with_overlays(obar(100.0, trend=1.0), TICK)
    assert summary(up) == [(OrderType.LIMIT, 1, 97.75)]
    down = mr_orders_with_overlays(obar(100.0, trend=-1.0), TICK)
    assert summary(down) == [(OrderType.LIMIT, -1, 102.25)]
    # long one contract in an up trend: buy to 2, and the sell to 0 is allowed
    both = mr_orders_with_overlays(obar(100.0, position=1, trend=1.0), TICK)
    assert summary(both) == [(OrderType.LIMIT, 1, 95.75), (OrderType.LIMIT, -1, 100.0)]
    short = mr_orders_with_overlays(obar(100.0, position=-1, trend=-1.0), TICK)
    assert summary(short) == [
        (OrderType.LIMIT, 1, 100.0),
        (OrderType.LIMIT, -1, 104.25),
    ]


def test_overlay_zero_forecast_when_signs_differ():
    # long 4 in an up trend, price above the equilibrium: the mean-reversion
    # forecast is negative, so it is zeroed and the optimal position is 0
    orders = mr_orders_with_overlays(obar(104.0, position=4, trend=1.0), TICK)
    assert summary(orders) == [(OrderType.MARKET, -4, None)]
    orders = mr_orders_with_overlays(obar(96.0, position=-4, trend=-1.0), TICK)
    assert summary(orders) == [(OrderType.MARKET, 4, None)]


def test_attenuation_widens_limits():
    # distance of the one-contract limit from the equilibrium: 2.15 plain, 4.30
    # with attenuation 0.5 (10 * 4 / (9.3 * 0.5 * 2)); rounded to the tick
    plain = mr_orders_with_overlays(obar(100.0, trend=1.0), TICK)
    slim = mr_orders_with_overlays(obar(100.0, trend=1.0, attenuation=0.5), TICK)
    assert summary(plain) == [(OrderType.LIMIT, 1, 97.75)]
    assert summary(slim) == [(OrderType.LIMIT, 1, 95.75)]
    sell = mr_orders_with_overlays(obar(100.0, trend=-1.0, attenuation=0.5), TICK)
    assert summary(sell) == [(OrderType.LIMIT, -1, 104.25)]
    # and the forecast is attenuated: price 96 gives 9.3 * 0.5 = 4.65 (0.93 of
    # a contract) instead of 9.3 (1.86 contracts: a market order for 2)
    assert summary(mr_orders_with_overlays(obar(96.0), TICK))[0][:2] == (
        OrderType.MARKET,
        2,
    )
    held = mr_orders_with_overlays(obar(96.0, attenuation=0.5), TICK)
    assert summary(held) == [(OrderType.LIMIT, 1, 95.75)]


def test_attenuation_scales_the_forecast_cap():
    # unattenuated forecast 27.9 at price 88; attenuated by 0.5 it is 13.95, so
    # the buy limit is no longer dropped; with attenuation 1.0 it is
    capped = mr_orders_with_overlays(obar(88.0, position=4, trend=1.0), TICK)
    assert [o.qty for o in capped] == [-1]
    open_ = mr_orders_with_overlays(
        obar(88.0, position=2, trend=1.0, attenuation=0.5), TICK
    )
    assert [o.qty for o in open_] == [1, -1]


def _plain_equivalent(price, position, trend):
    """``mr_orders`` minus the orders that end opposite to the trend."""
    orders = mr_orders(bar(price, position), TICK)
    return summary(
        [
            o
            for o in orders
            if o.order_type == OrderType.MARKET
            or position + o.qty == 0
            or np.sign(position + o.qty) == trend
        ]
    )


def test_attenuation_one_and_agreeing_trend_equals_plain():
    compared = 0
    for price in (85.0, 92.0, 96.0, 99.0, 100.0, 101.0, 104.0, 108.0, 115.0):
        for position in range(-4, 5):
            for trend in (-1.0, 1.0):
                if position != 0 and np.sign(position) != trend:
                    continue  # closed by a market order, tested separately
                forecast = float(mr_forecast(price, 100.0, 4.0))
                if forecast != 0 and np.sign(forecast) != trend:
                    continue  # zeroed by the overlay, tested separately
                got = summary(
                    mr_orders_with_overlays(obar(price, position, trend), TICK)
                )
                assert got == _plain_equivalent(price, position, trend), (
                    price,
                    position,
                    trend,
                )
                compared += 1
    assert compared > 40


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_overlay_no_orders_without_valid_inputs_trend(bad):
    assert mr_orders_with_overlays(obar(100.0), TICK)  # the base case posts
    assert list(mr_orders_with_overlays(obar(100.0, trend=bad), TICK)) == []
    # even a position that would be closed is held: the trend is unknown
    assert list(mr_orders_with_overlays(obar(100.0, position=2, trend=bad), TICK)) == []


@pytest.mark.parametrize("bad", [math.nan, math.inf, 0.0, -0.5])
def test_overlay_no_orders_without_valid_inputs_attenuation(bad):
    assert list(mr_orders_with_overlays(obar(100.0, attenuation=bad), TICK)) == []
    assert (
        list(
            mr_orders_with_overlays(
                obar(100.0, position=2, trend=-1.0, attenuation=bad), TICK
            )
        )
        == []
    )


@pytest.mark.parametrize("bad", [math.nan, math.inf, 0.0, -1.0])
def test_overlay_no_orders_with_invalid_mean_reversion_inputs(bad):
    assert list(mr_orders_with_overlays(obar(100.0, price_vol=bad), TICK)) == []
    assert list(mr_orders_with_overlays(obar(100.0, average_position=bad), TICK)) == []
    assert (
        list(mr_orders_with_overlays(obar(100.0, position=2, price_vol=bad), TICK))
        == []
    )


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_overlay_no_orders_with_non_finite_price_or_equilibrium(bad):
    assert list(mr_orders_with_overlays(obar(100.0, equilibrium=bad), TICK)) == []
    assert list(mr_orders_with_overlays(obar(bad), TICK)) == []


def test_overlay_zero_trend_sign():
    # a position is not of the sign of a zero trend: closed; from flat: nothing
    closed = mr_orders_with_overlays(obar(100.0, position=2, trend=0.0), TICK)
    assert summary(closed) == [(OrderType.MARKET, -2, None)]
    assert list(mr_orders_with_overlays(obar(100.0, position=0, trend=0.0), TICK)) == []
    assert list(mr_orders_with_overlays(obar(80.0, position=0, trend=0.0), TICK)) == []


def test_overlay_single_limit_left_by_the_trend_is_posted():
    # tick 10: the pair (buy 1, sell -1 contracts) rounds to 100 at both levels,
    # the trend filter drops the sell, and the single buy is still posted
    orders = mr_orders_with_overlays(obar(100.0, trend=1.0), 10.0)
    assert summary(orders) == [(OrderType.LIMIT, 1, 100.0)]


def test_overlay_pair_that_coincides_is_not_posted():
    # position 1 in an up trend, tick 100: buy for 2 and sell for 0 contracts
    # both round to 100 and both survive the trend filter
    orders = mr_orders_with_overlays(obar(100.0, position=1, trend=1.0), 100.0)
    assert list(orders) == []


def synthetic_run(overlays):
    daily, hourly = make_market(days=500, seed=5)
    inputs = prepare_mean_reversion(daily, hourly, fx_for(daily), SETTINGS)
    return inputs, run_mean_reversion(inputs, overlays=overlays)


def test_run_without_overlays_has_no_overlay_series():
    _, result = synthetic_run(False)
    assert result.trend_forecast is None and result.attenuation is None


def test_run_with_overlays_fills_trend_and_attenuation():
    inputs, result = synthetic_run(True)
    assert result.trend_forecast.index.equals(inputs.adjusted.index)
    assert result.attenuation.index.equals(inputs.adjusted.index)
    assert result.trend_forecast.abs().max() <= 20
    assert (result.attenuation.dropna() > 0).all()
    assert len(result.trades) > 20
    # the overlay changes the strategy
    _, plain = synthetic_run(False)
    assert len(result.trades) != len(plain.trades)


def test_overlay_positions_never_oppose_lagged_trend_synthetic():
    inputs, result = synthetic_run(True)
    sign = known_next_day(np.sign(result.trend_forecast).dropna())
    index = inputs.hourly_price.dropna().index
    posted = values_before(sign, pd.DatetimeIndex(index))
    checked = 0
    for date, position in result.position.items():
        poster = index[index.get_loc(date) - 1]  # the bar that posted the order
        seen = posted.loc[poster]
        assert position == 0 or np.sign(position) == seen, (date, position, seen)
        checked += 1
    assert checked > 20 and (result.position != 0).any()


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


def test_run_uses_last_known_daily_values_over_a_gap():
    # the daily rows of 12 days are NaN: from the next day on the strategy keeps
    # trading on the last known average position, equilibrium and vol
    daily, hourly = make_market()
    full = run(daily, hourly)
    gap = daily.copy()
    gap_days = gap.index[250:262]
    gap.loc[gap_days, :] = np.nan
    result = run(gap, hourly)
    start, end = gap_days[2], gap_days[-1]
    inside = result.trades.loc[start:end]
    assert len(inside) >= 3
    assert np.isfinite(result.trades["price"]).all()
    assert result.position.notna().all()
    assert np.isfinite(result.equilibrium.loc[gap_days[0] : end]).all()
    # nothing differs before the gap
    cut = gap_days[0] - pd.Timedelta(hours=1)
    pd.testing.assert_frame_equal(result.trades.loc[:cut], full.trades.loc[:cut])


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


def test_settings_store_floats():
    settings = MeanReversionSettings(
        multiplier=Fraction(5),
        commission=Fraction(3, 5),
        spread=Fraction(1, 4),
        tick_size=Fraction(1, 4),
        weight=Fraction(1, 2),
    )
    assert settings.tick_size == 0.25 and isinstance(settings.tick_size, float)
    assert all(isinstance(getattr(settings, f), float) for f in POSITIVE + NON_NEGATIVE)


def test_perc_returns_hand_value_with_fx():
    trades = two_trades()
    daily = pd.date_range("2020-01-01", periods=3, freq="D")
    fx = pd.Series(2.0, index=daily)
    vol = constant_vol(daily)
    free = perc_returns_from_trades(trades, fx, 5, 1_000, vol, 0.0)
    assert free.iloc[1] == pytest.approx(0.02)
    costly = perc_returns_from_trades(trades, fx, 5, 1_000, vol, 0.5)
    # (10 points of P&L - 1 of cost) * fx 2 / 1000
    assert costly.iloc[1] == pytest.approx(0.018)


@pytest.mark.parametrize("last", [math.nan, 0.0, -1.0, math.inf])
def test_bad_final_vol_is_an_error(last):
    daily = pd.date_range("2020-01-01", periods=3, freq="D")
    values = pd.Series([1.0, 1.0, last], index=daily)
    vol = VolEstimate(values, pd.Series(1.0, index=daily), False, False)
    with pytest.raises(ValueError, match="final daily vol"):
        perc_returns_from_trades(
            two_trades(), pd.Series(1.0, index=daily), 5, 1_000, vol, 0.5
        )


def test_empty_vol_is_an_error():
    daily = pd.date_range("2020-01-01", periods=3, freq="D")
    empty = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    vol = VolEstimate(empty, empty, False, False)
    with pytest.raises(ValueError, match="final daily vol"):
        perc_returns_from_trades(
            two_trades(), pd.Series(1.0, index=daily), 5, 1_000, vol, 0.5
        )


def test_bad_last_daily_price_is_an_error_in_a_run():
    daily, hourly = make_market(days=60)
    daily.iloc[-1, daily.columns.get_loc("current")] = np.nan
    with pytest.raises(ValueError, match="final daily vol"):
        run(daily, hourly)


def test_average_position_scales_with_fx_and_risk_target():
    daily, hourly = make_market(days=60)
    base = prepare_mean_reversion(daily, hourly, fx_for(daily), SETTINGS)
    two = prepare_mean_reversion(daily, hourly, fx_for(daily) * 2, SETTINGS)
    pd.testing.assert_series_equal(two.average_position, base.average_position / 2)
    assert (two.fx == 2.0).all()
    risky = MeanReversionSettings(
        multiplier=200, commission=0.6, spread=0.25, tick_size=0.25, risk_target=0.4
    )
    more = prepare_mean_reversion(daily, hourly, fx_for(daily), risky)
    pd.testing.assert_series_equal(more.average_position, base.average_position * 2)
    # hand value of the formula: capital * idm * weight * tau / (mult * fx * vol)
    last = base.vol.daily_price_terms().iloc[-1] * 16
    expected = 100_000 * 1.4 * 0.5 * 0.2 / (200 * 1.0 * last)
    assert base.average_position.iloc[-1] == pytest.approx(expected)


def test_market_orders_pay_the_spread_not_the_tick():
    daily, hourly = make_market()
    settings = MeanReversionSettings(
        multiplier=200, commission=0.6, spread=0.5, tick_size=0.25
    )
    result = run(daily, hourly, settings)
    trades = result.trades
    markets = trades[trades["qty"].abs() > 1]
    assert len(markets) > 0
    for date, row in markets.iterrows():
        before = hourly.loc[: date - pd.Timedelta(1)].iloc[-1]
        assert row["price"] == pytest.approx(before + 0.5 * np.sign(row["qty"]))
    limits = trades[trades["qty"].abs() == 1]
    assert len(limits) > 0
    assert np.allclose(limits["price"] / 0.25, np.round(limits["price"] / 0.25))


def test_prepare_names_bad_arguments():
    daily, hourly = make_market(days=30)
    fx = fx_for(daily)

    def prepare(daily=daily, hourly=hourly, fx=fx):
        return prepare_mean_reversion(daily, hourly, fx, SETTINGS)

    with pytest.raises(ValueError, match="'adjusted'"):
        prepare(daily=daily[["current"]])
    with pytest.raises(ValueError, match="'current'"):
        prepare(daily=daily[["adjusted"]])
    dup = pd.concat([daily, daily.iloc[:1]])
    with pytest.raises(ValueError, match="daily.*duplicates"):
        prepare(daily=dup)
    with pytest.raises(ValueError, match="fx.*duplicates"):
        prepare(fx=pd.concat([fx, fx.iloc[:1]]))
    with pytest.raises(ValueError, match="hourly"):
        prepare(hourly=hourly.to_frame("p"))
    for bad in (math.inf, 0.0, -1.0):
        with pytest.raises(ValueError, match="fx values"):
            prepare(fx=fx.where(fx.index != fx.index[3], bad))
    nan_fx = fx.where(fx.index != fx.index[3], np.nan)
    assert prepare(fx=nan_fx).fx.notna().all()  # NaN: the last known value


def test_bug_028_overlays_midnight_bar_sees_values_from_two_days_before(monkeypatch):
    # BUG-028, overlay path: the order function sees the trend sign, attenuation
    # and average position of a day only from the next midnight on. The first bar
    # of day D (stamped 00:00) reads values strictly before it, so it sees the
    # rows of day D - 2 (stamped D - 1 after the shift), never those of D - 1 or D.
    daily, hourly = make_market(days=500, seed=5)
    inputs = prepare_mean_reversion(daily, hourly, fx_for(daily), SETTINGS)
    seen = {}

    def spy(bar, tick_size):
        seen[bar.date] = dict(bar.values)
        return ListOfOrders([])

    monkeypatch.setattr(
        "afts3.backtest.event.mean_reversion.mr_orders_with_overlays", spy
    )
    result = run_mean_reversion(inputs, overlays=True)
    trend = np.sign(result.trend_forecast)
    expected = {
        "trend_sign": trend,
        "attenuation": result.attenuation,
        "average_position": inputs.average_position,
    }
    checked = 0
    for date in daily.index[300:460]:
        got = seen[date]
        for name, series in expected.items():
            older = series.loc[date - pd.Timedelta(days=2)]
            assert got[name] == older, (name, date)
            checked += 1
    assert checked == 3 * 160
    # the test has teeth: the series change from day to day, so reading day D - 1
    # or D would give another value
    for name, series in expected.items():
        window = series.loc[daily.index[300] : daily.index[459]]
        assert len(set(window)) > (1 if name == "trend_sign" else 20)
