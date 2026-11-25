"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Orders and trades of the hourly event simulator (chapter 26).
"""  # noqa: E501

import math
from dataclasses import dataclass
from enum import Enum

import numpy as np
import pandas as pd


class OrderType(Enum):
    """Kind of order: filled at the market (with the spread) or at a limit.

    AFTS: ch26 · original: chapter26.OrderType
    """

    MARKET = "market"
    LIMIT = "limit"


@dataclass(frozen=True)
class Order:
    """An order of ``qty`` contracts (positive buys, negative sells).

    A market order has no limit price (it stays NaN). A limit order must have a
    finite one: the original filled a NaN limit at NaN (BUG-031), so this is a
    ``ValueError``. ``qty`` must be an integer (numpy integers are accepted).

    AFTS: ch26 · original: chapter26.Order
    """

    order_type: OrderType
    qty: int
    limit_price: float = math.nan

    def __post_init__(self) -> None:
        if not isinstance(self.order_type, OrderType):
            raise ValueError(
                f"order_type must be an OrderType, got {self.order_type!r}"
            )
        if isinstance(self.qty, bool) or not isinstance(self.qty, (int, np.integer)):
            raise ValueError(f"qty must be an integer, got {self.qty!r}")
        object.__setattr__(self, "qty", int(self.qty))
        price = self.limit_price
        if isinstance(price, bool) or not isinstance(
            price, (int, float, np.integer, np.floating)
        ):
            raise ValueError(f"limit_price must be a number, got {price!r}")
        object.__setattr__(self, "limit_price", float(price))
        if self.order_type == OrderType.LIMIT and not math.isfinite(self.limit_price):
            raise ValueError(
                f"a limit order needs a finite limit_price, got {self.limit_price!r}"
            )

    @property
    def is_buy(self) -> bool:
        """True when ``qty`` is positive.

        AFTS: ch26 · original: chapter26.Order.is_buy
        """
        return self.qty > 0

    @property
    def is_sell(self) -> bool:
        """True when ``qty`` is negative.

        AFTS: ch26 · original: chapter26.Order.is_sell
        """
        return self.qty < 0


class ListOfOrders(list[Order]):
    """The orders posted for one bar (a ``list``, as in the original).

    AFTS: ch26 · original: chapter26.ListOfOrders
    """

    def drop_buy_limits(self) -> "ListOfOrders":
        """New list without the buy limit orders; market orders are kept.

        AFTS: ch26 · original: chapter26.ListOfOrders.drop_buy_limits
        """
        return self.drop_signed_limit_orders(1)

    def drop_sell_limits(self) -> "ListOfOrders":
        """New list without the sell limit orders; market orders are kept.

        AFTS: ch26 · original: chapter26.ListOfOrders.drop_sell_limits
        """
        return self.drop_signed_limit_orders(-1)

    def drop_signed_limit_orders(self, order_sign: int) -> "ListOfOrders":
        """New list without the limit orders whose sign is ``order_sign``.

        AFTS: ch26 · original: chapter26.ListOfOrders.drop_signed_limit_orders
        """
        return ListOfOrders(
            [
                order
                for order in self
                if order.order_type == OrderType.MARKET
                or int(np.sign(order.qty)) != order_sign
            ]
        )


@dataclass(frozen=True)
class Trade:
    """A fill of ``qty`` contracts at ``price``, stamped ``fill_date``.

    ``qty == 0`` means nothing was filled (``price`` is then the bar's price).
    ``price`` is the original's ``current_price``.

    AFTS: ch26 · original: chapter26.Trade
    """

    qty: int
    fill_date: pd.Timestamp
    price: float = math.nan

    @property
    def filled(self) -> bool:
        """True when something was filled.

        AFTS: ch26 · original: chapter26.Trade.filled
        """
        return not self.unfilled

    @property
    def unfilled(self) -> bool:
        """True when ``qty`` is zero.

        AFTS: ch26 · original: chapter26.Trade.unfilled
        """
        return self.qty == 0
