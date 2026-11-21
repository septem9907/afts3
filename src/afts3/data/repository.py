"""Market data repository: protocol and Parquet-backed implementation."""

import os
import re
from pathlib import Path
from typing import Literal, Protocol

import pandas as pd

from afts3.data.parquet import read_table
from afts3.data.schemas import (
    CARRY,
    CATALOGUE,
    DAILY_PRICES,
    EXAMPLE_RETURNS,
    FX,
    HOURLY_PRICES,
    validate,
)
from afts3.instruments import InstrumentCatalogue

Kind = Literal["daily", "hourly", "carry", "fx"]


class MarketDataRepository(Protocol):
    def daily_prices(self, code: str) -> pd.DataFrame: ...
    def hourly_prices(self, code: str) -> pd.Series: ...
    def carry(self, code: str) -> pd.DataFrame: ...
    def fx_rate(self, currency: str) -> pd.Series: ...
    def catalogue(self) -> InstrumentCatalogue: ...
    def example_returns(self) -> pd.DataFrame: ...
    def available(self, kind: Kind) -> list[str]: ...


_KIND_DIRS = {
    "daily": Path("prices") / "daily",
    "hourly": Path("prices") / "hourly",
    "carry": Path("carry"),
    "fx": Path("fx"),
}
_SERIES_STEM = re.compile(r"^(.+)_(c\d+)$")


def _canonical(stem: str, catalogue_codes: dict[str, str]) -> str:
    """Map a file stem back to its canonical code (``vix_c1`` -> ``VIX_C1``)."""
    if stem in catalogue_codes:
        return catalogue_codes[stem]
    m = _SERIES_STEM.match(stem)
    if m:
        return f"{m.group(1)}_{m.group(2)}".upper()
    return stem


class ParquetRepository:
    def __init__(self, root: Path | None = None):
        if root is not None:
            self.root = Path(root)
        elif os.environ.get("AFTS3_DATA"):
            self.root = Path(os.environ["AFTS3_DATA"])
        else:
            self.root = Path(__file__).resolve().parents[3] / "data"

    def _dir(self, kind: Kind) -> Path:
        return self.root / _KIND_DIRS[kind]

    def available(self, kind: Kind) -> list[str]:
        d = self._dir(kind)
        if not d.is_dir():
            return []
        return sorted(p.stem for p in d.glob("*.parquet"))

    def _path(self, kind: Kind, code: str) -> Path:
        path = self._dir(kind) / f"{code.lower()}.parquet"
        if not path.is_file():
            codes = self._catalogue_stems()
            shown = [_canonical(s, codes) for s in self.available(kind)]
            raise KeyError(
                f"Unknown {kind} series {code!r}; available: {shown}"
            )
        return path

    def _catalogue_stems(self) -> dict[str, str]:
        path = self.root / "instruments" / "catalogue.parquet"
        if not path.is_file():
            return {}
        codes = pd.read_parquet(path, columns=["instrument_code"])["instrument_code"]
        return {str(c).lower(): str(c) for c in codes}

    def daily_prices(self, code: str) -> pd.DataFrame:
        return read_table(self._path("daily", code), DAILY_PRICES)

    def hourly_prices(self, code: str) -> pd.Series:
        return read_table(self._path("hourly", code), HOURLY_PRICES)["price"]

    def carry(self, code: str) -> pd.DataFrame:
        return read_table(self._path("carry", code), CARRY)

    def fx_rate(self, currency: str) -> pd.Series:
        if currency.upper() == "USD":
            return pd.Series(
                [1.0], index=pd.DatetimeIndex(["1900-01-01"], name="date"), name="rate"
            )
        return read_table(self._path("fx", f"{currency.lower()}usd"), FX)["rate"]

    def catalogue(self) -> InstrumentCatalogue:
        path = self.root / "instruments" / "catalogue.parquet"
        df = pd.read_parquet(path)

        validate(df, CATALOGUE)
        return InstrumentCatalogue(df)

    def example_returns(self) -> pd.DataFrame:
        path = self.root / "returns" / "example_instrument_returns.parquet"
        return read_table(path, EXAMPLE_RETURNS)
