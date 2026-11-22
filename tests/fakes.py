"""In-memory ``MarketDataRepository`` for tests."""

import numpy as np
import pandas as pd

from afts3.data.repository import Kind
from afts3.instruments import InstrumentCatalogue


class FakeRepository:
    """Two instruments: AAA (USD) and BBB (EUR, dates shifted one business day)."""

    def __init__(self) -> None:
        rng = np.random.default_rng(4)
        days_a = pd.bdate_range("2020-01-01", periods=300, name="date")
        days_a = pd.DatetimeIndex(days_a.to_numpy(), name="date")  # no freq, as real
        days_b = days_a + pd.offsets.BDay(1)
        self._daily: dict[str, pd.DataFrame] = {}
        for code, days in (("AAA", days_a), ("BBB", days_b)):
            price = 100 + np.cumsum(rng.normal(0, 1, len(days)))
            self._daily[code] = pd.DataFrame(
                {"adjusted": price, "current": price.copy()}, index=days
            )
        self._eur = pd.Series(1.1, index=days_b[::2], name="rate")
        self._eur.index.name = "date"
        self._catalogue = pd.DataFrame(
            {
                "instrument_code": ["AAA", "BBB"],
                "currency": ["USD", "EUR"],
                "multiplier": [10.0, 5.0],
                "cost_per_contract": [1.0, 2.0],
            }
        )

    def daily_prices(self, code: str) -> pd.DataFrame:
        try:
            return self._daily[code].copy()
        except KeyError:
            raise KeyError(f"Unknown daily series {code!r}") from None

    def hourly_prices(self, code: str) -> pd.Series:
        if code not in self._daily:
            raise KeyError(f"Unknown hourly series {code!r}")
        idx = pd.date_range("2020-01-01", periods=5, freq="h", name="datetime")
        return pd.Series(100.0, index=idx, name="price")

    def carry(self, code: str) -> pd.DataFrame:
        daily = self._daily[self._known(code)]
        idx = daily.index
        return pd.DataFrame(
            {
                "price": daily["current"].to_numpy(),
                "carry": daily["current"].to_numpy() - 1.0,
                "price_contract": pd.array([20200300] * len(idx), dtype="Int64"),
                "carry_contract": pd.array([20200600] * len(idx), dtype="Int64"),
            },
            index=idx,
        )

    def _known(self, code: str) -> str:
        if code not in self._daily:
            raise KeyError(f"Unknown carry series {code!r}")
        return code

    def fx_rate(self, currency: str) -> pd.Series:
        if currency == "USD":
            return pd.Series(
                [1.0], index=pd.DatetimeIndex(["1900-01-01"], name="date"), name="rate"
            )
        if currency == "EUR":
            return self._eur.copy()
        raise KeyError(f"Unknown fx series {currency!r}")

    def catalogue(self) -> InstrumentCatalogue:
        return InstrumentCatalogue(self._catalogue)

    def example_returns(self) -> pd.DataFrame:
        idx = pd.bdate_range("2020-01-01", periods=5, name="date")
        return pd.DataFrame({"AAA": 0.0, "BBB": 0.0}, index=idx)

    def available(self, kind: Kind) -> list[str]:
        if kind == "fx":
            return ["EUR"]
        return sorted(self._daily)


class CarryCalendarRepository(FakeRepository):
    """Carry also stamped on some Saturdays, which have no price (as NOTE-002)."""

    def carry(self, code: str) -> pd.DataFrame:
        base = super().carry(code)
        fridays = base.index[base.index.day_of_week == 4][::3]
        extra = pd.DatetimeIndex(fridays + pd.Timedelta(days=1), name="date")
        return base.reindex(base.index.union(extra)).ffill()
