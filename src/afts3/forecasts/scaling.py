"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Forecast scalars, forecast diversification multipliers and capping.
"""  # noqa: E501

from typing import Literal

import numpy as np
import pandas as pd

from afts3.constants import FORECAST_CAP

EWMAC_SCALARS: dict[int, float] = {
    64: 1.91,
    32: 2.79,
    16: 4.1,
    8: 5.95,
    4: 8.53,
    2: 12.1,
}
CARRY_SCALAR = 30.0

_COMBINED_FDM: dict[int, float] = {
    1: 1.0,
    2: 1.02,
    3: 1.03,
    4: 1.23,
    5: 1.25,
    6: 1.27,
    7: 1.29,
    8: 1.32,
    9: 1.34,
    10: 1.35,
    11: 1.36,
    12: 1.38,
    13: 1.39,
    14: 1.41,
    15: 1.42,
    16: 1.44,
    17: 1.46,
    18: 1.48,
    19: 1.50,
    20: 1.53,
    21: 1.54,
    22: 1.55,
    25: 1.69,
    30: 1.81,
    35: 1.93,
    40: 2.00,
}

FDM_TABLES: dict[str, dict[int, float]] = {
    "trend": {1: 1.0, 2: 1.03, 3: 1.08, 4: 1.13, 5: 1.19, 6: 1.26},
    "carry": {1: 1.0, 2: 1.02, 3: 1.03, 4: 1.04},
    "combined": _COMBINED_FDM,
}


def cap(forecast: pd.Series, limit: float = FORECAST_CAP) -> pd.Series:
    """Clip a forecast to +/- limit.

    AFTS: ch7 · original: chapter7.calculate_forecast_for_ewmac
    """
    return forecast.clip(-limit, limit)


def get_fdm(
    rule_count: int, table: Literal["trend", "carry", "combined"] = "combined"
) -> float:
    """Forecast diversification multiplier for a number of rules.

    Trend and carry tables need an exact count; the combined table is linearly
    interpolated and returns 2.0 beyond its range.

    AFTS: ch11 · original: chapter11.get_fdm
    """
    data = FDM_TABLES[table]
    if table != "combined":
        return data[rule_count]
    x = list(data)
    y = list(data.values())
    return float(np.interp(rule_count, x, y, left=2.0, right=2.0))
