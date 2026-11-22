"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Acceleration rule (chapter 23): the change in an EWMAC forecast over its fast span.
"""  # noqa: E501

import pandas as pd

from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import EWMAC_SCALARS, cap


@register("accel", choices={"fast_span": EWMAC_SCALARS.keys()})
def accel(inputs: RuleInputs, fast_span: int, scalar: float) -> pd.Series:
    """Scaled, uncapped EWMAC minus its value ``fast_span`` rows earlier, capped.

    The EWMAC (slow span 4x the fast span) is risk adjusted and multiplied by its
    book scalar but not capped; the difference is multiplied by ``scalar`` (BUG-017:
    applied once, here; BUG-022 open: the book's two ``fast_span=16`` rules are kept).

    AFTS: ch23 · original: chapter23.calculate_forecast_for_accel
    """
    raw = ewmac(inputs.adjusted_price, fast_span, 4 * fast_span)
    scaled = raw / inputs.vol.daily_price_terms() * EWMAC_SCALARS[fast_span]
    return cap((scaled - scaled.shift(fast_span)) * scalar)
