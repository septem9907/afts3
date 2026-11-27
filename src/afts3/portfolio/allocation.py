"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Dynamic allocation between two strategies by their relative performance (chapter 16).
"""  # noqa: E501

import pandas as pd

from afts3.constants import BUSINESS_DAYS_IN_YEAR


def allocation_weight(
    returns_a: pd.Series,
    returns_b: pd.Series,
    risk_target: float,
    window: int = BUSINESS_DAYS_IN_YEAR,
    smooth_span: int = 30,
    lag: int = 1,
) -> pd.Series:
    """Weight of strategy A from its trailing performance relative to B.

    ``clip(0.5 + (a - b).rolling(window).sum() / risk_target / 2, 0, 1)``, smoothed
    with ``ewm(span=smooth_span)`` (BUG-005 fixed) and lagged by ``lag`` days so the
    weight of day t only uses returns to day t-1 (BUG-020 fixed). ``lag=0``
    reproduces the original's same-day timing.

    AFTS: ch16 · original: chapter16 (``__main__``)
    """
    relative = (returns_a - returns_b).rolling(window).sum() / risk_target
    clipped = (0.5 + relative / 2).clip(lower=0, upper=1)
    return clipped.ewm(span=smooth_span).mean().shift(lag)


def allocate_between_strategies(
    returns_a: pd.Series,
    returns_b: pd.Series,
    weight: pd.Series,
    start_a: float = 0.6,
    start_b: float = 0.4,
) -> pd.Series:
    """Portfolio return ``a * start_a * w + b * start_b * (1 - w)``.

    The leg weights ``start_a * w`` and ``start_b * (1 - w)`` do not sum to one
    (NOTE-009, kept).

    AFTS: ch16 · original: chapter16 (``__main__``)
    """
    return returns_a * start_a * weight + returns_b * start_b * (1 - weight)
