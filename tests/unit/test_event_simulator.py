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
    values = pd.Series([10.0, 11.0, 12.0, 13.0], index=idx, name="v")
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


def test_values_error_names_the_series():
    prices = hourly([100.0, 101.0, 102.0])
    bad_index = pd.Series([1.0, 2.0], index=[0, 1])
    with pytest.raises(ValueError, match="'wrong_type'"):
        simulate_trades(
            prices, {"wrong_type": bad_index}, lambda bar: ListOfOrders([]), 0.0
        )
    tz = pd.Series([1.0, 2.0], index=prices.index[:2].tz_localize("UTC"))
    with pytest.raises(ValueError, match="'zoned'"):
        simulate_trades(prices, {"zoned": tz}, lambda bar: ListOfOrders([]), 0.0)


def test_unsorted_values_error_names_the_series():
    prices = hourly([100.0, 101.0, 102.0])
    values = pd.Series([1.0, 2.0], index=prices.index[[2, 1]])
    with pytest.raises(ValueError, match="'unsorted'"):
        simulate_trades(
            prices, {"unsorted": values}, lambda bar: ListOfOrders([]), spread=0.0
        )


def test_spread_is_paid_by_market_orders():
    prices = hourly([100.0, 100.0, 100.0, 100.0])
    state = {"n": 0}

    def order_function(bar: Bar) -> ListOfOrders:
        state["n"] += 1
        sign = {1: 1, 2: -1}.get(state["n"], 0)
        return ListOfOrders([market(sign)] if sign else [])

    trades = simulate_trades(prices, {}, order_function, spread=0.25)
    assert [(t.qty, t.price) for t in trades] == [(1, 100.25), (-1, 99.75)]


def test_infinite_price_raises_but_nan_skips():
    prices = hourly([100.0, np.inf, 102.0, 103.0])
    with pytest.raises(ValueError, match="2020-01-02 12:00"):
        simulate_trades(prices, {}, lambda bar: ListOfOrders([]), spread=0.0)
    prices = hourly([100.0, -np.inf, 102.0, 103.0])
    with pytest.raises(ValueError, match="infinite"):
        simulate_trades(prices, {}, lambda bar: ListOfOrders([]), spread=0.0)


@pytest.mark.parametrize(
    "result", [None, market(1), [market(1), None], "orders", [1]], ids=str
)
def test_order_function_must_return_a_list_of_orders(result):
    prices = hourly([100.0, 101.0, 102.0])
    with pytest.raises(ValueError, match="2020-01-02 11:00"):
        simulate_trades(prices, {}, lambda bar: result, spread=0.0)


@pytest.mark.parametrize("kind", [list, tuple, ListOfOrders])
def test_order_function_may_return_list_tuple_or_list_of_orders(kind):
    prices = hourly([100.0, 100.0, 100.0, 100.0])
    trades = simulate_trades(
        prices, {}, lambda bar: kind([market(1)]), spread=0.0  # type: ignore
    )
    assert [t.qty for t in trades] == [1, 1]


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
    for prices in (hourly([100.0, 101.0]), hourly([100.0]), hourly([])):
        with pytest.raises(ValueError, match="spread"):
            simulate_trades(prices, {}, lambda bar: ListOfOrders([]), spread=spread)


@pytest.mark.parametrize("spread", [None, "0.25", True])
def test_non_numeric_spread_raises(spread):
    with pytest.raises(ValueError, match="spread"):
        simulate_trades(
            hourly([100.0, 101.0]), {}, lambda bar: ListOfOrders([]), spread=spread
        )


def test_bad_index_raises_even_with_fewer_than_two_bars():
    index = pd.DatetimeIndex(["2020-01-02 10:00", "2020-01-02 10:00"])
    prices = pd.Series([100.0, 101.0], index=index)
    with pytest.raises(ValueError, match="hourly_price"):
        simulate_trades(prices, {}, lambda bar: ListOfOrders([]), spread=0.0)


def test_simulator_is_causal():
    rng = np.random.default_rng(0)
    base = 100 + rng.normal(size=60).cumsum()

    def decide(bar: Bar) -> ListOfOrders:
        if bar.price > 100 and bar.position == 0:
            return ListOfOrders([market(1)])
        return ListOfOrders(
            [limit(1, round(bar.price - 0.3, 1)), limit(-1, round(bar.price + 0.3, 1))]
        )

    def run(prices):
        return simulate_trades(hourly(prices), {}, decide, spread=0.1)

    stamps = hourly(base).index
    original = run(base)
    # choose a bar k that has a fill stamped on it, so the test has teeth
    k = next(
        i for i in range(20, 50) if any(t.fill_date == stamps[i] for t in original)
    )
    stamp = stamps[k]
    before = [t for t in original if t.fill_date <= stamp]
    assert any(t.fill_date == stamp for t in before)
    # a shift up and a shift down: a limit fill can survive a move in one direction
    for shift in (5.0, -5.0):
        changed = base.copy()
        changed[k:] += shift
        altered = run(changed)
        assert before == [t for t in altered if t.fill_date <= stamp]
