"""Names and conversions of pysystemtrade's Parquet store (``PST-001``).

A pysystemtrade store is ``<store>/<collection>/<identifier>.parquet``. Its time index
is named ``index``, is stored in microseconds (``datetime64[us]`` when read under
pandas 3), may carry intraday stamps (an IB close at 23:00, or several stamps in one
day), and writes a missing contract id as ``""``. AFTS3's tables want one row per
day (a business day for prices, PST-004) at midnight in nanoseconds and ``Int64``
contract ids; the helpers here convert, or raise, and never turn a bad value into
NaN silently. A day's carry is pysystemtrade's mean of the annualised roll over the
day's stamps (``daily_carry``, PST-017).
"""

from __future__ import annotations

import math
import re
from typing import cast

import numpy as np
import pandas as pd

from afts3.forecasts.rules.carry import contract_year_fraction

ADJUSTED_PRICES = "futures_adjusted_prices"
MULTIPLE_PRICES = "futures_multiple_prices"
SPOT_FX = "spotfx_prices"
STRATEGY_POSITIONS = "strategy_positions"
STORE_INDEX_NAME = "index"

# S§4.1's CSV order; readers select columns by name, never by position.
MULTIPLE_COLUMNS = (
    "CARRY",
    "CARRY_CONTRACT",
    "PRICE",
    "PRICE_CONTRACT",
    "FORWARD",
    "FORWARD_CONTRACT",
)
CARRY_COLUMNS: dict[str, str] = {
    "PRICE": "price",
    "CARRY": "carry",
    "PRICE_CONTRACT": "price_contract",
    "CARRY_CONTRACT": "carry_contract",
    "FORWARD": "forward",
    "FORWARD_CONTRACT": "forward_contract",
}


class MissingDataError(KeyError):
    """A pysystemtrade store lacks a collection or file; the message names it.

    A ``KeyError``, as any failed look-up, but told apart from one that a bug raises.
    """


_CONTRACT = re.compile(r"^\d{8}$")
_MISSING_TEXT = {"", "nan"}


def _day_stamps(data: pd.DataFrame | pd.Series) -> pd.DatetimeIndex:
    """Validate the index and return it as ``datetime64[ns]`` (not yet sorted)."""
    index = data.index
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError(
            f"a daily index needs a DatetimeIndex, got {type(index).__name__}"
        )
    if index.tz is not None:
        raise ValueError(f"a daily index refuses a tz-aware index (tz={index.tz})")
    if index.isna().any():
        raise ValueError("a daily index refuses a missing time stamp in the index")
    return cast(pd.DatetimeIndex, index.astype("datetime64[ns]"))


def _sorted_stamps[Frame: (pd.DataFrame, pd.Series)](data: Frame) -> Frame:
    """A copy of ``data`` on ``datetime64[ns]`` stamps, sorted (stable)."""
    out = data.copy()
    out.index = _day_stamps(data)
    return out.sort_index(kind="stable")


def _stamps(data: pd.DataFrame | pd.Series) -> pd.DatetimeIndex:
    """The index of what ``_sorted_stamps`` returned, known to hold time stamps."""
    return cast(pd.DatetimeIndex, data.index)


def _business_day_bins(stamps: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The business day of each stamp: its date, a Saturday or Sunday moved back
    to the preceding Friday (the bins of ``resample("1B")``)."""
    days = stamps.normalize()
    weekend_days = np.select([days.day_of_week == 5, days.day_of_week == 6], [1, 2], 0)
    return days - pd.to_timedelta(weekend_days, unit="D")


def _last_per_bin[Frame: (pd.DataFrame, pd.Series)](
    data: Frame, bins: pd.DatetimeIndex
) -> Frame:
    """Each column's last valid value per bin, indexed by bin and named ``date``."""
    daily = data.groupby(bins).last()
    daily.index = pd.DatetimeIndex(daily.index, name="date")
    return daily


def daily_index[Frame: (pd.DataFrame, pd.Series)](data: Frame) -> Frame:
    """One row per business day: each column's last valid value in the bin.

    pysystemtrade's rule (``resample("1B").last()``): the bin of a stamp is its date,
    except that a Saturday or Sunday stamp belongs to the preceding Friday. The index
    is sorted (stable, so the later of two equal stamps wins), converted to
    ``datetime64[ns]``, stamped at midnight and named ``date``. A column is NaN in a
    bin only when it has no valid value there, so a NaN at the last stamp does not
    hide an earlier price. A bin with a stamp gives a row (all NaN if every value is
    NaN); a business day with no stamp gives no row, where pysystemtrade makes a NaN
    row (PST-004). Weekday data with one stamp per day come back unchanged. A tz-aware
    or non-datetime index, or a missing stamp, raises ``ValueError``.

    AFTS: new
    PST: syscore.pandas.frequency.resample_prices_to_business_day_index
    """
    out = _sorted_stamps(data)
    return _last_per_bin(out, _business_day_bins(_stamps(out)))


def calendar_daily_index[Frame: (pd.DataFrame, pd.Series)](data: Frame) -> Frame:
    """One row per calendar day with a stamp: each column's last valid value.

    The rule for spot FX, which pysystemtrade does not fold into business days
    (PST-004): a Sunday stamp stays its own row. Otherwise as ``daily_index``.

    AFTS: new
    """
    out = _sorted_stamps(data)
    return _last_per_bin(out, _stamps(out).normalize())


_PRICE_OF_CONTRACT = {
    "PRICE_CONTRACT": "PRICE",
    "CARRY_CONTRACT": "CARRY",
    "FORWARD_CONTRACT": "FORWARD",
}


def daily_multiple_prices(frame: pd.DataFrame) -> pd.DataFrame:
    """``daily_index`` for multiple prices, keeping each contract with its price.

    Each contract column takes its value from the stamp of its price's last valid
    value in the business-day bin (``PRICE_CONTRACT`` with ``PRICE``,
    ``CARRY_CONTRACT`` with ``CARRY``, ``FORWARD_CONTRACT`` with ``FORWARD``), or from
    the bin's last stamp when that price has no valid value there. Weekday data with
    one stamp per day come back unchanged.

    AFTS: new
    PST: syscore.pandas.frequency.resample_prices_to_business_day_index
    """
    work = _sorted_stamps(frame)
    bins = _business_day_bins(_stamps(work))
    out = _last_per_bin(work, bins)
    last_stamp = work.groupby(bins).tail(1)
    last_stamp.index = out.index
    for contract, price in _PRICE_OF_CONTRACT.items():
        if contract not in work or price not in work:
            continue
        valid = work[price].notna()
        paired = work[contract].where(valid).groupby(bins).last()
        paired.index = out.index
        has_valid = valid.groupby(bins).any()
        has_valid.index = out.index
        out[contract] = paired.where(has_valid, last_stamp[contract])
    return out


_CARRY_INPUTS = ("PRICE", "CARRY", "PRICE_CONTRACT", "CARRY_CONTRACT")
_MIN_ROLL_DISTANCE = 1 / 365.25  # one day in years (CALENDAR_DAYS_IN_YEAR)


def _year_fractions(contracts: pd.Series) -> pd.Series:
    """Contract ids in fractional years; a missing id is NaN, a malformed one raises."""
    return contract_year_fraction(contracts_to_int64(contracts).astype("float64"))


def _annualised_roll(stamps: pd.DataFrame) -> pd.Series:
    """pysystemtrade's annualised roll on each distinct stamp of sorted stamps."""
    roll = stamps["PRICE"].astype("float64") - stamps["CARRY"].astype("float64")
    roll = roll.mask(roll == 0)  # a zero roll is NaN
    distance = _year_fractions(stamps["CARRY_CONTRACT"]) - _year_fractions(
        stamps["PRICE_CONTRACT"]
    )
    # at least one day either way; a zero distance stays zero
    distance = distance.mask(
        (distance > 0) & (distance < _MIN_ROLL_DISTANCE), _MIN_ROLL_DISTANCE
    ).mask((distance < 0) & (distance > -_MIN_ROLL_DISTANCE), -_MIN_ROLL_DISTANCE)
    # of equal stamps, roll and distance each keep their last valid value
    roll = roll.groupby(level=0).last()
    distance = distance.groupby(level=0).last()
    return roll / distance


def daily_carry(frame: pd.DataFrame) -> pd.DataFrame:
    """``daily_multiple_prices`` with pysystemtrade's daily carry (PST-017).

    pysystemtrade computes the annualised roll on every stamp and averages it per
    business day (``annroll.resample("1B").mean()``): the roll ``PRICE - CARRY`` is
    NaN where it is zero; the distance ``CARRY_CONTRACT - PRICE_CONTRACT`` in years
    (``contract_year_fraction``) is raised to one day (1 / 365.25 of a year), sign
    kept, where it is shorter but not zero (a zero distance stays zero); of two equal
    stamps, roll and distance each take their last valid value; the mean skips NaN.

    In a business-day bin with two or more stamps (equal stamps counted separately),
    ``CARRY`` becomes ``PRICE - mean * d``: the row's ``PRICE``, and ``d`` the
    distance of the row's own contracts (not raised), so that ``annualised_carry`` of
    the row returns the mean up to rounding. ``CARRY`` is NaN there where the mean is
    not finite (NaN, or pysystemtrade's infinite roll on a stamp with equal contracts
    and a non-zero roll), where ``d`` is zero or missing (for example after a roll
    inside the day whose new carry contract has no price at the last stamp, the row
    pairs the new price contract with the old carry contract; PST-017) or where
    ``PRICE`` is NaN. A bin with one stamp keeps its ``CARRY``, so one-stamp-per-day
    data round-trip exactly and keep AFTS3's own formula: a zero roll stays 0
    (PST-013) and a distance under one day is not raised (PST-017).
    Every other column is ``daily_multiple_prices``'s. A stamp without a contract id
    has no annualised roll; a malformed id at any stamp, or a missing ``PRICE``,
    ``CARRY`` or contract column, raises ``ValueError`` naming it.

    AFTS: new
    PST: systems.rawdata.RawData.daily_annualised_roll
    """
    absent = [name for name in _CARRY_INPUTS if name not in frame.columns]
    if absent:
        raise ValueError(
            f"daily_carry: missing columns {absent}; has {list(frame.columns)}"
        )
    out = daily_multiple_prices(frame)
    work = _sorted_stamps(frame[list(_CARRY_INPUTS)])
    roll = _annualised_roll(work)
    mean = roll.groupby(_business_day_bins(_stamps(roll))).mean()
    stamps = work.groupby(_business_day_bins(_stamps(work))).size()
    mean.index = pd.DatetimeIndex(mean.index, name="date")
    stamps.index = pd.DatetimeIndex(stamps.index, name="date")
    several = stamps.reindex(out.index) > 1
    if not several.any():
        return out
    mean = mean.reindex(out.index)
    price = out["PRICE"].astype("float64")
    d = _year_fractions(out["CARRY_CONTRACT"]) - _year_fractions(out["PRICE_CONTRACT"])
    usable = np.isfinite(mean) & d.notna() & (d != 0) & price.notna()
    averaged = (price - mean * d).where(usable)
    out["CARRY"] = out["CARRY"].astype("float64").where(~several, averaged)
    return out


def contracts_to_int64(values: pd.Series) -> pd.Series:
    """Contract ids as ``Int64``: ``""``, ``"nan"``, ``None``, ``pd.NA`` and NaN
    become ``<NA>``.

    Lenient in three ways: surrounding whitespace is stripped from a string, ``"nan"``
    is matched without regard to case (``"NaN"``, ``" NAN "``), and an integral float
    (``20221200.0``) or an int is accepted as its digits. Any other value must be
    exactly eight digits (``YYYYMM00``), else ``ValueError`` naming it (a non-integral
    float, a bool or any other type included). Each distinct value is converted once:
    a store holds a few hundred ids in many thousand rows.

    AFTS: new
    """
    positions, distinct = pd.factorize(values, use_na_sentinel=False)
    ids = pd.array([_one_contract(value) for value in distinct], dtype="Int64")
    return pd.Series(ids.take(positions), index=values.index, name=values.name)


def _one_contract(value: object) -> int | None:
    if value is None or value is pd.NA:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.lower() in _MISSING_TEXT:
            return None
    elif isinstance(value, int | float) and not isinstance(value, bool):
        if isinstance(value, float) and not value.is_integer():
            raise ValueError(f"bad contract id {value!r}: expected 8 digits")
        text = str(int(value))
    else:
        raise ValueError(f"bad contract id {value!r}: expected 8 digits")
    if not _CONTRACT.match(text):
        raise ValueError(f"bad contract id {value!r}: expected 8 digits")
    return int(text)


def int64_to_contracts(values: pd.Series) -> pd.Series:
    """Contract ids as strings: ``<NA>`` becomes ``""``, else eight digits.

    AFTS: new
    PST: syscore.genutils.str_of_int
    """
    text = ["" if pd.isna(v) else f"{int(v):08d}" for v in values]
    return pd.Series(text, index=values.index, name=values.name, dtype="str")


def fx_identifier(currency: str) -> str:
    """The spot FX file identifier of a currency: ``"EUR"`` gives ``"EURUSD"``.

    AFTS: new
    PST: sysdata.parquet.parquet_spotfx_prices.parquetFxPricesData
    """
    return f"{currency.upper()}USD"
