"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Percentage P&L including trading costs (chapter 5).
"""  # noqa: E501

import pandas as pd

from afts3.analytics.returns import price_point_pnl
from afts3.risk.volatility import VolEstimate
from afts3.timeseries import align_to_index
from afts3.trading.costs import historic_costs


def perc_returns_with_costs(
    position: pd.Series,
    adjusted_price: pd.Series,
    fx: pd.Series,
    multiplier: float,
    capital: float,
    vol: VolEstimate,
    cost_per_contract: float,
) -> pd.Series:
    """Percentage return in base currency after trading costs.

    Costs are subtracted in instrument currency, then the net P&L is converted
    with ``fx`` and divided by ``capital``.

    AFTS: ch5 · original: chapter5.calculate_perc_returns_with_costs
    """
    gross = price_point_pnl(position, adjusted_price) * multiplier
    costs = align_to_index(
        historic_costs(position, vol, cost_per_contract), gross.index
    )
    net = gross - costs
    return net * align_to_index(fx, net.index) / capital
