"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Exponentially weighted correlation and covariance estimation (chapter 25).
"""  # noqa: E501

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from afts3.risk.volatility import VolEstimate
from afts3.timeseries import align_to_index, values_before

DATA_START: pd.Timestamp = pd.Timestamp("2000-01-01")


def weekly_index(
    prices: dict[str, pd.Series], start: pd.Timestamp = DATA_START
) -> pd.DatetimeIndex:
    """Weekly (7-day) grid spanning all the price series, from ``start``.

    AFTS: ch25 · original: correlation_estimate.get_common_weekly_index
    """
    weekly = pd.concat(prices, axis=1, sort=True).resample("7D").last()
    return pd.DatetimeIndex(weekly[start:].index)


def weekly_percentage_returns(
    adjusted: dict[str, pd.Series],
    current: dict[str, pd.Series],
    start: pd.Timestamp = DATA_START,
) -> pd.DataFrame:
    """Weekly percentage returns per instrument, columns in input order.

    Prices are aligned to the weekly grid with ``align_to_index``; unlike the
    original's ``reindex(..., method="ffill")`` this also fills interior NaNs
    (BUG-010 / spec section 7 rule 3: the project-wide alignment rule);
    results are identical for NaN-free inputs and harmless for this universe.

    AFTS: ch25 · original: correlation_estimate.get_weekly_df_of_percentage_returns
    """
    grid = weekly_index(adjusted, start)
    columns = {}
    for code in adjusted:
        weekly_adj = align_to_index(adjusted[code], grid)
        weekly_cur = align_to_index(current[code], grid)
        columns[code] = weekly_adj.diff() / weekly_cur.shift(1)
    out = pd.concat(columns, axis=1)
    out.columns = list(adjusted.keys())
    return out


def exponential_correlations(
    weekly_returns: pd.DataFrame, span: int = 25, min_periods: int = 3
) -> pd.DataFrame:
    """Pairwise exponentially weighted correlations, indexed ``(date, asset)``.

    AFTS: ch25 · original: correlation_estimate.calculate_exponential_correlations
    """
    return weekly_returns.ewm(span=span, min_periods=min_periods, ignore_na=True).corr(
        pairwise=True
    )


def correlation_at_date(
    exp_corr: pd.DataFrame, date: pd.Timestamp, columns: list[str]
) -> pd.DataFrame:
    """Correlation matrix from the last block strictly before ``date``.

    The block is labelled with its own asset names and then reordered to
    ``columns``; names absent from the block raise ``ValueError``. All-NaN
    when no block precedes ``date``.

    AFTS: ch25 · original: correlation_estimate.get_correlation_estimate_at_date
    """
    n = exp_corr.shape[1]
    before = exp_corr[exp_corr.index.get_level_values(0) < date].tail(n)
    if before.shape[0] == 0:
        labels = list(exp_corr.columns)
        block = pd.DataFrame(np.nan, index=labels, columns=labels)
    else:
        block = pd.DataFrame(
            before.to_numpy(dtype=float),
            index=before.index.get_level_values(1),
            columns=before.columns,
        )
    missing = [c for c in columns if c not in block.columns]
    if missing:
        raise ValueError(f"columns not in the correlation matrix: {missing}")
    return block.loc[list(columns), list(columns)]


def shrink_correlation(
    corr: pd.DataFrame, offdiag: float = 0.0, shrinkage: float = 0.5
) -> pd.DataFrame:
    """Shrink towards a matrix with unit diagonal and ``offdiag`` elsewhere.

    ``shrinkage`` 1 returns the prior, 0 returns ``corr``.

    AFTS: ch25 · original: correlation_estimate.correlationEstimate.shrink_to_offdiag
    """
    n = corr.shape[0]
    prior_values = np.full((n, n), float(offdiag))
    np.fill_diagonal(prior_values, 1.0)
    prior = pd.DataFrame(prior_values, index=corr.index, columns=corr.columns)
    if shrinkage == 1.0:
        return prior
    if shrinkage == 0.0:
        return corr.copy()
    return shrinkage * prior + (1 - shrinkage) * corr


def covariance_from_correlation(corr: pd.DataFrame, stdev: pd.Series) -> pd.DataFrame:
    """``diag(sigma) corr diag(sigma)``; assets lacking data get NaN rows/columns.

    An asset has data when its correlation column holds at least two non-NaN
    values and its standard deviation is not NaN. Label order is
    ``corr.columns`` (the original's set ordering is BUG-013).

    The product is taken elementwise, so a NaN stays in its own entry (the
    original's matrix product spread one NaN pair over the whole matrix: BUG-026).
    A missing pair between two assets that both have data takes the shrinkage
    prior, an off-diagonal correlation of 0, so its covariance is 0; a NaN on the
    diagonal is left NaN (that asset is "without data"). Direct callers of the
    optimiser that pass a NaN off-diagonal still get a ``ValueError``; the engine
    path never produces one.

    AFTS: ch25 · original: correlation_estimate.calculate_covariance_given_correlation_and_stdev
    """  # noqa: E501
    columns = list(corr.columns)
    sigma = stdev.reindex(columns)
    has_corr = corr.notna().sum() >= 2
    has_data = [c for c in columns if bool(has_corr[c]) and not np.isnan(sigma[c])]
    out = pd.DataFrame(np.nan, index=columns, columns=columns)
    if has_data:
        s = sigma[has_data].to_numpy(dtype=float)
        sub = corr.loc[has_data, has_data].to_numpy(dtype=float)
        cov = sub * np.outer(s, s)
        off_diagonal = ~np.eye(len(has_data), dtype=bool)
        cov[off_diagonal & np.isnan(cov)] = 0.0
        out.loc[has_data, has_data] = cov
    return out


@dataclass(frozen=True, eq=False)
class CovarianceList:
    """Covariance matrices with the dates they were fitted at."""

    matrices: list[pd.DataFrame]
    fit_dates: pd.DatetimeIndex

    def most_recent_before(self, date: pd.Timestamp) -> pd.DataFrame:
        """Matrix fitted at the last fit date before ``date`` (first if none).

        AFTS: ch25 · original: correlation_estimate.covarianceList.most_recent_covariance_before_date
        """  # noqa: E501
        n = int((self.fit_dates < date).sum())
        return self.matrices[n - 1 if n > 0 else 0]


def common_index(
    series: Mapping[str, pd.Series], start: pd.Timestamp = DATA_START
) -> pd.DatetimeIndex:
    """Sorted union of the series' dates, from ``start`` inclusive.

    AFTS: ch25 · original: correlation_estimate.get_common_index
    """
    union = pd.DatetimeIndex([])
    for one in series.values():
        union = union.union(one.index)
    return union[union >= start]


def covariance_matrices(
    adjusted: dict[str, pd.Series],
    current: dict[str, pd.Series],
    vols: dict[str, VolEstimate],
) -> CovarianceList:
    """Weekly covariance matrices from exponential correlations and vols.

    Correlations are shrunk 0.5 towards zero off-diagonals; sigma is each
    instrument's annualised volatility strictly before the fit date. The result is
    that of ``correlation_at_date``, ``shrink_correlation`` and
    ``covariance_from_correlation`` applied to one date after the other; here all
    weeks are calculated together, as arrays.

    Units contract: every ``VolEstimate`` must be annualised and in
    percentage-return terms, so the covariance is of annualised fractional
    returns. Labels follow the ``adjusted`` key order; assets without data
    have NaN rows/columns, which consumers must subset out; a missing pair
    between two assets with data is 0 (BUG-026, see ``covariance_from_correlation``).

    AFTS: ch25 · original: correlation_estimate.calculate_covariance_matrices
    """
    for code, vol in vols.items():
        if not (vol.annualised and vol.use_perc_returns):
            raise ValueError(
                f"{code}: covariance_matrices needs an annualised vol in "
                "percentage-return terms (annualised=True, use_perc_returns=True)"
            )
    if set(vols) != set(adjusted) or set(current) != set(adjusted):
        raise ValueError("adjusted, current and vols must have the same keys")
    weekly = weekly_percentage_returns(adjusted, current)
    exp_corr = exponential_correlations(weekly)
    names = list(adjusted.keys())
    sigmas = pd.DataFrame(
        {name: values_before(vols[name].values, weekly.index) for name in names}
    )
    rows = pd.MultiIndex.from_product([weekly.index, names])
    if not exp_corr.index.equals(rows) or list(exp_corr.columns) != names:
        raise ValueError(
            "the weekly correlations must hold one block per week, in date order, "
            "with rows and columns in the order of the instruments"
        )

    # Every array has one entry per week on its first axis: correlations and
    # covariances are (weeks, n, n), one n by n matrix per week; sigma is (weeks, n).
    weeks, n = weekly.shape
    fitted = exp_corr.to_numpy(dtype=float).reshape(weeks, n, n)
    sigma = sigmas.to_numpy(dtype=float)

    # A week uses the correlations of the week before it, so it never looks ahead;
    # nothing comes before the first week, which stays NaN.
    corr = np.full((weeks, n, n), np.nan)
    corr[1:] = fitted[:-1]
    del exp_corr, fitted  # each as large as ``corr``: free the memory before going on

    shrinkage = 0.5
    corr = shrinkage * np.eye(n) + (1 - shrinkage) * corr

    # The two rules of ``covariance_from_correlation``, written again for all weeks at
    # once (a unit test compares the two). Rule 1: an asset has data when its
    # correlation column holds at least two values and its sigma is known. The sigma
    # of the others becomes NaN, and with it their row and column of the covariance.
    has_data = (np.count_nonzero(~np.isnan(corr), axis=1) >= 2) & ~np.isnan(sigma)
    sigma = np.where(has_data, sigma, np.nan)
    cov = corr * (sigma[:, :, np.newaxis] * sigma[:, np.newaxis, :])

    # Rule 2: a missing pair between two assets with data is 0 (BUG-026); a missing
    # value on the diagonal stays NaN.
    pair_has_data = has_data[:, :, np.newaxis] & has_data[:, np.newaxis, :]
    off_diagonal = ~np.eye(n, dtype=bool)
    cov[pair_has_data & off_diagonal & np.isnan(cov)] = 0.0

    # Each DataFrame is a window on its own week of ``cov`` (``copy=False``). The
    # windows do not overlap, so a caller may change one matrix without touching
    # another. A copy would store each matrix column by column instead of row by row,
    # and matrix products on it could differ in the last digit.
    labels = pd.Index(names)
    matrices = [
        pd.DataFrame(matrix, index=labels, columns=labels, copy=False) for matrix in cov
    ]
    return CovarianceList(matrices=matrices, fit_dates=weekly.index)


def diversification_multiplier(weights: pd.Series, corr: pd.DataFrame) -> float:
    """Instrument diversification multiplier ``1 / sqrt(w' corr w)``.

    1.0 for a single asset.

    AFTS: ch4 · original: chapter4_static_instrument_selection.calculate_idm
    """
    if len(weights) == 1:
        return 1.0
    names = list(weights.index)
    w = weights.to_numpy(dtype=float)
    c = corr.loc[names, names].to_numpy(dtype=float)
    return float(1.0 / np.sqrt(w @ c @ w))
