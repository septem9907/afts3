"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Percentage returns of a position and their aggregation.
"""  # noqa: E501

import pandas as pd

from afts3.timeseries import align_to_index


def perc_returns(
    position: pd.Series,
    adjusted_price: pd.Series,
    fx: pd.Series,
    multiplier: float,
    capital: float | pd.Series,
) -> pd.Series:
    """Percentage return of holding ``position`` contracts, in base currency.

    AFTS: ch1 · original: chapter1.calculate_perc_returns
    """
    price_points = adjusted_price.diff() * position.shift(1)
    in_instrument_ccy = price_points * multiplier
    fx_aligned = align_to_index(fx, adjusted_price.index)
    return in_instrument_ccy * fx_aligned / capital


def aggregate_returns(df_returns: pd.DataFrame) -> pd.Series:
    """Sum instrument returns per date, dropping dates with no data at all.

    AFTS: ch4 · original: chapter4.aggregate_returns
    """
    return df_returns.dropna(how="all").sum(axis=1)
