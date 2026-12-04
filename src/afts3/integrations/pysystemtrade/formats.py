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


def daily_index[Frame: (pd.DataFrame, pd.Series)](data: Frame) -> Frame:
    """One row per calendar day: the last observation, stamped at midnight (ns).

    The index is sorted (stable), converted to ``datetime64[ns]`` and named ``date``.
    A tz-aware or non-datetime index, or a missing stamp, raises ``ValueError``.

    AFTS: new
    """
    index = data.index
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError(
            f"daily_index needs a DatetimeIndex, got {type(index).__name__}"
        )
    if index.tz is not None:
        raise ValueError(f"daily_index refuses a tz-aware index (tz={index.tz})")
    if index.isna().any():
        raise ValueError("daily_index: the index holds a missing time stamp")
    out = data.copy()
    out.index = index.astype("datetime64[ns]")
    out = out.sort_index(kind="stable")
    days = out.index.normalize()
    out = out.loc[~days.duplicated(keep="last")]
    out.index = pd.DatetimeIndex(days[~days.duplicated(keep="last")], name="date")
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
