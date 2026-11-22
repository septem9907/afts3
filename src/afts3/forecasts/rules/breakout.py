"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Breakout rule (chapter 21): the price's position inside its rolling channel.
"""  # noqa: E501

import numpy as np
import pandas as pd

from afts3.forecasts.registry import RuleInputs, register

BREAKOUT_SCALARS: dict[int, float] = {
    10: 0.6,
    20: 0.67,
    40: 0.7,
    80: 0.73,
    160: 0.74,
    320: 0.74,
}


def breakout_raw(adjusted_price: pd.Series, horizon: int) -> pd.Series:
    """Position in the rolling channel, from -20 to +20, smoothed (not scaled).

    ``40 * (price - mid) / (max - min)`` over the last ``horizon`` rows
    (``min_periods=1``), then an EWM of span ``ceil(horizon / 4)``. A flat
    window (including the first row) has no channel: 0 / 0 is NaN, which the EWM
    skips.

    AFTS: ch21 · original: chapter21.calculate_forecast_for_breakout
    """
    max_price = adjusted_price.rolling(horizon, min_periods=1).max()
    min_price = adjusted_price.rolling(horizon, min_periods=1).min()
    mean_price = (max_price + min_price) / 2
    raw = 40 * (adjusted_price - mean_price) / (max_price - min_price)
    return raw.ewm(span=int(np.ceil(horizon / 4))).mean()


@register("breakout")
def breakout(
    inputs: RuleInputs, horizon: int = 10, scalar: float | None = None
) -> pd.Series:
    """Breakout forecast: ``breakout_raw`` times the scalar; no rule-level cap.

    ``scalar=None`` takes the book's value for the horizon (``BREAKOUT_SCALARS``);
    a horizon outside the table needs an explicit ``scalar``.

    AFTS: ch21 · original: chapter21.breakout
    """
    if scalar is None:
        if horizon not in BREAKOUT_SCALARS:
            raise ValueError(
                f"breakout: no scalar for horizon {horizon}; pass `scalar` or use "
                f"a horizon in {sorted(BREAKOUT_SCALARS)}"
            )
        scalar = BREAKOUT_SCALARS[horizon]
    return breakout_raw(inputs.adjusted_price, horizon) * scalar
