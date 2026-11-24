"""Expected portfolio risk from the weekly covariance estimates (tactic 4).

This module is new code, not a port. The original ``tactic4.py`` imports the
covariance functions of ``correlation_estimate`` and never calls them: it ends after
the chapter 11 backtest (NOTE-018). The risk calculation here is ours, built on
those covariance functions; it is not the book's published method.
"""

from collections.abc import Mapping

import numpy as np
import pandas as pd

from afts3.portfolio.correlation import CovarianceList
from afts3.risk.sizing import weight_per_contract
from afts3.timeseries import align_to_index

# A variance this close below zero is rounding noise; below it is a bug (the same
# rule as `afts3.trading.optimisation.VARIANCE_TOLERANCE`, which `portfolio` may not
# import).
VARIANCE_TOLERANCE = 1e-12


def position_weights(
    positions: Mapping[str, pd.Series],
    prices: Mapping[str, pd.Series],
    fx: Mapping[str, pd.Series],
    multipliers: Mapping[str, float],
    capital: float,
) -> pd.DataFrame:
    """Notional exposure of each instrument as a fraction of capital.

    ``position × multiplier × price × fx / capital``, one column per instrument in
    ``positions`` order, on the union of the PRICE dates. Positions, prices and FX
    are put on that union with ``align_to_index``, which holds the last value after
    an instrument's own data ends: a position, price or FX rate is carried forward
    over other instruments' dates and past the instrument's last date (before its
    first value the weight is NaN). So a finished instrument keeps its last
    exposure instead of dropping out of the portfolio.

    Ours, not the book's (NOTE-018).

    AFTS: new
    """
    union = pd.DatetimeIndex([])
    for code in positions:
        union = union.union(prices[code].index)
    columns = {}
    for code in positions:
        columns[code] = align_to_index(positions[code], union) * weight_per_contract(
            align_to_index(prices[code], union),
            align_to_index(fx[code], union),
            multipliers[code],
            capital,
        )
    return pd.DataFrame(columns, index=union)


def portfolio_risk(weights: pd.DataFrame, covariances: CovarianceList) -> pd.Series:
    """Annualised expected standard deviation of the portfolio return.

    ``sqrt(w' Σ w)`` as a fraction of capital, with ``w`` the day's weights and Σ
    the covariance matrix fitted strictly before that date
    (``CovarianceList.most_recent_before``). Zero and NaN weights are left out. A
    non-zero weight whose covariance is unknown gives NaN that day; a day with no
    non-zero weight gives 0.0. Before the first fit date (no matrix fitted strictly
    before the date) ``most_recent_before`` would return the first, later matrix;
    that would look ahead, so a held position gives NaN there instead. Raises
    ``ValueError`` for an empty covariance list, a weights column that is not a
    label of the matrices, an infinite weight (NaN means "left out", infinity is a
    bug upstream) and a variance below ``-1e-12``; a variance between that and
    zero counts as 0.

    This risk calculation is ours (NOTE-018): the original tactic 4 script stops
    before computing any risk, so this is built on the original's covariance
    functions, not the book's published method.

    AFTS: new
    """
    if not covariances.matrices:
        raise ValueError("portfolio_risk: empty covariance list")
    if np.isinf(weights.to_numpy(dtype=float)).any():
        raise ValueError("portfolio_risk: infinite weight (a NaN is left out)")
    columns = list(weights.columns)
    available = covariances.matrices[0].columns
    missing = [c for c in columns if c not in available]
    if missing:
        raise ValueError(f"columns not in the covariance matrices: {missing}")
    arrays: dict[int, np.ndarray] = {}  # numpy copy of each matrix, built once
    values = weights.to_numpy(dtype=float)
    out = np.empty(len(weights))
    for row, date in enumerate(weights.index):
        w = values[row]
        held = np.flatnonzero(np.nan_to_num(w, nan=0.0) != 0.0)
        if held.size == 0:
            out[row] = 0.0
            continue
        if not (covariances.fit_dates < date).any():
            out[row] = np.nan  # only later matrices exist: no look-ahead
            continue
        matrix = covariances.most_recent_before(date)
        if id(matrix) not in arrays:
            arrays[id(matrix)] = matrix.loc[columns, columns].to_numpy(dtype=float)
        sub = arrays[id(matrix)][np.ix_(held, held)]
        if np.isnan(sub).any():
            out[row] = np.nan
        else:
            variance = float(w[held] @ sub @ w[held])
            if variance < -VARIANCE_TOLERANCE:
                raise ValueError(f"negative variance {variance} on {date.date()}")
            out[row] = np.sqrt(max(variance, 0.0))
    return pd.Series(out, index=weights.index, name="portfolio_risk")
