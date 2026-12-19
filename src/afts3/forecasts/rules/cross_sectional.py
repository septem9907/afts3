"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Cross-sectional momentum (chapter 19) and cross-sectional carry (chapter 20): an
instrument relative to its asset class.
"""  # noqa: E501

import numpy as np
import pandas as pd

from afts3.forecasts.registry import RuleInputs, Universe, register
from afts3.forecasts.rules.carry import carry_forecast
from afts3.forecasts.rules.prices import (
    trend_forecast_of,
    universe_relative_price,
)
from afts3.forecasts.scaling import EWMAC_SCALARS


@register(
    "cross_sectional_momentum",
    needs=("universe",),
    choices={"fast_span": EWMAC_SCALARS.keys()},
)
def cross_sectional_momentum(
    inputs: RuleInputs, fast_span: int = 64, scalar: float | None = None
) -> pd.Series:
    """EWMAC forecast of the price relative to the asset class (BUG-021 open).

    A one-member class has a relative price of exactly zero, which becomes NaN, so
    its forecast is NaN (or numerically zero where rounding leaves a residue).

    AFTS: ch19 · original: chapter11.calculate_forecast_for_ewmac applied to
    chapter19.relative_price_for_instrument
    """
    price = universe_relative_price(inputs, "cross_sectional_momentum")
    return trend_forecast_of(price, inputs, fast_span, scalar)


RELATIVE_CARRY_SCALAR = 50.0


def median_class_carry(universe: Universe, code: str, span: int) -> pd.Series:
    """Median carry forecast over the instrument's asset class, including itself.

    Each member's forecast is its smoothed vol-adjusted carry x30 capped at +-20
    (:func:`afts3.forecasts.rules.carry.carry_forecast`), so the median lives on
    the union of the members' dates; a member without a value on a date is
    skipped. ``span`` is forwarded (the original's median helpers drop it and use
    their default of 90, the same at the recipe's span).

    Computed once per run for each class and span (shared: do not change).

    AFTS: ch20 · original: chapter20.median_carry_for_asset_class
    """
    peers = universe.peers(code)
    asset_class = universe.asset_classes[code]

    def compute() -> pd.Series:
        forecasts = []
        for peer in peers:
            carry = universe.members[peer]
            if carry.carry is None:
                raise ValueError(
                    f"cross_sectional_carry rule needs carry data for {peer!r}"
                )
            forecasts.append(
                universe.once(
                    ("carry_forecast", peer, span),
                    lambda carry=carry: carry_forecast(carry, span),
                )
            )
        return pd.concat(forecasts, axis=1, sort=True).median(axis=1)

    return universe.once(("median_class_carry", asset_class, span), compute)


@register("cross_sectional_carry", needs=("carry", "universe"))
def cross_sectional_carry(
    inputs: RuleInputs, span: int = 90, scalar: float | None = None
) -> pd.Series:
    """Carry forecast minus its asset class median, scaled (default 50).

    BUG-018 (open): the scalar multiplies the difference of two forecasts that are
    already x30 scaled and capped at +-20, as the original does (the candidate fix
    failed the scale test). Exact zeros become NaN. The forecast is not capped
    here: the original caps only the combined forecast.

    AFTS: ch20 · original: chapter20.relative_carry
    """
    if inputs.carry is None:
        raise ValueError("cross_sectional_carry rule needs carry data")
    if inputs.universe is None or inputs.code is None:
        raise ValueError("cross_sectional_carry rule needs the universe of instruments")
    member = inputs.universe.members.get(inputs.code)
    if member is not None and member.carry is inputs.carry and member.vol is inputs.vol:
        own = inputs.universe.once(
            ("carry_forecast", inputs.code, span),
            lambda: carry_forecast(member, span),
        )
    else:
        own = carry_forecast(inputs, span)
    median = median_class_carry(inputs.universe, inputs.code, span)
    relative = own - median.reindex(own.index).ffill()
    relative = relative.mask(relative == 0, np.nan)
    return relative * (RELATIVE_CARRY_SCALAR if scalar is None else scalar)
