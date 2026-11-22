"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

EWMAC trend rule and trend filter (chapters 5 to 9).
"""  # noqa: E501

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
