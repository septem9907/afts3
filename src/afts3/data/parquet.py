"""Low-level Parquet reading with schema validation."""

from pathlib import Path

import pandas as pd

from afts3.data.schemas import TableSchema, validate


def read_table(path: Path, schema: TableSchema) -> pd.DataFrame:
    """Read ``path``, validate it against ``schema`` and index by its time column."""
    df = pd.read_parquet(path)
    validate(df, schema)
    if schema.time_column is not None:
        df = df.set_index(schema.time_column)
    return df
