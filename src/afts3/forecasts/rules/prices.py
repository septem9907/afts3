"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Price transforms used by forecast rules: the synthetic spot price (chapter 14).
"""  # noqa: E501

import pandas as pd

from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.rules.carry import annualised_carry
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import EWMAC_SCALARS, cap

SECONDS_IN_YEAR = 60 * 60 * 24 * 365.25


def synthetic_spot(adjusted_price: pd.Series, carry: pd.DataFrame) -> pd.Series:
    """Adjusted price minus the cumulated carry earned between carry dates.

    The annualised carry is multiplied by the years elapsed since the previous
    carry date and cumulated on the carry index; the result is on the union of
    the price and carry dates, with no forward-fill (NaN where carry is NaN).

    AFTS: ch14 · original: chapter14.calculate_synthetic_spot
    """
    ann_carry = annualised_carry(carry)
    years = ann_carry.index.to_series().diff().dt.total_seconds() / SECONDS_IN_YEAR
    carry_per_period = years.fillna(0.0) * ann_carry
    return adjusted_price - carry_per_period.cumsum()


@register("spot_trend", needs=("carry",), choices={"fast_span": EWMAC_SCALARS.keys()})
def spot_trend(inputs: RuleInputs, fast_span: int = 64) -> pd.Series:
    """EWMAC forecast of the synthetic spot, scaled by the instrument's own vol.

    AFTS: ch14 · original: chapter11.calculate_forecast_for_ewmac applied to
    chapter14.calculate_synthetic_spot
    """
    if inputs.carry is None:
        raise ValueError("spot_trend rule needs carry data")
    spot = synthetic_spot(inputs.adjusted_price, inputs.carry)
    raw = ewmac(spot, fast_span, 4 * fast_span)
    risk_adjusted = raw / inputs.vol.daily_price_terms()
    return cap(risk_adjusted * EWMAC_SCALARS[fast_span])
