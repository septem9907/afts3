"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Filling orders against an hourly price (chapter 26).
"""  # noqa: E501

import numpy as np
import pandas as pd

from afts3.backtest.event.orders import ListOfOrders, Order, OrderType, Trade


def _check_price(price: float, fill_date: pd.Timestamp) -> None:
    if not np.isfinite(price):
        raise ValueError(f"price must be finite at {fill_date}, got {price!r}")


def _check_spread(spread: float, fill_date: pd.Timestamp) -> None:
    if not np.isfinite(spread):
        raise ValueError(f"spread must be finite at {fill_date}, got {spread!r}")


def round_to_tick(price: float, tick_size: float) -> float:
    """Round ``price`` to the nearest multiple of ``tick_size``.

    AFTS: ch26 · original:
    chapter26.get_limit_price_given_resulting_position_with_tick_size_applied
    """
    if not (np.isfinite(tick_size) and tick_size > 0):
        raise ValueError(f"tick_size must be finite and positive, got {tick_size!r}")
    return float(np.round(price / tick_size) * tick_size)


def fill_market_order(
    order: Order, price: float, fill_date: pd.Timestamp, spread: float
) -> Trade:
    """Fill a market order at ``price`` plus (buy) or minus (sell) the spread.

    The whole spread is paid, not half of it (NOTE-022, kept: conservative).

    AFTS: ch26 · original: chapter26.fill_market_order
    """
    if order.order_type != OrderType.MARKET:
        raise ValueError(f"fill_market_order needs a market order, got {order}")
    _check_price(price, fill_date)
    _check_spread(spread, fill_date)
    if order.is_buy:
        return Trade(qty=order.qty, fill_date=fill_date, price=price + spread)
    if order.is_sell:
        return Trade(qty=order.qty, fill_date=fill_date, price=price - spread)
    return Trade(qty=0, fill_date=fill_date, price=price)


def fill_limit_order(order: Order, price: float, fill_date: pd.Timestamp) -> Trade:
    """Fill a limit order if ``price`` is at or beyond the limit, at the limit.

    A buy fills when ``price <= limit``, a sell when ``price >= limit``. The fill
    is at the limit even when the market is already further away, which is worse
    than the market price (NOTE-023, kept: conservative).

    AFTS: ch26 · original: chapter26.fill_limit_order
    """
    if order.order_type != OrderType.LIMIT:
        raise ValueError(f"fill_limit_order needs a limit order, got {order}")
    _check_price(price, fill_date)
    if order.is_buy and price > order.limit_price:
        return Trade(qty=0, fill_date=fill_date, price=price)
    if order.is_sell and price < order.limit_price:
        return Trade(qty=0, fill_date=fill_date, price=price)
    return Trade(qty=order.qty, fill_date=fill_date, price=order.limit_price)


def fill_order(
    order: Order, price: float, fill_date: pd.Timestamp, spread: float
) -> Trade:
    """Fill one order according to its type.

    AFTS: ch26 · original: chapter26.fill_order
    """
    if order.order_type == OrderType.MARKET:
        return fill_market_order(order, price, fill_date, spread)
    if order.order_type == OrderType.LIMIT:
        return fill_limit_order(order, price, fill_date)
    raise ValueError(f"order type not recognised: {order.order_type!r}")


def fill_orders(
    orders: ListOfOrders, price: float, fill_date: pd.Timestamp, spread: float
) -> Trade:
    """Fill a list of orders against one price: at most one of them may fill.

    Returns the filled trade, or an unfilled one (``qty == 0``). Two fills
    raise ``ValueError`` naming the date and the prices.

    AFTS: ch26 · original: chapter26.fill_list_of_orders
    """
    _check_price(price, fill_date)
    trades = [fill_order(order, price, fill_date, spread) for order in orders]
    filled = [trade for trade in trades if trade.filled]
    if not filled:
        return Trade(qty=0, fill_date=fill_date, price=price)
    if len(filled) == 1:
        return filled[0]
    raise ValueError(
        f"more than one order filled at {fill_date} (price {price}, fill prices "
        f"{[trade.price for trade in filled]}): impossible at a single level"
    )
