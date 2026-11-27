"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Hourly event simulator: orders posted on one bar are filled on the next (chapter 26).
"""  # noqa: E501

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from afts3.backtest.event.fills import fill_orders
from afts3.backtest.event.orders import ListOfOrders, Order, Trade
from afts3.timeseries import values_before


@dataclass(frozen=True)
class Bar:
    """What the order function sees at one bar.

    ``price`` and every entry of ``values`` were known strictly before ``date``.

    AFTS: new
    """

    date: pd.Timestamp
    price: float
    position: int
    values: Mapping[str, float]


OrderFunction = Callable[[Bar], ListOfOrders]
"""Decides the orders to post at a bar. AFTS: new"""


def simulate_trades(
    hourly_price: pd.Series,
    values: Mapping[str, pd.Series],
    order_function: OrderFunction,
    spread: float,
) -> list[Trade]:
    """Run the strategy bar by bar and return the fills.

    Walk through the hourly stamps from the second one on. At each stamp the
    price, and every series in ``values``, is the last row strictly before the
    stamp, so nothing from the stamp itself is ever used. Each series is looked
    up once for all stamps, not bar by bar; a series with an unsorted index
    raises ``ValueError``.

    If the price is NaN the bar is skipped: nothing is filled, the order
    function is not called and the orders posted earlier stay pending until a
    bar with a price. Otherwise the pending orders are tried against that price
    (market orders pay the spread, limit orders fill at their limit); the
    position is updated by the fill; and the order function is called with a
    ``Bar``. The orders it returns replace the pending ones, so an order that
    does not fill at the very next price is dropped.

    An order is therefore decided on one price and filled on the next. The fill
    is stamped with the bar at which it happens, one bar after the price it used
    (NOTE-020, kept): only the stamp is late, which matters for month buckets
    and the cost deflator, not for the price. Orders left pending after the last
    bar are never filled.

    A price of plus or minus infinity raises ``ValueError`` naming the date, and so
    does an order function that does not return a list of ``Order``.

    The hourly index must be sorted and free of duplicates and ``spread`` finite
    and not negative, otherwise ``ValueError``; fewer than two bars give ``[]``.

    AFTS: ch26 · original: chapter26.calculate_trades_for_instrument
    """
    if (
        isinstance(spread, bool)
        or not isinstance(spread, (int, float, np.integer, np.floating))
        or not (np.isfinite(spread) and spread >= 0)
    ):
        raise ValueError(f"spread must be finite and not negative, got {spread!r}")
    index = hourly_price.index
    if not (index.is_monotonic_increasing and index.is_unique):
        raise ValueError("hourly_price needs a sorted index without duplicates")
    if len(index) < 2:
        return []

    dates = index[1:]
    prices = values_before(hourly_price, dates).to_numpy()
    looked_up = {}
    for name, series in values.items():
        if not isinstance(series.index, pd.DatetimeIndex):
            raise ValueError(f"values series {name!r} needs a DatetimeIndex")
        try:
            looked_up[name] = values_before(series, dates).to_numpy()
        except (ValueError, TypeError) as error:
            raise ValueError(f"values series {name!r}: {error}") from error

    trades: list[Trade] = []
    pending = ListOfOrders([])
    position = 0
    for i, date in enumerate(dates):
        price = float(prices[i])
        if np.isnan(price):
            continue
        if not np.isfinite(price):
            raise ValueError(f"hourly price before {date} is infinite: {price!r}")
        trade = fill_orders(pending, price, date, spread)
        if trade.filled:
            trades.append(trade)
            position += trade.qty
        bar = Bar(
            date=date,
            price=price,
            position=position,
            values={name: float(array[i]) for name, array in looked_up.items()},
        )
        posted = order_function(bar)
        if not isinstance(posted, (list, tuple)) or not all(
            isinstance(order, Order) for order in posted
        ):
            raise ValueError(
                f"order_function must return a list of Order at {bar.date}, "
                f"got {posted!r}"
            )
        pending = ListOfOrders(posted)
    return trades
