"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Price transforms used by forecast rules: the synthetic spot price (chapter 14) and the
normalised, asset-class and relative prices (chapters 17 and 18; the relative price is
chapter 19's).
"""  # noqa: E501

from collections.abc import Mapping

import numpy as np
import pandas as pd

from afts3.forecasts.registry import RuleInputs, Universe, register
from afts3.forecasts.rules.carry import annualised_carry
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import EWMAC_SCALARS, cap
from afts3.risk.volatility import VolEstimate
from afts3.timeseries import align_to_index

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
def spot_trend(
    inputs: RuleInputs, fast_span: int = 64, scalar: float | None = None
) -> pd.Series:
    """EWMAC forecast of the synthetic spot, scaled by the instrument's own vol.

    ``scalar=None`` takes the book's scalar for ``fast_span``.

    AFTS: ch14 · original: chapter11.calculate_forecast_for_ewmac applied to
    chapter14.calculate_synthetic_spot
    """
    if inputs.carry is None:
        raise ValueError("spot_trend rule needs carry data")
    spot = synthetic_spot(inputs.adjusted_price, inputs.carry)
    return trend_forecast_of(spot, inputs, fast_span, scalar)


def normalised_price(adjusted_price: pd.Series, vol: VolEstimate) -> pd.Series:
    """Cumulated daily price changes in units of the instrument's daily price vol.

    ``100 * diff / daily price vol``, NaN set to 0, then cumulated.

    AFTS: ch17 · original: chapter17.calculate_normalised_price
    """
    returns = 100 * adjusted_price.diff() / vol.daily_price_terms()
    return returns.fillna(0.0).cumsum()


def asset_class_price(normalised_prices: Mapping[str, pd.Series]) -> pd.Series:
    """Cumulated average normalised return of an asset class's members.

    The members' normalised prices are concatenated on the union of their dates and
    forward-filled; the returns are the row-wise means (NaN skipped), cumulated.

    AFTS: ch18 · original: chapter18.get_normalised_price_for_asset_class
    """
    frame = pd.concat(list(normalised_prices.values()), axis=1, sort=True).ffill()
    return frame.diff().mean(axis=1).cumsum()


def relative_price(normalised: pd.Series, class_price: pd.Series) -> pd.Series:
    """Normalised price minus its asset class price; exact zeros become NaN.

    AFTS: ch19 · original: chapter19.relative_price_for_instrument
    """
    matched = align_to_index(class_price, normalised.index)
    relative = normalised - matched
    return relative.mask(relative == 0, np.nan)


def _universe_of(inputs: RuleInputs, rule: str) -> tuple[Universe, str]:
    """The run's universe and the instrument's code, or an error naming ``rule``."""
    if inputs.universe is None or inputs.code is None:
        raise ValueError(f"{rule} rule needs the universe of instruments")
    return inputs.universe, inputs.code


def _member_normalised(universe: Universe, code: str) -> pd.Series:
    """A member's normalised price, computed once per run (shared: do not change)."""
    member = universe.members[code]
    return universe.once(
        ("normalised_price", code),
        lambda: normalised_price(member.adjusted_price, member.vol),
    )


def _class_price(inputs: RuleInputs, rule: str) -> pd.Series:
    """Asset class price of the instrument's class, computed once per run.

    Every member of a class gets the same peers in the same order, so one value
    serves them all (shared: do not change).
    """
    universe, code = _universe_of(inputs, rule)
    peers = universe.peers(code)
    return universe.once(
        ("asset_class_price", universe.asset_classes[code]),
        lambda: asset_class_price({p: _member_normalised(universe, p) for p in peers}),
    )


def _own_normalised(inputs: RuleInputs, universe: Universe, code: str) -> pd.Series:
    """Own normalised price: the stored one if ``inputs`` are the member's data."""
    member = universe.members.get(code)
    if (
        member is not None
        and member.adjusted_price is inputs.adjusted_price
        and member.vol is inputs.vol
    ):
        return _member_normalised(universe, code)
    return normalised_price(inputs.adjusted_price, inputs.vol)


def universe_relative_price(inputs: RuleInputs, rule: str) -> pd.Series:
    """The instrument's normalised price minus its asset class price.

    ``rule`` names the calling rule, for the error when there is no universe.

    The class price is built from the members' own normalised prices (each with its
    own vol) and includes the instrument itself; exact zeros become NaN, so a
    one-member class has an all-NaN relative price. Normalised and class prices are
    computed once per run.

    AFTS: ch19 · original: chapter19.relative_price_for_instrument
    """
    universe, code = _universe_of(inputs, rule)
    class_price = _class_price(inputs, rule)
    return relative_price(_own_normalised(inputs, universe, code), class_price)


def trend_forecast_of(
    price: pd.Series,
    inputs: RuleInputs,
    fast_span: int,
    scalar: float | None = None,
) -> pd.Series:
    """EWMAC of a price over the instrument's own daily price vol, scaled and capped.

    This is the risk-adjusted EWMAC of the original's
    ``calculate_forecast_for_ewmac``, applied to a transformed price.
    ``scalar=None`` takes the book's scalar for ``fast_span``.

    AFTS: new

    BUG-021 (open), for the transformed prices of chapters 17-19: ``price`` is in
    units of 100 x daily vol, yet the divisor is the instrument's price-point vol,
    so the forecast size depends on the price level.
    """
    raw = ewmac(price, fast_span, 4 * fast_span)
    risk_adjusted = raw / inputs.vol.daily_price_terms()
    return cap(risk_adjusted * (EWMAC_SCALARS[fast_span] if scalar is None else scalar))


@register("normalised_trend", choices={"fast_span": EWMAC_SCALARS.keys()})
def normalised_trend(
    inputs: RuleInputs, fast_span: int = 64, scalar: float | None = None
) -> pd.Series:
    """EWMAC forecast of the instrument's normalised price (BUG-021 open).

    AFTS: ch17 · original: chapter11.calculate_forecast_for_ewmac applied to
    chapter17.calculate_normalised_price
    """
    price = normalised_price(inputs.adjusted_price, inputs.vol)
    return trend_forecast_of(price, inputs, fast_span, scalar)


@register(
    "asset_class_trend",
    needs=("universe",),
    choices={"fast_span": EWMAC_SCALARS.keys()},
)
def asset_class_trend(
    inputs: RuleInputs, fast_span: int = 64, scalar: float | None = None
) -> pd.Series:
    """EWMAC forecast of the instrument's asset class price (BUG-021 open).

    The class includes the instrument itself.

    AFTS: ch18 · original: chapter11.calculate_forecast_for_ewmac applied to
    chapter18.get_normalised_price_for_asset_class
    """
    price = _class_price(inputs, "asset_class_trend")
    return trend_forecast_of(price, inputs, fast_span, scalar)
