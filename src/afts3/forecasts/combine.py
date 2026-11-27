"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Combining forecasts across rules.
"""  # noqa: E501

import pandas as pd

from afts3.forecasts.scaling import cap


def combine_forecasts(
    forecasts: list[pd.Series], weights: list[float] | None, fdm: float
) -> pd.Series:
    """Weighted mean of forecasts times FDM, capped.

    Equal weights reproduce the original row-wise mean (NaN skipped). Explicit
    weights are renormalised over the rules present on each row (new).

    AFTS: ch11 · original: chapter11.calculate_combined_forecast
    """
    frame = pd.concat(forecasts, axis=1, sort=True)
    if weights is None:
        combined = frame.mean(axis=1)
    else:
        w = pd.Series(weights, index=frame.columns, dtype="float64")
        present = frame.notna()
        numerator = frame.mul(w, axis=1).sum(axis=1, skipna=True)
        denominator = present.mul(w, axis=1).sum(axis=1)
        combined = (numerator / denominator.where(denominator != 0)).where(
            present.any(axis=1)
        )
    return cap(combined * fdm)
