import dataclasses
import math

import numpy as np
import pandas as pd
import pytest

from afts3.backtest.event.fills import (
    fill_limit_order,
    fill_market_order,
    fill_order,
    fill_orders,
    round_to_tick,
)
from afts3.backtest.event.orders import ListOfOrders, Order, OrderType, Trade

DATE = pd.Timestamp("2020-01-02 10:00")


def limit(qty: int, price: float) -> Order:
    return Order(OrderType.LIMIT, qty, price)


def market(qty: int) -> Order:
    return Order(OrderType.MARKET, qty)


def test_is_buy_is_sell():
    assert market(2).is_buy and not market(2).is_sell
    assert market(-2).is_sell and not market(-2).is_buy
    assert not market(0).is_buy and not market(0).is_sell


def test_market_order_has_no_limit_price():
    assert math.isnan(market(1).limit_price)


def test_drop_buy_limits_keeps_markets_and_sells():
    buy, sell, mkt = limit(1, 99.0), limit(-1, 101.0), market(1)
    orders = ListOfOrders([buy, sell, mkt])
    kept = orders.drop_buy_limits()
    assert isinstance(kept, ListOfOrders)
    # identity, not equality: a market order's limit price is NaN, and NaN != NaN
    # in a field-by-field dataclass comparison (Python 3.13)
    assert len(kept) == 2 and kept[0] is sell and kept[1] is mkt
    assert len(orders) == 3  # the original list is untouched


def test_drop_sell_limits_keeps_markets_and_buys():
    buy, sell, mkt = limit(1, 99.0), limit(-1, 101.0), market(-1)
    orders = ListOfOrders([buy, sell, mkt])
    kept = orders.drop_sell_limits()
    assert isinstance(kept, ListOfOrders)
    assert len(kept) == 2 and kept[0] is buy and kept[1] is mkt
    again = orders.drop_signed_limit_orders(-1)
    assert len(again) == 2 and again[0] is buy and again[1] is mkt
    assert len(orders) == 3


@pytest.mark.parametrize("price", [float("nan"), float("inf"), -float("inf")])
def test_limit_order_needs_finite_price(price):
    with pytest.raises(ValueError, match="limit_price"):
        Order(OrderType.LIMIT, 1, price)
    with pytest.raises(ValueError, match="limit_price"):
        Order(OrderType.LIMIT, 1)  # default NaN


@pytest.mark.parametrize("qty", [1.5, float("nan"), "2", None, True])
def test_order_qty_must_be_integer(qty):
    with pytest.raises(ValueError, match="qty"):
        Order(OrderType.MARKET, qty)


def test_order_qty_accepts_numpy_integers():
    order = Order(OrderType.MARKET, np.int64(-3))
    assert order.qty == -3 and order.is_sell
    assert type(order.qty) is int


@pytest.mark.parametrize("price", [None, "100", pd.NA, True])
def test_limit_price_must_be_a_number(price):
    for order_type in OrderType:
        with pytest.raises(ValueError, match="limit_price"):
            Order(order_type, 1, price)


@pytest.mark.parametrize("order_type", ["LIMIT", None, 1])
def test_order_type_must_be_an_order_type(order_type):
    with pytest.raises(ValueError, match="order_type"):
        Order(order_type, 1, 100.0)


def test_order_and_trade_are_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        market(1).qty = 2  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        Trade(1, DATE, 100.0).qty = 2  # type: ignore[misc]


@pytest.mark.parametrize("tick", [0.0, -0.25, float("nan"), float("inf")])
def test_round_to_tick_needs_positive_finite_tick(tick):
    with pytest.raises(ValueError, match="tick_size"):
        round_to_tick(100.0, tick)


@pytest.mark.parametrize("price", [float("nan"), float("inf"), -float("inf")])
def test_fills_reject_non_finite_price(price):
    with pytest.raises(ValueError, match="price"):
        fill_market_order(market(1), price, DATE, 0.25)
    with pytest.raises(ValueError, match="price"):
        fill_limit_order(limit(1, 99.0), price, DATE)
    with pytest.raises(ValueError, match="price"):
        fill_order(limit(1, 99.0), price, DATE, 0.25)
    with pytest.raises(ValueError, match="price"):
        fill_orders(ListOfOrders([limit(1, 99.0)]), price, DATE, 0.25)
    with pytest.raises(ValueError, match="price"):
        fill_orders(ListOfOrders([]), price, DATE, 0.25)


@pytest.mark.parametrize("spread", [float("nan"), float("inf")])
def test_market_fill_rejects_non_finite_spread(spread):
    with pytest.raises(ValueError, match="spread"):
        fill_market_order(market(1), 100.0, DATE, spread)
    with pytest.raises(ValueError, match="spread"):
        fill_orders(ListOfOrders([market(1)]), 100.0, DATE, spread)


def test_fill_functions_reject_the_wrong_order_type():
    with pytest.raises(ValueError, match="limit order"):
        fill_limit_order(market(1), 100.0, DATE)
    with pytest.raises(ValueError, match="market order"):
        fill_market_order(limit(1, 99.0), 100.0, DATE, 0.25)


def test_trade_filled():
    assert Trade(qty=2, fill_date=DATE, price=100.0).filled
    assert Trade(qty=0, fill_date=DATE, price=100.0).unfilled
    assert not Trade(qty=0, fill_date=DATE, price=100.0).filled


def test_round_to_tick():
    assert round_to_tick(100.13, 0.25) == 100.25
    assert round_to_tick(100.12, 0.25) == 100.0


def test_market_order_pays_spread():
    buy = fill_market_order(market(2), 100.0, DATE, spread=0.25)
    sell = fill_market_order(market(-2), 100.0, DATE, spread=0.25)
    assert (buy.qty, buy.price, buy.fill_date) == (2, 100.25, DATE)
    assert (sell.qty, sell.price) == (-2, 99.75)


def test_market_order_of_zero_is_unfilled():
    assert fill_market_order(market(0), 100.0, DATE, spread=0.25).unfilled


def test_limit_buy_fills_at_limit():
    order = limit(1, 99.5)
    below = fill_limit_order(order, 99.0, DATE)
    assert (below.qty, below.price) == (1, 99.5)
    assert fill_limit_order(order, 99.5, DATE).filled
    assert fill_limit_order(order, 99.75, DATE).unfilled


def test_limit_sell_fills_at_limit():
    order = limit(-1, 100.5)
    above = fill_limit_order(order, 101.0, DATE)
    assert (above.qty, above.price) == (-1, 100.5)
    assert fill_limit_order(order, 100.5, DATE).filled
    assert fill_limit_order(order, 100.25, DATE).unfilled


def test_fill_order_dispatches_on_type():
    assert fill_order(market(1), 100.0, DATE, 0.5).price == 100.5
    assert fill_order(limit(1, 99.0), 98.0, DATE, 0.5).price == 99.0


def test_fill_orders_rejects_two_fills():
    orders = ListOfOrders([limit(1, 101.0), limit(-1, 99.0)])
    with pytest.raises(ValueError) as err:
        fill_orders(orders, 100.0, DATE, 0.25)
    message = str(err.value)
    assert "2020-01-02 10:00" in message
    assert "price 100.0" in message
    assert "[101.0, 99.0]" in message


def test_fill_orders_none_filled():
    trade = fill_orders(ListOfOrders([limit(1, 99.0)]), 100.0, DATE, 0.25)
    assert trade.unfilled and trade.price == 100.0 and trade.fill_date == DATE
    assert fill_orders(ListOfOrders([]), 100.0, DATE, 0.25).unfilled


def test_fill_orders_one_fill():
    orders = ListOfOrders([limit(1, 99.0), limit(-1, 101.0)])
    trade = fill_orders(orders, 99.0, DATE, 0.25)
    assert (trade.qty, trade.price) == (1, 99.0)
