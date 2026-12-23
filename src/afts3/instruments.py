"""Instrument metadata: the ``Instrument`` record and its catalogue."""

import dataclasses
import re
from dataclasses import dataclass
from typing import Any

import pandas as pd

_SERIES_SUFFIX = re.compile(r"_C\d+$")


@dataclass(frozen=True)
class Instrument:
    instrument_code: str
    description: str | None = None
    asset_class: str | None = None
    region: str | None = None
    currency: str | None = None
    multiplier: float | None = None
    tick_size: float | None = None
    commission: float | None = None
    spread_ticks: float | None = None
    cost_per_contract: float | None = None
    rolls_per_year: float | None = None
    sr_cost: float | None = None
    snapshot_price: float | None = None
    snapshot_fx: float | None = None
    snapshot_ann_std: float | None = None
    ib_symbol: str | None = None
    ib_exchange: str | None = None
    ib_currency: str | None = None
    ib_multiplier: float | None = None
    ib_price_magnifier: float | None = None


_STRING_FIELDS = {
    f.name for f in dataclasses.fields(Instrument) if f.type == (str | None)
} | {"instrument_code"}


def _plain(name: str, value: Any) -> object:
    if value is None or pd.isna(value):
        return None
    return str(value) if name in _STRING_FIELDS else float(value)


class InstrumentCatalogue:
    """Lookup of ``Instrument`` records by code, built from the catalogue table."""

    def __init__(self, df: pd.DataFrame):
        self._df = df.reset_index(drop=True)
        names = {f.name for f in dataclasses.fields(Instrument)}
        self._instruments: dict[str, Instrument] = {}
        for row in self._df.to_dict("records"):
            kwargs = {k: _plain(k, v) for k, v in row.items() if k in names}
            ins = Instrument(**kwargs)  # type: ignore[arg-type]
            self._instruments[ins.instrument_code] = ins

    def get(self, code: str) -> Instrument:
        """Return the instrument for ``code``; ``VIX_C2`` resolves to ``VIX``."""
        if code in self._instruments:
            return self._instruments[code]
        base = _SERIES_SUFFIX.sub("", code)
        try:
            return self._instruments[base]
        except KeyError:
            raise KeyError(
                f"Unknown instrument {code!r}; available: {self.codes()}"
            ) from None

    def codes(self) -> list[str]:
        return list(self._instruments)

    def by_asset_class(self, asset_class: str) -> list[str]:
        return [c for c, i in self._instruments.items() if i.asset_class == asset_class]

    def to_frame(self) -> pd.DataFrame:
        return self._df.copy()
