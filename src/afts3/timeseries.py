"""Small time-series helpers shared by every layer."""

import pandas as pd


def align_to_index(series: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """Forward-fill ``series`` onto ``index``.

    Each target timestamp gets the last known value at or before it; timestamps
    before the first value stay NaN.

    AFTS: ch4 · original: chapter4.create_fx_series_given_adjusted_prices — the
    original used exact ``reindex(index).ffill()``, which only fills dates that
    are already in the series' own index (all-NaN for a one-row series, and
    frozen for stamps that are not on the price dates); this version fills from
    the union of both indexes, so it always uses the latest earlier value.
    """
    return series.reindex(series.index.union(index)).ffill().reindex(index)
