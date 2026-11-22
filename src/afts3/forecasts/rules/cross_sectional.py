"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Cross-sectional momentum: trend of an instrument relative to its asset class (chapter 19).
"""  # noqa: E501

import pandas as pd

from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.rules.prices import (
    _normalised_for_peers,
    _trend_on,
    asset_class_price,
    normalised_price,
    relative_price,
)
from afts3.forecasts.scaling import EWMAC_SCALARS


@register(
    "cross_sectional_momentum",
    needs=("universe",),
    choices={"fast_span": EWMAC_SCALARS.keys()},
)
def cross_sectional_momentum(inputs: RuleInputs, fast_span: int = 64) -> pd.Series:
    """EWMAC forecast of the price relative to the asset class (BUG-021 open).

    A one-member class has a relative price of exactly zero, which becomes NaN, so
    its forecast is NaN (or numerically zero where rounding leaves a residue).

    AFTS: ch19 · original: chapter11.calculate_forecast_for_ewmac applied to
    chapter19.relative_price_for_instrument
    """
    peers = _normalised_for_peers(inputs, "cross_sectional_momentum")
    own = normalised_price(inputs.adjusted_price, inputs.vol)
    price = relative_price(own, asset_class_price(peers))
    return _trend_on(inputs, price, fast_span)
