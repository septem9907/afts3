"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

EWMAC trend rule and trend filter (chapters 5 to 9) and the chapter 12 adjusted trend.
"""  # noqa: E501

import numpy as np
import pandas as pd

from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.scaling import EWMAC_SCALARS, cap


def ewmac(
    adjusted_price: pd.Series, fast_span: int = 16, slow_span: int = 64
) -> pd.Series:
    """Fast minus slow exponentially weighted moving average.

    AFTS: ch5 · original: chapter5.ewmac
    """
    slow = adjusted_price.ewm(span=slow_span, min_periods=2).mean()
    fast = adjusted_price.ewm(span=fast_span, min_periods=2).mean()
    return fast - slow


@register("ewmac", choices={"fast_span": EWMAC_SCALARS.keys()})
def ewmac_forecast(inputs: RuleInputs, fast_span: int = 64) -> pd.Series:
    """Scaled and capped EWMAC forecast with slow span 4x the fast span.

    AFTS: ch7 · original: chapter7.calculate_forecast_for_ewmac
    """
    raw = ewmac(inputs.adjusted_price, fast_span, 4 * fast_span)
    risk_adjusted = raw / inputs.vol.daily_price_terms()
    return cap(risk_adjusted * EWMAC_SCALARS[fast_span])


def trend_filter_position(
    adjusted_price: pd.Series, average_position: pd.Series, long_short: bool
) -> pd.Series:
    """Zero (or flip the sign of) the position when EWMAC(16, 64) is negative.

    AFTS: ch5 · original: chapter5.calculate_position_with_trend_filter_applied
    (and chapter6 symmetric variant when long_short)
    """
    filtered = average_position.copy()
    bearish = ewmac(adjusted_price) < 0
    if long_short:
        filtered[bearish] = -filtered[bearish]
    else:
        filtered[bearish] = 0
    return filtered


def double_v(forecast: pd.Series) -> pd.Series:
    """Double-V transform of the span-2 forecast (NOTE-008: +20 stays 20).

    Beyond +-20 the forecast is zeroed; [-20, -10) maps to -2f - 40,
    [-10, 10) to 2f and [10, 20) to -2f + 40. Exactly +20 matches no mask and
    is left unchanged; NaN stays NaN.

    AFTS: ch12 · original: chapter12.double_v
    """
    conditions = [
        (forecast >= -20) & (forecast < -10),
        (forecast >= -10) & (forecast < 10),
        (forecast >= 10) & (forecast < 20),
        forecast < -20,
        forecast > 20,
    ]
    choices = [-2 * forecast - 40, 2 * forecast, -2 * forecast + 40, 0.0, 0.0]
    result = np.select(conditions, choices, default=forecast.to_numpy(dtype=float))
    return pd.Series(result, index=forecast.index, name=forecast.name)


def scale_and_cap(forecast: pd.Series) -> pd.Series:
    """Multiply by 1.25 and clip at +-(1.25 x 15) = +-18.75.

    AFTS: ch12 · original: chapter12.scale_and_cap
    """
    return (1.25 * forecast).clip(-1.25 * 15, 1.25 * 15)


@register("adjusted_trend", choices={"fast_span": EWMAC_SCALARS.keys()})
def adjusted_trend(
    inputs: RuleInputs, fast_span: int = 64, scalar: float | None = None
) -> pd.Series:
    """EWMAC forecast with the chapter 12 adjustments by span.

    Span 2 goes through `double_v`; spans 4 and 64 through `scale_and_cap`;
    the others are capped at +-20. ``scalar`` overrides the book's scalar.

    AFTS: ch12 · original: chapter12.calculate_forecast_for_ewmac_and_adjustment
    """
    raw = ewmac(inputs.adjusted_price, fast_span, 4 * fast_span)
    risk_adjusted = raw / inputs.vol.daily_price_terms()
    scaled = risk_adjusted * (EWMAC_SCALARS[fast_span] if scalar is None else scalar)
    if fast_span == 2:
        return double_v(scaled)
    if fast_span in (4, 64):
        return scale_and_cap(scaled)
    return cap(scaled)
