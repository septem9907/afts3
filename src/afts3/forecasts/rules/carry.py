"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Carry rule (chapter 10) and seasonally adjusted carry (chapter 15).
"""  # noqa: E501

import numpy as np
import pandas as pd

from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.scaling import CARRY_SCALAR, cap
from afts3.risk.volatility import VolEstimate


def contract_year_fraction(contracts: pd.Series) -> pd.Series:
    """Convert YYYYMM00 contract ids to a fractional year.

    AFTS: ch10 · original: chapter10._total_year_frac_from_contract_series
    """
    x = contracts.astype("float64")
    return x // 10000 + (x % 10000 / 100) / 12


def annualised_carry(df_carry: pd.DataFrame) -> pd.Series:
    """Annualised carry (reversed if the price contract is later).

    AFTS: ch10 · original: chapter10.calculate_annualised_carry
    """
    raw = df_carry["price"] - df_carry["carry"]
    diff = contract_year_fraction(df_carry["carry_contract"]) - contract_year_fraction(
        df_carry["price_contract"]
    )
    return raw / diff


def vol_adjusted_carry(df_carry: pd.DataFrame, vol: VolEstimate) -> pd.Series:
    """Annualised carry over annualised price-terms vol, on the carry/price union.

    AFTS: ch10 · original: chapter10.calculate_vol_adjusted_carry
    """
    return annualised_carry(df_carry).ffill() / vol.annual_price_terms().ffill()


def smoothed_carry(df_carry: pd.DataFrame, vol: VolEstimate, span: int) -> pd.Series:
    """EWMA-smoothed vol-adjusted carry (BUG-004 fixed: span= not com).

    AFTS: ch10 · original: chapter10.calculate_smoothed_carry
    """
    return vol_adjusted_carry(df_carry, vol).ewm(span=span).mean()


@register("carry", needs=("carry",))
def carry_forecast(inputs: RuleInputs, span: int) -> pd.Series:
    """Scaled and capped carry forecast.

    AFTS: ch10 · original: chapter10.calculate_forecast_for_carry
    """
    if inputs.carry is None:
        raise ValueError("carry rule needs carry data")
    return cap(smoothed_carry(inputs.carry, inputs.vol, span) * CARRY_SCALAR)


# --------------------------------------------------------- seasonal adjustment (ch15)

NOTIONAL_YEAR = 2001  # any non-leap year: every seasonal series lives in it
_CALENDAR_DAYS_IN_YEAR = 365.25
_DAYS_IN_NOTIONAL_YEAR = 365


def _notional_dates(index: pd.DatetimeIndex, year: int) -> pd.DatetimeIndex:
    """The month and day of each timestamp, placed in ``year``."""
    return pd.DatetimeIndex(
        pd.to_datetime({"year": year, "month": index.month, "day": index.day})
    )


def _seasonal_matrix(x: pd.Series) -> pd.DataFrame:
    """One column per calendar year, rows the days of the notional year.

    29 February is dropped (the notional year is not a leap year).
    """
    keep = ~((x.index.month == 2) & (x.index.day == 29))
    x = x[keep]
    frame = pd.DataFrame(
        {
            "year": x.index.year,
            "day": _notional_dates(x.index, NOTIONAL_YEAR),
            "value": x.to_numpy(),
        }
    )
    # unique (day, year) pairs: nothing to aggregate, so not pivot_table
    return frame.pivot(index="day", columns="year", values="value")  # noqa: PD010


def average_seasonal(vol_adjusted_carry: pd.Series) -> pd.Series:
    """Average seasonal component of carry, indexed by the days of 2001.

    Carry is resampled to calendar days (forward-filled), detrended by its
    365-day rolling mean, laid out with one column per year, and averaged
    across years with an exponentially weighted mean taken at the last year.
    BUG-006 (open): the original's ``ewm(5)`` is a centre of mass, kept as
    ``ewm(com=5)``. BUG-007: the result uses the whole sample, so applying it
    to the same history looks ahead.

    AFTS: ch15 · original: chapter15.calculate_average_seasonal
    """
    calendar = vol_adjusted_carry.resample("1D").mean().ffill()
    seasonal_component = calendar - calendar.rolling(365).mean()
    matrix = _seasonal_matrix(seasonal_component)
    return matrix.transpose().ewm(com=5).mean().iloc[-1]


def shifted_average_seasonal(seasonal: pd.Series, rolls_per_year: float) -> pd.Series:
    """Seasonal shifted forward by ``int(365.25 / rolls_per_year)`` days, wrapping.

    Holding a contract that rolls quarterly, the carry measured today is the
    carry of the next quarter's seasonal position, so the seasonal is moved
    forward; the first days of the year take the end of the previous year.

    AFTS: ch15 · original: chapter15.calculate_shifted_avg_seasonal (with
    shift_seasonal_series)
    """
    shift_days = int(_CALENDAR_DAYS_IN_YEAR / rolls_per_year)
    n = len(seasonal)
    two_years = pd.Series(np.tile(seasonal.to_numpy(), 2))
    shifted = two_years.shift(shift_days)
    # the second year's values; its first days hold the first year's end (wrap)
    second = pd.Series(shifted.iloc[n:].to_numpy(), seasonal.index)
    first = pd.Series(shifted.iloc[:n].to_numpy(), seasonal.index)
    return second.fillna(first)


def seasonal_component_on_index(
    seasonal: pd.Series, index: pd.DatetimeIndex
) -> pd.Series:
    """Repeat a notional-year seasonal over every year of ``index``.

    Each date takes the value of the same month and day (29 February takes the
    previous day's, by forward-fill).

    AFTS: ch15 · original: chapter15.reindex_seasonal_component_to_index
    """
    years = sorted(set(index.year))
    sequenced = pd.concat(
        [seasonal.set_axis(_notional_dates(seasonal.index, year)) for year in years]
    )
    return sequenced.reindex(index, method="ffill")


def seasonally_adjusted_carry(
    vol_adjusted_carry: pd.Series, rolls_per_year: float, lookahead: bool = True
) -> pd.Series:
    """Carry minus its seasonal, plus the seasonal shifted to the next roll.

    ``lookahead=True`` reproduces the original: one seasonal estimated on the
    whole sample is applied to the whole history (BUG-007, kept as a teaching
    example). ``lookahead=False`` is causal: the seasonal used in calendar year
    Y is estimated only from data before 1 January of Y, calendar year by
    calendar year (one estimate per year; the index is sorted first). It is
    NaN until that history holds a complete notional year of detrended
    observations (all 365 days), which
    needs a little over two years of data. With ``lookahead=True`` there is no
    such mask (as in the original): the result is NaN only where the seasonal is.
    An empty series raises ``ValueError``.

    AFTS: ch15 · original: chapter15.calculate_seasonally_adjusted_carry
    (causal variant new)
    """
    if vol_adjusted_carry.empty:
        raise ValueError("seasonally_adjusted_carry needs a non-empty series")
    if lookahead:
        # the original formula, no completeness mask: NaN only where the
        # seasonal itself is NaN
        seasonal = average_seasonal(vol_adjusted_carry)
        shifted = shifted_average_seasonal(seasonal, rolls_per_year)
        index = vol_adjusted_carry.index
        return (
            vol_adjusted_carry
            - seasonal_component_on_index(seasonal, index)
            + seasonal_component_on_index(shifted, index)
        )
    carry = vol_adjusted_carry.sort_index()  # history is "before 1 January of Y"
    pieces = []
    for year, in_year in carry.groupby(carry.index.year):
        pieces.append(
            _causal_adjust(
                in_year, carry[carry.index < pd.Timestamp(year, 1, 1)], rolls_per_year
            )
        )
    return pd.concat(pieces)


def _causal_adjust(
    target: pd.Series, history: pd.Series, rolls_per_year: float
) -> pd.Series:
    """Adjust ``target`` with the seasonal of ``history``; NaN unless it is complete."""
    nothing = pd.Series(np.nan, index=target.index)
    if history.empty:
        return nothing
    seasonal = average_seasonal(history)
    if len(seasonal) < _DAYS_IN_NOTIONAL_YEAR or seasonal.isna().any():
        return nothing
    shifted = shifted_average_seasonal(seasonal, rolls_per_year)
    return (
        target
        - seasonal_component_on_index(seasonal, target.index)
        + seasonal_component_on_index(shifted, target.index)
    )


@register("seasonal_carry", needs=("carry",))
def seasonal_carry(
    inputs: RuleInputs,
    span: int = 20,
    rolls_per_year: float | None = None,
    lookahead: bool = True,
    scalar: float | None = None,
) -> pd.Series:
    """Seasonally adjusted carry, smoothed, scaled (default 30) and capped.

    ``rolls_per_year`` defaults to the instrument's catalogue value and must be
    given when that is missing. Smoothing uses ``span=`` (BUG-004 fixed);
    ``lookahead`` is passed to :func:`seasonally_adjusted_carry`.

    AFTS: ch15 · original: chapter15 (``__main__`` smoothing and scaling)
    """
    if inputs.carry is None:
        raise ValueError("seasonal_carry rule needs carry data")
    if rolls_per_year is None and inputs.instrument is not None:
        rolls_per_year = inputs.instrument.rolls_per_year
    if rolls_per_year is None or not rolls_per_year > 0:
        raise ValueError(
            "seasonal_carry rule needs the parameter rolls_per_year (> 0): the "
            "catalogue has no value for this instrument, so set it explicitly"
        )
    adjusted = seasonally_adjusted_carry(
        vol_adjusted_carry(inputs.carry, inputs.vol), rolls_per_year, lookahead
    )
    return cap(
        adjusted.ewm(span=span).mean() * (CARRY_SCALAR if scalar is None else scalar)
    )
