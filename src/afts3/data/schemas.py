"""Table schemas for the Parquet data store and a validator for them.

A ``TableSchema`` maps column names to dtype strings. The special column name
``"*"`` means "every other non-time column has this dtype".
"""

from dataclasses import dataclass, field

import pandas as pd


class SchemaError(ValueError):
    """Raised when a DataFrame does not conform to its table schema."""


@dataclass(frozen=True)
class TableSchema:
    name: str
    time_column: str | None
    columns: dict[str, str]
    optional: frozenset[str] = field(default_factory=frozenset)


DAILY_PRICES = TableSchema(
    "daily_prices", "date", {"adjusted": "float64", "current": "float64"}
)
HOURLY_PRICES = TableSchema("hourly_prices", "datetime", {"price": "float64"})
# Note: the ``*_contract`` columns are nullable ``Int64``, so arithmetic on them
# gives nullable ``Float64``; cast to ``float64`` at the consumer boundary.
CARRY = TableSchema(
    "carry",
    "date",
    {
        "price": "float64",
        "carry": "float64",
        "price_contract": "Int64",
        "carry_contract": "Int64",
        "forward": "float64",
        "forward_contract": "Int64",
    },
    optional=frozenset({"forward", "forward_contract"}),
)
FX = TableSchema("fx", "date", {"rate": "float64"})
CATALOGUE = TableSchema(
    "catalogue",
    None,
    {
        "instrument_code": "string",
        "description": "string",
        "asset_class": "string",
        "region": "string",
        "currency": "string",
        "multiplier": "float64",
        "tick_size": "float64",
        "commission": "float64",
        "spread_ticks": "float64",
        "cost_per_contract": "float64",
        "rolls_per_year": "float64",
        "sr_cost": "float64",
        "snapshot_price": "float64",
        "snapshot_fx": "float64",
        "snapshot_ann_std": "float64",
        "ib_symbol": "string",
        "ib_exchange": "string",
        "ib_currency": "string",
        "ib_multiplier": "float64",
        "ib_price_magnifier": "float64",
    },
)
EXAMPLE_RETURNS = TableSchema("example_returns", "date", {"*": "float64"})


def _dtype_ok(series: pd.Series, expected: str) -> bool:
    if expected == "datetime64[ns]":
        return str(series.dtype) == "datetime64[ns]"
    if expected == "string":
        return pd.api.types.is_string_dtype(series.dtype) and not (
            series.dtype == object
            and series.notna().any()
            and not series.dropna().map(lambda v: isinstance(v, str)).all()
        )
    return str(series.dtype) == expected


def validate(df: pd.DataFrame, schema: TableSchema) -> None:
    """Raise ``SchemaError`` if ``df`` does not conform to ``schema``."""
    wildcard = schema.columns.get("*")
    required = {c: t for c, t in schema.columns.items() if c != "*"}
    expected = dict(required)
    if schema.time_column is not None:
        expected[schema.time_column] = "datetime64[ns]"
    for col, dtype in expected.items():
        if col not in df.columns:
            if col in schema.optional:
                continue
            raise SchemaError(f"{schema.name}: missing column {col!r}")
        if not _dtype_ok(df[col], dtype):
            raise SchemaError(
                f"{schema.name}: column {col!r} has dtype {df[col].dtype}, "
                f"expected {dtype}"
            )
    if wildcard is not None:
        for col in df.columns:
            if col in expected:
                continue
            if not _dtype_ok(df[col], wildcard):
                raise SchemaError(
                    f"{schema.name}: column {col!r} has dtype {df[col].dtype}, "
                    f"expected {wildcard}"
                )
    if wildcard is None:
        allowed = set(expected) | schema.optional
        stray = [c for c in df.columns if c not in allowed]
        if stray:
            raise SchemaError(f"{schema.name}: unexpected columns {stray}")
    if schema.time_column is not None:
        t = df[schema.time_column]
        if t.isna().any():
            raise SchemaError(f"{schema.name}: null values in {schema.time_column!r}")
        if schema.time_column == "date" and (t != t.dt.normalize()).any():
            raise SchemaError(
                f"{schema.name}: {schema.time_column!r} values must be at midnight"
            )
        if t.duplicated().any():
            raise SchemaError(
                f"{schema.name}: duplicate values in {schema.time_column!r}"
            )
        if not t.is_monotonic_increasing:
            raise SchemaError(
                f"{schema.name}: {schema.time_column!r} is not increasing"
            )
