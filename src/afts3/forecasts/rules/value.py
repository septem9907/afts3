"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Value rule (chapter 22): bet against the relative price's multi-year outperformance.
"""  # noqa: E501

import pandas as pd

from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.rules.prices import (
    _normalised_for_peers,
    asset_class_price,
    normalised_price,
    relative_price,
)

VALUE_SCALAR = 7.27


def value_raw(
    relative_price: pd.Series, horizon_years: int, smooth: int = 32
) -> pd.Series:
    """Minus the relative price's average daily outperformance, smoothed (not scaled).

    ``-(rp - rp.shift(256 x years)) / (256 x years)``, smoothed by an EWM of span
    ``smooth`` (``min_periods=1``). BUG-019: the original passes ``smooth``
    positionally, which pandas reads as ``com``; the port uses ``span``.

    AFTS: ch22 · original: chapter22.calculate_forecast_for_value
    """
    horizon_days = BUSINESS_DAYS_IN_YEAR * horizon_years
    outperformance = (
        relative_price - relative_price.shift(horizon_days)
    ) / horizon_days
    return (-outperformance).ewm(span=smooth, min_periods=1).mean()


@register("value", needs=("universe",))
def value(
    inputs: RuleInputs,
    horizon_years: int = 5,
    smooth: int = 32,
    scalar: float | None = None,
) -> pd.Series:
    """Value forecast: ``value_raw`` of the relative price, times the scalar.

    The scalar (default 7.27) is applied once (BUG-017). Like the original there is
    no rule-level cap (the combined forecast is capped by the engine). Exact zeros of
    the relative price (a one-member class) are NaN, so the forecast is NaN.

    AFTS: ch22 · original: chapter22.value
    """
    peers = _normalised_for_peers(inputs, "value")
    own = normalised_price(inputs.adjusted_price, inputs.vol)
    rel = relative_price(own, asset_class_price(peers))
    scale = VALUE_SCALAR if scalar is None else scalar
    return value_raw(rel, horizon_years, smooth) * scale
