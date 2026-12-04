"""Names and conversions of pysystemtrade's Parquet store (``PST-001``).

A pysystemtrade store is ``<store>/<collection>/<identifier>.parquet``. Its time index
is named ``index``, is stored in microseconds (``datetime64[us]`` when read under
pandas 3), may carry intraday stamps (an IB close at 23:00, or several stamps in one
day), and writes a missing contract id as ``""``. AFTS3's tables want one row per
calendar day at midnight in nanoseconds and ``Int64`` contract ids; the helpers here
convert, or raise, and never turn a bad value into NaN silently.
"""

from __future__ import annotations

import math
import re

import pandas as pd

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

_CONTRACT = re.compile(r"^\d{8}$")
_MISSING_TEXT = {"", "nan"}


def _day_stamps(data: pd.DataFrame | pd.Series) -> pd.DatetimeIndex:
    """Validate the index and return it as ``datetime64[ns]`` (not yet sorted)."""
    index = data.index
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError(
            f"daily_index needs a DatetimeIndex, got {type(index).__name__}"
        )
    if index.tz is not None:
        raise ValueError(f"daily_index refuses a tz-aware index (tz={index.tz})")
    if index.isna().any():
        raise ValueError("daily_index: the index holds a missing time stamp")
    return index.astype("datetime64[ns]")


def daily_index[Frame: (pd.DataFrame, pd.Series)](data: Frame) -> Frame:
    """One row per calendar day: each column's last valid value of the day.

    The index is sorted (stable, so the later of two equal stamps wins), converted to
    ``datetime64[ns]``, stamped at midnight and named ``date``. A column is NaN on a
    day only when it has no valid value that day, so a NaN at a day's last stamp does
    not hide an earlier price. A day with one stamp comes back unchanged. A tz-aware
    or non-datetime index, or a missing stamp, raises ``ValueError``.

    AFTS: new
    """
    out = data.copy()
    out.index = _day_stamps(data)
    out = out.sort_index(kind="stable")
    daily = out.groupby(out.index.normalize()).last()
    daily.index = pd.DatetimeIndex(daily.index, name="date")
    return daily


_PRICE_OF_CONTRACT = {
    "PRICE_CONTRACT": "PRICE",
    "CARRY_CONTRACT": "CARRY",
    "FORWARD_CONTRACT": "FORWARD",
}


def daily_multiple_prices(frame: pd.DataFrame) -> pd.DataFrame:
    """``daily_index`` for multiple prices, keeping each contract with its price.

    Each contract column takes its value from the stamp of its price's last valid
    value of the day (``PRICE_CONTRACT`` with ``PRICE``, ``CARRY_CONTRACT`` with
    ``CARRY``, ``FORWARD_CONTRACT`` with ``FORWARD``), or from the day's last stamp
    when that price has no valid value that day. A day with one stamp comes back
    unchanged.

    AFTS: new
    """
    work = frame.copy()
    work.index = _day_stamps(frame)
    work = work.sort_index(kind="stable")
    days = work.index.normalize()
    out = daily_index(frame)
    last_stamp = work.groupby(days).tail(1)
    last_stamp.index = out.index
    for contract, price in _PRICE_OF_CONTRACT.items():
        if contract not in work or price not in work:
            continue
        valid = work[price].notna()
        paired = work[contract].where(valid).groupby(days).last()
        paired.index = out.index
        has_valid = valid.groupby(days).any()
        has_valid.index = out.index
        out[contract] = paired.where(has_valid, last_stamp[contract])
    return out


def contracts_to_int64(values: pd.Series) -> pd.Series:
    """Contract ids as ``Int64``: ``""``, ``"nan"``, ``None`` and NaN become ``<NA>``.

    Any other value must be exactly eight digits (``YYYYMM00``), else ``ValueError``
    naming it.

    AFTS: new
    """
    out: list[int | None] = []
    for value in values:
        out.append(_one_contract(value))
    return pd.Series(pd.array(out, dtype="Int64"), index=values.index, name=values.name)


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
