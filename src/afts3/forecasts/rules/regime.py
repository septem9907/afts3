"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Volatility-regime attenuation of forecasts (chapter 13).
"""  # noqa: E501

from bisect import bisect_left, insort

import numpy as np
import pandas as pd

from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.rules.carry import smoothed_carry
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import EWMAC_SCALARS, cap

CARRY_REGIME_SCALAR = 23.0


def normalised_vol(
    vol: pd.Series, window: int = 2500, min_periods: int = 10
) -> pd.Series:
    """Volatility divided by its rolling (ten-year) mean.

    AFTS: ch13 · original: chapter13.calculate_normalised_vol
    """
    return vol / vol.rolling(window, min_periods=min_periods).mean()


def expanding_quantile(values: pd.Series) -> pd.Series:
    """Share of earlier rows strictly below each value, over the row count so far.

    Row ``i`` is ``count(values[:i] < values[i]) / (i + 1)``. A NaN never counts
    as below and a NaN row has count 0, exactly as the original's loop. Uses a
    binary search over a sorted list of the earlier non-NaN values: O(log n)
    comparisons per row plus a list insertion whose memmove is O(n) but very
    cheap, so it is fast for daily series of any realistic length (about 0.1 s
    for 48 000 rows), unlike the original's O(n^2) Python loop.

    AFTS: ch13 · original: chapter13.quantile_of_points_in_data_series
    """
    data = values.to_numpy(dtype=float)
    seen: list[float] = []
    counts = np.zeros(len(data))
    for i, value in enumerate(data):
        if value == value:  # not NaN
            counts[i] = bisect_left(seen, value)
            insort(seen, value)
    return pd.Series(counts / np.arange(1, len(data) + 1), index=values.index)


def regime_multiplier(quantile: pd.Series) -> pd.Series:
    """Map a vol quantile to a forecast multiplier, ``2 - 1.5 q``; NaN gives 1.0.

    AFTS: ch13 · original: chapter13.multiplier_function
    """
    return (2 - 1.5 * quantile).fillna(1.0)


def vol_attenuation(vol: pd.Series, smooth_span: int = 10) -> pd.Series:
    """Smoothed forecast attenuation from the volatility regime (BUG-016: from vol).

    AFTS: ch13 · original: chapter13.get_attenuation
    """
    quantile = expanding_quantile(normalised_vol(vol))
    return regime_multiplier(quantile).ewm(span=smooth_span).mean()


@register("ewmac_vol_regime", choices={"fast_span": EWMAC_SCALARS.keys()})
def ewmac_vol_regime(
    inputs: RuleInputs, fast_span: int = 64, scalar: float | None = None
) -> pd.Series:
    """EWMAC attenuated by the vol regime before the scalar, then capped.

    ``scalar=None`` takes the book's scalar for ``fast_span``.

    AFTS: ch13 · original: chapter13.calculate_forecast_for_ewmac_with_optional_vol_scaling
    """  # noqa: E501
    raw = ewmac(inputs.adjusted_price, fast_span, 4 * fast_span)
    risk_adjusted = raw / inputs.vol.daily_price_terms()
    attenuated = risk_adjusted * vol_attenuation(inputs.vol.values)
    return cap(attenuated * (EWMAC_SCALARS[fast_span] if scalar is None else scalar))


@register("carry_vol_regime", needs=("carry",))
def carry_vol_regime(
    inputs: RuleInputs, span: int, scalar: float | None = None
) -> pd.Series:
    """Carry attenuated by the vol regime, scaled (default 23) and capped.

    AFTS: ch13 · original: chapter13.calculate_forecast_for_carry_with_optional_vol_scaling
    """  # noqa: E501
    if inputs.carry is None:
        raise ValueError("carry_vol_regime rule needs carry data")
    smooth = smoothed_carry(inputs.carry, inputs.vol, span)
    attenuated = smooth * vol_attenuation(inputs.vol.values)
    return cap(attenuated * (CARRY_REGIME_SCALAR if scalar is None else scalar))
