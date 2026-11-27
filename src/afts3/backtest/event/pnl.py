"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

P&L from the trades of the event simulator (chapter 26).
"""  # noqa: E501

import numpy as np
import pandas as pd

from afts3.backtest.event.orders import Trade
from afts3.backtest.pnl import perc_returns_with_costs
from afts3.risk.volatility import VolEstimate


def trades_frame(trades: list[Trade]) -> pd.DataFrame:
    """Trades as a frame indexed by fill date, with ``qty`` and ``price``.

    ``qty`` is ``int64`` and ``price`` ``float64`` also when there is no trade,
    where the index is an empty ``DatetimeIndex``.

    AFTS: ch26 · original: chapter26.calculate_perc_returns_from_trade_list
    """
    index = pd.DatetimeIndex([trade.fill_date for trade in trades])
    return pd.DataFrame(
        {
            "qty": pd.Series(
                [trade.qty for trade in trades], index=index, dtype="int64"
            ),
            "price": pd.Series(
                [trade.price for trade in trades], index=index, dtype="float64"
            ),
        }
    )


def perc_returns_from_trades(
    trades: pd.DataFrame,
    fx: pd.Series,
    multiplier: float,
    capital: float,
    vol: VolEstimate,
    commission: float,
) -> pd.Series:
    """Percentage return, on fixed capital, of the position the trades build.

    The position is the cumulative quantity and the price the trade price, so the
    return exists only on trade dates and is marked at trade prices: the first
    row is NaN (its commission is never charged), the position after the last
    trade is never marked, and the costs are those of
    ``perc_returns_with_costs`` (deflated by the final vol; NOTE-001, NOTE-021).
    No trade gives an empty float series. A final vol in price terms that is
    missing, zero, negative or infinite (a bad last daily price) is a
    ``ValueError``: it would turn the costs into NaN, infinity or income.

    AFTS: ch26 · original: chapter26.calculate_perc_returns_from_trade_list
    """
    if trades.empty:
        return pd.Series(dtype="float64", index=pd.DatetimeIndex([]))
    daily_vol = vol.daily_price_terms()
    last = float(daily_vol.iloc[-1]) if len(daily_vol) else np.nan
    if not (np.isfinite(last) and last > 0):
        raise ValueError(
            "the final daily vol in price terms (vol times the last daily price) "
            f"deflates the commission and must be finite and positive, got {last!r}"
        )
    return perc_returns_with_costs(
        trades["qty"].cumsum(),
        trades["price"],
        fx,
        multiplier,
        capital,
        vol,
        commission,
    )
