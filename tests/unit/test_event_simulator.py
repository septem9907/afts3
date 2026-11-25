import numpy as np
import pandas as pd
import pytest

from afts3.backtest.event.orders import ListOfOrders, Order, OrderType
from afts3.backtest.event.simulator import Bar, simulate_trades


def hourly(prices, start="2020-01-02 10:00"):
    index = pd.date_range(start, periods=len(prices), freq="h")
    return pd.Series(prices, index=index, dtype=float)


def market(qty: int) -> Order:
    return Order(OrderType.MARKET, qty)


def limit(qty: int, price: float) -> Order:
    return Order(OrderType.LIMIT, qty, price)


def buy_once(qty: int = 1):
    calls = []

    def order_function(bar: Bar) -> ListOfOrders:
        calls.append(bar)
        return ListOfOrders([market(qty)] if len(calls) == 1 else [])

    return order_function, calls


def test_decision_fills_on_next_price():
    prices = hourly([100.0, 101.0, 102.0, 103.0])
    order_function, _ = buy_once()
    trades = simulate_trades(prices, {}, order_function, spread=0.0)
    assert len(trades) == 1
    assert trades[0].price == 101.0
    assert trades[0].qty == 1
    assert trades[0].fill_date == prices.index[2]  # NOTE-020: stamped a bar late


def test_first_call_sees_first_price_and_bar_stamp():
    prices = hourly([100.0, 101.0, 102.0])
    order_function, calls = buy_once()
    simulate_trades(prices, {}, order_function, spread=0.0)
    assert [bar.date for bar in calls] == list(prices.index[1:])
    assert [bar.price for bar in calls] == [100.0, 101.0]


def test_position_is_passed_back():
    prices = hourly([100.0, 101.0, 102.0, 103.0, 104.0])
    seen = []

    def order_function(bar: Bar) -> ListOfOrders:
        seen.append(bar.position)
        return ListOfOrders([market(2)])

    trades = simulate_trades(prices, {}, order_function, spread=0.0)
    assert seen == [0, 2, 4, 6]  # the fill of this bar is already counted
    assert len(trades) == 3


def test_values_are_read_strictly_before():
    prices = hourly([100.0, 101.0, 102.0, 103.0])
    idx = prices.index
    values = pd.Series(
        [10.0, 11.0, 12.0, 13.0], index=idx + pd.Timedelta(minutes=0), name="v"
    )
    seen = []

    def order_function(bar: Bar) -> ListOfOrders:
        seen.append((bar.date, bar.values["v"]))  # noqa: PD011
        return ListOfOrders([])

    simulate_trades(prices, {"v": values}, order_function, spread=0.0)
    # bar k sees the row of bar k-1, never the row stamped on the bar itself
    assert seen == [(idx[1], 10.0), (idx[2], 11.0), (idx[3], 12.0)]


def test_value_before_first_row_is_nan_and_nan_rows_stay_nan():
    prices = hourly([100.0, 101.0, 102.0])
    values = pd.Series([np.nan, 5.0], index=prices.index[[1, 2]])
    seen = []

    def order_function(bar: Bar) -> ListOfOrders:
        seen.append(bar.values["v"])  # noqa: PD011
        return ListOfOrders([])

    simulate_trades(prices, {"v": values}, order_function, spread=0.0)
    assert np.isnan(seen[0])
    assert np.isnan(seen[1])  # the NaN row is returned, not skipped


def test_unsorted_values_index_raises():
    prices = hourly([100.0, 101.0, 102.0])
    values = pd.Series([1.0, 2.0], index=prices.index[[2, 1]])
    with pytest.raises(ValueError):
        simulate_trades(prices, {"v": values}, lambda bar: ListOfOrders([]), spread=0.0)


def test_lookups_once_per_series_not_per_bar(monkeypatch):
    from afts3.backtest.event import simulator

    calls = []
    real = simulator.values_before

    def counting(series, dates):
        calls.append(len(dates))
        return real(series, dates)

    monkeypatch.setattr(simulator, "values_before", counting)
    prices = hourly([100.0] * 10)
    simulate_trades(
        prices,
        {"a": prices, "b": prices},
        lambda bar: ListOfOrders([]),
        spread=0.0,
    )
    assert calls == [9, 9, 9]


def test_nan_price_keeps_pending_orders():
    prices = hourly([100.0, np.nan, 103.0, 104.0])
    order_function, _ = buy_once()
    trades = simulate_trades(prices, {}, order_function, spread=0.0)
    # decided on 100 at bar 1; bar 2 reads NaN: skipped; bar 3 reads 103: fill
    assert [(t.qty, t.price, t.fill_date) for t in trades] == [
        (1, 103.0, prices.index[3])
    ]


def test_unfilled_limit_lasts_one_bar():
    prices = hourly([100.0, 100.0, 98.0, 98.0])
    state = {"n": 0}

    def order_function(bar: Bar) -> ListOfOrders:
        state["n"] += 1
        # a buy limit at 99 posted only on the first call
        return ListOfOrders([limit(1, 99.0)] if state["n"] == 1 else [])

    # price 100 at the next bar: not filled; the order is replaced by none
    trades = simulate_trades(prices, {}, order_function, spread=0.0)
    assert trades == []


def test_limit_fills_at_limit_when_market_beyond():
    prices = hourly([100.0, 100.0, 98.0, 98.0])
    state = {"n": 0}

    def order_function(bar: Bar) -> ListOfOrders:
        state["n"] += 1
        return ListOfOrders([limit(1, 99.0)] if state["n"] == 2 else [])

    trades = simulate_trades(prices, {}, order_function, spread=0.0)
    assert [(t.price, t.fill_date) for t in trades] == [(99.0, prices.index[3])]


@pytest.mark.parametrize(
    "index",
    [
        pd.DatetimeIndex(["2020-01-02 11:00", "2020-01-02 10:00", "2020-01-02 12:00"]),
        pd.DatetimeIndex(["2020-01-02 10:00", "2020-01-02 10:00", "2020-01-02 12:00"]),
    ],
)
def test_unsorted_or_duplicate_index_raises(index):
    prices = pd.Series([100.0, 101.0, 102.0], index=index)
    with pytest.raises(ValueError, match="hourly_price"):
        simulate_trades(prices, {}, lambda bar: ListOfOrders([]), spread=0.0)


def test_fewer_than_two_bars_is_empty():
    calls = []

    def order_function(bar: Bar) -> ListOfOrders:
        calls.append(bar)
        return ListOfOrders([market(1)])

    assert simulate_trades(hourly([]), {}, order_function, spread=0.0) == []
    assert simulate_trades(hourly([100.0]), {}, order_function, spread=0.0) == []
    assert calls == []


@pytest.mark.parametrize("spread", [-0.1, float("nan"), float("inf")])
def test_bad_spread_raises(spread):
    with pytest.raises(ValueError, match="spread"):
        simulate_trades(
            hourly([100.0, 101.0]), {}, lambda bar: ListOfOrders([]), spread=spread
        )


def test_simulator_is_causal():
    rng = np.random.default_rng(0)
    base = 100 + rng.normal(size=60).cumsum()
    k = 30

    def decide(bar: Bar) -> ListOfOrders:
        if bar.price > 100 and bar.position == 0:
            return ListOfOrders([market(1)])
        return ListOfOrders(
            [limit(1, round(bar.price - 0.3, 1)), limit(-1, round(bar.price + 0.3, 1))]
        )

    def run(prices):
        return simulate_trades(hourly(prices), {}, decide, spread=0.1)

    changed = base.copy()
    changed[k:] += 5.0
    original, altered = run(base), run(changed)
    stamp = hourly(base).index[k]
    before = [t for t in original if t.fill_date <= stamp]
    assert before == [t for t in altered if t.fill_date <= stamp]
    assert len(original) > 0
