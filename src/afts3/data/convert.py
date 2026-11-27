"""Convert the original AFTS CSV files into the Parquet data store (spec 4.1)."""

from pathlib import Path

import pandas as pd

from afts3.data import schemas

SERIES_MAP: dict[str, str] = {
    "sp500": "SP500_micro",
    "eurostx": "EUROSTX",
    "us2": "US2",
    "us5": "US5",
    "us10": "US10",
    "gas": "GAS_US",
    "vix1": "VIX_C1",
    "vix2": "VIX_C2",
    "vix3": "VIX_C3",
}

# Static catalogue values for instruments hard-coded in the original scripts.
# Keys: description-free metadata; None means unknown (null).
_SERIES_META: dict[str, dict] = {
    "SP500_micro": dict(
        currency="USD",
        asset_class="Equity",
        multiplier=5,
        tick_size=0.25,
        cost_per_contract=0.875,
        ib_symbol="MES",
        ib_exchange="CME",
        ib_multiplier=5,
    ),
    "EUROSTX": dict(
        currency="EUR",
        asset_class="Equity",
        multiplier=10,
        tick_size=None,
        cost_per_contract=6.8,
        ib_symbol="ESTX50",
        ib_exchange="EUREX",
        ib_multiplier=10,
    ),
    "US2": dict(
        currency="USD",
        asset_class="Bond",
        multiplier=2000,
        tick_size=1 / 256,
        cost_per_contract=5.5,
        ib_symbol="ZT",
        ib_exchange="CBOT",
        ib_multiplier=2000,
    ),
    "US5": dict(
        currency="USD",
        asset_class="Bond",
        multiplier=1000,
        tick_size=None,
        cost_per_contract=None,
        ib_symbol="ZF",
        ib_exchange="CBOT",
        ib_multiplier=1000,
    ),
    "US10": dict(
        currency="USD",
        asset_class="Bond",
        multiplier=1000,
        tick_size=1 / 64,
        cost_per_contract=9.5,
        ib_symbol="ZN",
        ib_exchange="CBOT",
        ib_multiplier=1000,
    ),
    "GAS_US": dict(
        currency="USD",
        asset_class="OilGas",
        multiplier=10000,
        tick_size=None,
        cost_per_contract=15.3,
        ib_symbol="NG",
        ib_exchange="NYMEX",
        ib_multiplier=10000,
    ),
    "VIX": dict(
        currency="USD",
        asset_class="Vol",
        multiplier=1000,
        tick_size=None,
        cost_per_contract=None,
        ib_symbol="VIX",
        ib_exchange="CFE",
        ib_multiplier=1000,
    ),
}

_CONFIG_ASSET_CLASS: dict[str, str] = {
    **dict.fromkeys(["SOYBEAN", "MILKWET", "CORN"], "Ags"),
    **dict.fromkeys(["BTP", "BUND", "EDOLLAR", "US10"], "Bond"),
    **dict.fromkeys(["CAC", "DAX", "NASDAQ"], "Equity"),
    "NOK": "FX",
    **dict.fromkeys(["GOLD", "SILVER", "COPPER"], "Metals"),
    "ETHANOL": "OilGas",
    "VIX": "Vol",
}
_EUR_CODES = {"BTP", "BUND", "CAC", "DAX"}

_CONFIG_RENAME = {
    "instrument": "instrument_code",
    "price": "snapshot_price",
    "fx_rate": "snapshot_fx",
    "ann_std": "snapshot_ann_std",
    "SR_cost": "sr_cost",
}


def _read_time_csv(path: Path, time_column: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.lower() for c in df.columns]
    df = df.rename(columns={"index": time_column})
    df[time_column] = pd.to_datetime(df[time_column], format="ISO8601").astype(
        "datetime64[ns]"
    )
    if time_column == "date":
        # Daily tables are one row per date. Some source rows carry a late
        # same-day stamp (BUG-010): floor to midnight, keep the last row per day.
        df[time_column] = df[time_column].dt.normalize()
        df = df.drop_duplicates(subset=time_column, keep="last").reset_index(drop=True)
    return df


def _write(df: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, engine="pyarrow", compression="zstd", index=False)
    return path


def _daily(path: Path) -> pd.DataFrame:
    df = _read_time_csv(path, "date").rename(columns={"underlying": "current"})
    df = df[["date", "adjusted", "current"]].astype(
        {"adjusted": "float64", "current": "float64"}
    )
    schemas.validate(df, schemas.DAILY_PRICES)
    return df


def _hourly(path: Path) -> pd.DataFrame:
    df = _read_time_csv(path, "datetime")[["datetime", "price"]]
    df = df.astype({"price": "float64"})
    schemas.validate(df, schemas.HOURLY_PRICES)
    return df


def _carry(path: Path) -> pd.DataFrame:
    df = _read_time_csv(path, "date")
    base = ["date", "price", "carry", "price_contract", "carry_contract"]
    extra = [c for c in ("forward", "forward_contract") if c in df.columns]
    df = df[base + extra].copy()
    for col in ("price", "carry", "forward"):
        if col in df.columns:
            df[col] = df[col].astype("float64")
    for col in ("price_contract", "carry_contract", "forward_contract"):
        if col in df.columns:
            df[col] = df[col].astype("Int64")
    schemas.validate(df, schemas.CARRY)
    return df


def _fx(path: Path) -> pd.DataFrame:
    df = _read_time_csv(path, "date").rename(columns={"price": "rate"})
    df = df[["date", "rate"]].astype({"rate": "float64"})
    schemas.validate(df, schemas.FX)
    return df


def _returns(path: Path) -> pd.DataFrame:
    df = _read_time_csv(path, "date")
    # restore original instrument-code case in column names
    original = pd.read_csv(path, nrows=0).columns[1:]
    df.columns = ["date", *original]
    df = df.astype({c: "float64" for c in original})
    schemas.validate(df, schemas.EXAMPLE_RETURNS)
    return df


def build_catalogue(instrument_config_csv: Path) -> pd.DataFrame:
    """Build the instrument catalogue from ``instrument_config.csv`` plus
    the values hard-coded in the original scripts."""
    cfg = pd.read_csv(instrument_config_csv).rename(columns=_CONFIG_RENAME)
    rows: dict[str, dict] = {}
    for rec in cfg.to_dict("records"):
        code = rec["instrument_code"]
        rec["asset_class"] = _CONFIG_ASSET_CLASS.get(code)
        rec["currency"] = "EUR" if code in _EUR_CODES else "USD"
        rows[code] = rec
    for code, meta in _SERIES_META.items():
        rows.setdefault(code, {"instrument_code": code}).update(meta)

    df = pd.DataFrame(list(rows.values()))
    for col, dtype in schemas.CATALOGUE.columns.items():
        if dtype == "float64":
            df[col] = pd.to_numeric(df.get(col), errors="coerce").astype("float64")
        else:
            df[col] = df.get(col, pd.Series([None] * len(df))).astype(dtype)
    df = df[list(schemas.CATALOGUE.columns)].reset_index(drop=True)
    schemas.validate(df, schemas.CATALOGUE)
    return df


HOURLY_STEMS = ("sp500", "us2", "us10")


def _plan() -> list[tuple[str, object, str]]:
    """Every expected (source csv name, reader, relative parquet path)."""
    plan: list[tuple[str, object, str]] = []
    for stem, code in SERIES_MAP.items():
        fname = code.lower()
        plan.append((f"{stem}.csv", _daily, f"prices/daily/{fname}.parquet"))
        if stem in HOURLY_STEMS:
            plan.append(
                (f"{stem}_hourly.csv", _hourly, f"prices/hourly/{fname}.parquet")
            )
        plan.append((f"{stem}_carry.csv", _carry, f"carry/{fname}.parquet"))
    plan.append(("eur_fx.csv", _fx, "fx/eurusd.parquet"))
    plan.append(
        (
            "example_instrument_returns.csv",
            _returns,
            "returns/example_instrument_returns.parquet",
        )
    )
    plan.append(
        ("instrument_config.csv", build_catalogue, "instruments/catalogue.parquet")
    )
    return plan


def convert_all(source: Path, dest: Path, *, allow_missing: bool = False) -> list[Path]:
    """Convert the original CSVs in ``source`` into Parquet under ``dest``.

    Raises ``FileNotFoundError`` naming every missing expected source file,
    unless ``allow_missing`` is true (then missing files are skipped).
    Returns the list of files written.
    """
    source, dest = Path(source), Path(dest)
    plan = _plan()
    missing = [name for name, _, _ in plan if not (source / name).exists()]
    if missing and not allow_missing:
        raise FileNotFoundError(
            f"missing source files in {source}: {', '.join(missing)}"
        )
    return [
        _write(reader(source / name), dest / rel)
        for name, reader, rel in plan
        if (source / name).exists()
    ]
