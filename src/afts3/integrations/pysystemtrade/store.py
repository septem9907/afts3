"""Write a pysystemtrade-layout Parquet store from a ``MarketDataRepository``."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from afts3.data.repository import MarketDataRepository
from afts3.integrations.pysystemtrade.formats import (
    ADJUSTED_PRICES,
    MULTIPLE_COLUMNS,
    MULTIPLE_PRICES,
    SPOT_FX,
    STORE_INDEX_NAME,
    fx_identifier,
    int64_to_contracts,
)


def _write(frame: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = frame.copy()
    frame.index.name = STORE_INDEX_NAME
    frame.columns = frame.columns.astype(object)  # pandas 3 labels them ``str``
    for name in frame.columns:
        if pd.api.types.is_string_dtype(frame[name]):
            # pandas 3 would write ``large_string``; pysystemtrade writes ``string``
            frame[name] = frame[name].astype(object)
    frame.to_parquet(path, coerce_timestamps="us", allow_truncated_timestamps=True)
    return path


def write_store(
    repo: MarketDataRepository,
    codes: Sequence[str],
    store: Path,
    currencies: Sequence[str] = (),
    *,
    overwrite: bool = False,
) -> list[Path]:
    """Write ``codes`` and ``currencies`` as pysystemtrade's Parquet classes would.

    Files: ``futures_adjusted_prices/{CODE}`` (``price``),
    ``futures_multiple_prices/{CODE}`` (the six columns; prices float64, contracts
    strings with ``""`` when missing; ``FORWARD`` NaN and ``FORWARD_CONTRACT`` ``""``
    when the repository has no forward) and ``spotfx_prices/{CCY}USD`` (``price``).
    The index is named ``index``. Raises ``FileExistsError`` naming the first file
    that already exists, before writing anything, unless ``overwrite=True``. Returns
    the paths written.

    AFTS: new
    PST: sysdata.parquet.parquet_access.ParquetAccess
    """
    store = Path(store)
    if not overwrite:
        targets = [
            store / folder / f"{code}.parquet"
            for code in codes
            for folder in (ADJUSTED_PRICES, MULTIPLE_PRICES)
        ] + [store / SPOT_FX / f"{fx_identifier(c)}.parquet" for c in currencies]
        for target in targets:
            if target.exists():
                raise FileExistsError(
                    f"{target} already exists; overwrite=True replaces it"
                )
    written: list[Path] = []
    for code in codes:
        adjusted = repo.daily_prices(code)["adjusted"].astype("float64")
        frame = pd.DataFrame({"price": adjusted})
        written.append(_write(frame, store / ADJUSTED_PRICES / f"{code}.parquet"))

        carry = repo.carry(code)
        n = len(carry)
        nan = pd.Series(np.nan, index=carry.index, dtype="float64")
        missing = pd.Series(pd.array([pd.NA] * n, dtype="Int64"), index=carry.index)
        columns = {
            "CARRY": carry["carry"].astype("float64"),
            "CARRY_CONTRACT": int64_to_contracts(carry["carry_contract"]),
            "PRICE": carry["price"].astype("float64"),
            "PRICE_CONTRACT": int64_to_contracts(carry["price_contract"]),
            "FORWARD": (
                carry["forward"].astype("float64") if "forward" in carry else nan
            ),
            "FORWARD_CONTRACT": int64_to_contracts(
                carry["forward_contract"] if "forward_contract" in carry else missing
            ),
        }
        multiple = pd.DataFrame({name: columns[name] for name in MULTIPLE_COLUMNS})
        written.append(_write(multiple, store / MULTIPLE_PRICES / f"{code}.parquet"))
    for currency in currencies:
        rate = repo.fx_rate(currency).astype("float64")
        frame = pd.DataFrame({"price": rate})
        name = fx_identifier(currency)
        written.append(_write(frame, store / SPOT_FX / f"{name}.parquet"))
    return written
