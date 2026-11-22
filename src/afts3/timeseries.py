"""Small time-series helpers shared by every layer."""

import pandas as pd


def align_to_index(series: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """Forward-fill ``series`` onto ``index``.

    Each target timestamp gets the last known value at or before it; timestamps
    before the first value stay NaN. Interior NaNs of ``series`` are filled
    too (a NaN in the source is skipped in favour of the previous valid value),
    unlike ``reindex(index, method="ffill")``, which would copy the NaN. That
    is acceptable for the slowly moving series this aligns (FX rates, unit
    costs, positions over a calendar gap): a missing observation means
    "unknown", and the last known value is the best estimate.

    AFTS: ch4 · original: chapter4.create_fx_series_given_adjusted_prices — the
    original used exact ``reindex(index).ffill()``, which only fills dates that
    are already in the series' own index (all-NaN for a one-row series, and
    frozen for stamps that are not on the price dates); this version fills from
    the union of both indexes, so it always uses the latest earlier value.
    """
    return series.reindex(series.index.union(index)).ffill().reindex(index)
