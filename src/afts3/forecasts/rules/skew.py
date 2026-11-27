"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Skew rule (chapter 24): negative rolling skew of daily percentage returns.
"""  # noqa: E501

import pandas as pd

from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.scaling import cap

SKEW_SCALARS: dict[int, float] = {60: 33.3, 120: 37.2, 240: 39.2}


def skew_raw(
    adjusted_price: pd.Series, current_price: pd.Series, horizon: int
) -> pd.Series:
    """Minus the rolling skew of percentage returns, smoothed (not scaled).

    Returns are the adjusted price change over the previous day's current price;
    the skew is over ``horizon`` rows, smoothed by an EWM of span
    ``int(horizon / 4)`` (``min_periods=1``).

    AFTS: ch24 · original: chapter24.calculate_forecast_for_skew
    """
    perc_returns = adjusted_price.diff() / current_price.shift(1)
    raw = -perc_returns.rolling(horizon).skew()
    return raw.ewm(span=int(horizon / 4), min_periods=1).mean()


@register("skew")
def skew(
    inputs: RuleInputs, horizon: int = 60, scalar: float | None = None
) -> pd.Series:
    """Skew forecast: ``skew_raw`` times the scalar, capped (BUG-017: applied once).

    ``scalar=None`` takes the book's value for the horizon (``SKEW_SCALARS``); a
    horizon outside the table needs an explicit ``scalar``.

    AFTS: ch24 · original: chapter24.skew
    """
    if scalar is None:
        if horizon not in SKEW_SCALARS:
            raise ValueError(
                f"skew: no scalar for horizon {horizon}; pass `scalar` or use "
                f"a horizon in {sorted(SKEW_SCALARS)}"
            )
        scalar = SKEW_SCALARS[horizon]
    return cap(skew_raw(inputs.adjusted_price, inputs.current_price, horizon) * scalar)
