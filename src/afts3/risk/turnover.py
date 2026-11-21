"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Turnover (chapter 3).
"""  # noqa: E501

import pandas as pd

from afts3.constants import BUSINESS_DAYS_IN_YEAR


def annual_turnover(position: pd.Series, average_position: pd.Series) -> float:
    """Average annual turnover in units of the average position.

    AFTS: ch3 · original: chapter3.calculate_turnover
    """
    daily_trades = position.diff()
    as_proportion = daily_trades.abs() / average_position.shift(1)
    return float(as_proportion.mean() * BUSINESS_DAYS_IN_YEAR)
