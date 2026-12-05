"""``MarketDataRepository`` over a pysystemtrade Parquet store."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from afts3.data.parquet import ParquetRepository
from afts3.data.repository import Kind, MarketDataRepository
from afts3.data.schemas import CARRY, DAILY_PRICES, FX, TableSchema, validate
from afts3.instruments import InstrumentCatalogue
from afts3.integrations.pysystemtrade.formats import (
    ADJUSTED_PRICES,
    CARRY_COLUMNS,
    MULTIPLE_PRICES,
    SPOT_FX,
    calendar_daily_index,
    contracts_to_int64,
    daily_carry,
    daily_index,
    daily_multiple_prices,
    fx_identifier,
)

_REQUIRED_CARRY = ("PRICE", "CARRY", "PRICE_CONTRACT", "CARRY_CONTRACT")
_OPTIONAL_CARRY = ("FORWARD", "FORWARD_CONTRACT")


def _checked(frame: pd.DataFrame, schema: TableSchema) -> pd.DataFrame:
    """Validate a frame indexed by ``date`` the way ``read_table`` does."""
    frame = frame.reset_index()
    validate(frame, schema)
    return frame.set_index("date")


class PstParquetRepository:
    """Read a pysystemtrade Parquet store (``PST-001``, ``PST-002``, ``PST-003``).

    Prices and multiple prices have one row per business day (pysystemtrade's rule,
    ``daily_index``, ``daily_multiple_prices``); spot FX one per calendar day with a
    stamp (``calendar_daily_index``). Each column's last valid value, at midnight,
    except the carry table's ``carry``: on a business day with several stamps it gives
    pysystemtrade's mean of the annualised roll over the day (``daily_carry``,
    PST-017). ``current`` is the multiple prices' ``PRICE`` on the adjusted prices'
    dates.
    Hourly prices are not offered; ``catalogue`` and ``example_returns`` come from
    ``local`` (AFTS3's own data, built on first use).

    AFTS: new
    PST: sysdata.parquet.parquet_access.ParquetAccess
    """

    def __init__(self, store: Path | str, local: MarketDataRepository | None = None):
        self.store = Path(store)
        if not self.store.is_dir():
            raise FileNotFoundError(
                f"pysystemtrade store {self.store} is not a directory"
            )
        self._local = local

    @property
    def local(self) -> MarketDataRepository:
        if self._local is None:
            self._local = ParquetRepository()
        return self._local

    def _identifiers(self, collection: str) -> list[str]:
        folder = self.store / collection
        if not folder.is_dir():
            return []
        return sorted(p.stem for p in folder.glob("*.parquet"))

    def _read(self, collection: str, identifier: str) -> pd.DataFrame:
        path = self.store / collection / f"{identifier}.parquet"
        if not path.is_file():
            raise KeyError(
                f"{collection}: no {identifier!r} in {self.store}; "
                f"available: {self._identifiers(collection)}"
            )
        frame = pd.read_parquet(path)
        if len(frame) == 0:
            raise ValueError(f"{collection}/{identifier}: the file has no rows")
        return frame

    @staticmethod
    def _column(frame: pd.DataFrame, names: tuple[str, ...], where: str) -> None:
        absent = [n for n in names if n not in frame.columns]
        if absent:
            raise ValueError(
                f"{where}: missing columns {absent}; has {list(frame.columns)}"
            )

    def daily_prices(self, code: str) -> pd.DataFrame:
        adjusted = self._read(ADJUSTED_PRICES, code)
        self._column(adjusted, ("price",), f"{ADJUSTED_PRICES}/{code}")
        multiple = self._read(MULTIPLE_PRICES, code)
        self._column(multiple, ("PRICE",), f"{MULTIPLE_PRICES}/{code}")
        rows = daily_index(adjusted[["price"]])["price"].astype("float64")
        current = daily_multiple_prices(multiple[["PRICE"]])["PRICE"].astype("float64")
        frame = pd.DataFrame(
            {"adjusted": rows, "current": current.reindex(rows.index)},
            index=rows.index,
        )
        return _checked(frame, DAILY_PRICES)

    def carry(self, code: str) -> pd.DataFrame:
        multiple = self._read(MULTIPLE_PRICES, code)
        self._column(multiple, _REQUIRED_CARRY, f"{MULTIPLE_PRICES}/{code}")
        present = _REQUIRED_CARRY + tuple(c for c in _OPTIONAL_CARRY if c in multiple)
        table = daily_carry(multiple[list(present)]).rename(columns=CARRY_COLUMNS)
        for name in ("price", "carry", "forward"):
            if name in table:
                table[name] = table[name].astype("float64")
        for name in ("price_contract", "carry_contract", "forward_contract"):
            if name in table:
                table[name] = contracts_to_int64(table[name])
        if "forward" in table and "forward_contract" in table:
            if table["forward"].isna().all() and table["forward_contract"].isna().all():
                table = table.drop(columns=["forward", "forward_contract"])
        return _checked(table, CARRY)

    def fx_rate(self, currency: str) -> pd.Series:
        if currency.upper() == "USD":
            return pd.Series(
                [1.0], index=pd.DatetimeIndex(["1900-01-01"], name="date"), name="rate"
            )
        name = fx_identifier(currency)
        raw = self._read(SPOT_FX, name)
        self._column(raw, ("price",), f"{SPOT_FX}/{name}")
        rate = calendar_daily_index(raw[["price"]]).rename(columns={"price": "rate"})
        rate["rate"] = rate["rate"].astype("float64")
        return _checked(rate, FX)["rate"]

    def hourly_prices(self, code: str) -> pd.Series:
        raise KeyError("PstParquetRepository offers no hourly prices")

    def available(self, kind: Kind) -> list[str]:
        if kind in ("daily", "carry"):
            both = set(self._identifiers(ADJUSTED_PRICES)) & set(
                self._identifiers(MULTIPLE_PRICES)
            )
            return sorted(both)
        if kind == "fx":
            stems = self._identifiers(SPOT_FX)
            return sorted(s[:3] for s in stems if len(s) == 6 and s.endswith("USD"))
        return []

    def catalogue(self) -> InstrumentCatalogue:
        return self.local.catalogue()

    def example_returns(self) -> pd.DataFrame:
        return self.local.example_returns()
