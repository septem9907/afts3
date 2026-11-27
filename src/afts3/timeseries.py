"""Small time-series helpers shared by every layer."""

import numpy as np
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
    source_tz, target_tz = getattr(series.index, "tz", None), getattr(index, "tz", None)
    if source_tz != target_tz:
        raise ValueError(
            "align_to_index needs both indexes naive or in the same time zone, "
            f"got series tz={source_tz} and index tz={target_tz}"
        )
    return series.reindex(series.index.union(index)).ffill().reindex(index)


def values_before(series: pd.Series, dates: pd.DatetimeIndex) -> pd.Series:
    """Value of the last row strictly before each date, as stored.

    A date on or before the first row gets NaN. Unlike ``align_to_index`` a NaN
    row is returned as NaN, not skipped, and the row dated exactly on the date
    is not used: this is the "data known before today" rule. The index of
    ``series`` must be monotonic increasing, otherwise ``ValueError``.

    AFTS: ch25 · original: correlation_estimate.get_row_of_series_before_date
    """
    if not series.index.is_monotonic_increasing:
        raise ValueError("values_before needs a monotonic increasing index")
    count = series.index.searchsorted(dates, side="left")
    values = series.to_numpy(dtype=float)
    out = np.full(len(dates), np.nan)
    known = count > 0
    out[known] = values[count[known] - 1]
    return pd.Series(out, index=dates)


def known_next_day(daily: pd.Series) -> pd.Series:
    """Re-stamp daily values one calendar day (24 hours) later, values unchanged.

    A daily row is stamped at midnight but holds a price from later that day, so
    nothing stamped on day *t* can be used by bars of day *t*; the value for
    day *t* is known from midnight of *t* + 1: each value becomes known one
    calendar day (24 hours) after its stamp, and daily data is stamped at
    midnight, so from the next midnight. Align the result to a finer
    index with ``align_to_index``: a Sunday bar then gets Friday's value, a
    Monday bar also Friday's, a Tuesday bar Monday's. Valid whatever the time
    of day the daily price stands for (NOTE-026).

    AFTS: new — fixes the look-ahead of BUG-028 (chapter26.calculate_equilibrium
    and calculate_sigma_p read the daily row on its own date).
    """
    return daily.set_axis(daily.index + pd.Timedelta(days=1))
