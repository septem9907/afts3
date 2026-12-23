"""Write AFTS3's local data in pysystemtrade's CSV layout.

The files are the ones pysystemtrade's own CSV readers take
(``csvFuturesAdjustedPricesData``, ``csvFuturesMultiplePricesData`` and
``csvFxPricesData``); its ``csvconfig`` folder holds the instrument and spread-cost
tables. Rows are AFTS3's rows; floats are written at full precision, dates at midnight,
contract ids as eight digits.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

import pandas as pd

from afts3.data.repository import MarketDataRepository
from afts3.instruments import Instrument
from afts3.integrations.pysystemtrade.formats import (
    MULTIPLE_COLUMNS,
    fx_identifier,
    int64_to_contracts,
)

DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
INSTRUMENT_CONFIG_COLUMNS = (
    "Instrument",
    "Description",
    "Pointsize",
    "Currency",
    "AssetClass",
    "PerBlock",
    "Percentage",
    "PerTrade",
    "Region",
)


def export_csv(
    repo: MarketDataRepository,
    codes: Sequence[str],
    dest: Path | str,
    *,
    currencies: Sequence[str] = (),
    costs: Mapping[str, float] | None = None,
    skip_rows_without_contracts: bool = False,
) -> list[Path]:
    """Write ``codes`` (and their FX) under ``dest`` in pysystemtrade's CSV layout.

    Writes ``adjusted_prices_csv``, ``multiple_prices_csv``, ``fx_prices_csv`` (the
    instruments' non-USD currencies plus ``currencies``) and ``csvconfig``
    (``instrumentconfig.csv``, ``spreadcosts.csv``). ``SpreadCost`` is
    ``cost_per_contract / multiplier``, so pysystemtrade's cost per contract equals
    AFTS3's whole cost; ``costs`` overrides the catalogue. Multiple prices keep
    every carry row, a missing contract id written as ``""``; with
    ``skip_rows_without_contracts`` the rows without a price or carry contract are
    left out, because pysystemtrade's carry
    (``sysobjects.carry_data.rawCarryData``) reads contract ids as floats and fails
    on ``""`` (such rows hold no price, carry or forward value; one that does
    raises). Raises
    ``ValueError`` naming the instrument that has no cost, or several series
    (``VIX``), or a skipped row with a value, and ``KeyError`` for a currency the
    repository does not have; nothing is written in these cases (every input is read
    before the first file).
    Returns the files written.

    AFTS: new
    PST: sysdata.csv.csv_adjusted_prices.csvFuturesAdjustedPricesData
    PST: sysdata.csv.csv_multiple_prices.csvFuturesMultiplePricesData
    PST: sysdata.csv.csv_spot_fx.csvFxPricesData
    """
    dest = Path(dest)
    costs = costs or {}
    catalogue = repo.catalogue()
    instruments: dict[str, Instrument] = {}
    prices: dict[str, pd.DataFrame] = {}  # each instrument's daily prices, read once
    for code in codes:
        instruments[code], prices[code] = _checked_instrument(
            repo, catalogue.get(code), code, costs
        )
    fx_codes = sorted(
        {
            i.currency.upper()
            for i in instruments.values()
            if i.currency is not None and i.currency.upper() != "USD"
        }
        | {c.upper() for c in currencies if c.upper() != "USD"}
    )

    multiples = {
        code: _multiple_prices(repo, code, skip_rows_without_contracts)
        for code in instruments
    }
    rates = {currency: repo.fx_rate(currency) for currency in fx_codes}  # may raise
    written: list[Path] = []
    for code in instruments:
        adjusted = prices[code]["adjusted"].rename("price")
        written.append(_write(adjusted, dest / "adjusted_prices_csv" / f"{code}.csv"))
        written.append(
            _write(multiples[code], dest / "multiple_prices_csv" / f"{code}.csv")
        )
    for currency, rate in rates.items():
        rate = rate.rename("PRICE")
        path = dest / "fx_prices_csv" / f"{fx_identifier(currency)}.csv"
        written.append(_write(rate, path))

    config = pd.DataFrame(
        [
            {
                "Instrument": code,
                "Description": ins.description or "",
                "Pointsize": ins.multiplier,
                "Currency": ins.currency,
                "AssetClass": ins.asset_class or "",
                "PerBlock": 0,
                "Percentage": 0,
                "PerTrade": 0,
                "Region": ins.region or "",
            }
            for code, ins in instruments.items()
        ],
        columns=list(INSTRUMENT_CONFIG_COLUMNS),
    )
    spread = pd.DataFrame(
        {
            "Instrument": list(instruments),
            "SpreadCost": [
                _cost(code, ins, costs) / _multiplier(code, ins)
                for code, ins in instruments.items()
            ],
        }
    )
    for name, table in (("instrumentconfig", config), ("spreadcosts", spread)):
        path = dest / "csvconfig" / f"{name}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(path, index=False)
        written.append(path)
    return written


def _multiple_prices(
    repo: MarketDataRepository, code: str, skip_rows_without_contracts: bool
) -> pd.DataFrame:
    carry = repo.carry(code)
    if skip_rows_without_contracts:
        carry = _rows_with_contracts(carry, code)
    out = pd.DataFrame(index=carry.index)
    for column in MULTIPLE_COLUMNS:
        name = column.lower()
        if name not in carry.columns:  # forward and forward_contract are optional
            out[column] = (
                ""
                if name.endswith("_contract")
                else pd.Series(float("nan"), carry.index)
            )
        elif name.endswith("_contract"):
            out[column] = int64_to_contracts(carry[name])
        else:
            out[column] = carry[name]
    return out


def _rows_with_contracts(carry: pd.DataFrame, code: str) -> pd.DataFrame:
    """The carry rows with both contract ids; a dropped row must hold no value."""
    missing = carry["price_contract"].isna() | carry["carry_contract"].isna()
    holds = carry["price"].notna() | carry["carry"].notna()
    if "forward" in carry:
        holds = holds | carry["forward"].notna()
    valued = missing & holds
    if valued.any():
        day = carry.index[valued.to_numpy()][0]
        raise ValueError(
            f"{code}: the carry row of {day:%Y-%m-%d} has a price, carry or forward "
            "but no price or carry contract; it cannot be left out"
        )
    return carry.loc[~missing.to_numpy()]


def _write(data: pd.Series | pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(path, index_label="DATETIME", date_format=DATE_FORMAT)
    return path


def _multiplier(code: str, instrument: Instrument) -> float:
    if instrument.multiplier is None or not instrument.multiplier > 0:
        raise ValueError(f"{code}: the catalogue has no positive multiplier")
    return instrument.multiplier


def _cost(code: str, instrument: Instrument, costs: Mapping[str, float]) -> float:
    cost = costs.get(code, instrument.cost_per_contract)
    if cost is None:
        raise ValueError(f"{code}: no cost_per_contract in the config or the catalogue")
    return float(cost)


def _checked_instrument(
    repo: MarketDataRepository,
    instrument: Instrument,
    code: str,
    costs: Mapping[str, float],
) -> tuple[Instrument, pd.DataFrame]:
    """The catalogue record and daily prices of ``code``, after the refusals of
    ``export_csv``; the prices are read once."""
    try:
        prices = repo.daily_prices(code)
    except KeyError:
        series = [f"{code}_C{n}" for n in (1, 2, 3)]
        try:
            repo.daily_prices(series[0])
        except KeyError:
            raise  # an unknown code: the repository's own message names it
        raise ValueError(
            f"{code}: several series ({series[0]}..C{len(series)}); "
            "export one series, or build a synthetic instrument"
        ) from None
    _cost(code, instrument, costs)
    _multiplier(code, instrument)
    if instrument.currency is None:
        raise ValueError(f"{code}: the catalogue has no currency")
    return instrument, prices
