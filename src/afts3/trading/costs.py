"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Trading cost model (chapter 5).
"""  # noqa: E501

import pandas as pd

from afts3.risk.volatility import VolEstimate
from afts3.timeseries import align_to_index


def deflated_cost_per_contract(vol: VolEstimate, cost_per_contract: float) -> pd.Series:
    """Cost per contract through history, scaled by volatility.

    The current cost is deflated back in time in proportion to daily price
    volatility. The scaling divides by the last volatility value, which uses
    future information; this is deliberate in the book (NOTE-001). An empty vol
    series raises ``ValueError`` (no data).

    AFTS: ch5 · original: chapter5.calculate_deflated_costs
    """
    stdev_daily_price = vol.daily_price_terms()
    if stdev_daily_price.empty:
        raise ValueError("deflated_cost_per_contract: the vol series has no data")
    cost_deflator = stdev_daily_price / stdev_daily_price.iloc[-1]
    return cost_per_contract * cost_deflator


def historic_costs(
    position: pd.Series, vol: VolEstimate, cost_per_contract: float
) -> pd.Series:
    """Cost of trading the rounded position, using vol-deflated unit costs.

    AFTS: ch5 · original: chapter5.calculate_costs_deflated_for_vol
    """
    rounded = position.round()
    abs_trades = rounded.diff().abs()
    unit_cost = deflated_cost_per_contract(vol, cost_per_contract)
    return abs_trades * align_to_index(unit_cost, abs_trades.index)
