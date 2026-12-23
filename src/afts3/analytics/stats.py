"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Performance statistics for percentage returns.
"""  # noqa: E501

from enum import Enum
from statistics import NormalDist

import pandas as pd

from afts3.constants import (
    BUSINESS_DAYS_IN_YEAR,
    MONTHS_PER_YEAR,
    SECONDS_PER_YEAR,
    WEEKS_PER_YEAR,
)


class Frequency(Enum):
    NATURAL = "natural"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


_PERIODS_PER_YEAR = {
    Frequency.MONTH: MONTHS_PER_YEAR,
    Frequency.WEEK: WEEKS_PER_YEAR,
    Frequency.YEAR: 1,
}

# MIG-001: "Y" -> "YE", "1M" -> "ME" under pandas 3.
_RESAMPLE_RULES = {Frequency.YEAR: "YE", Frequency.WEEK: "7D", Frequency.MONTH: "ME"}

QUANT_PERCENTILE_EXTREME = 0.01
QUANT_PERCENTILE_STD = 0.3
NORMAL_DISTR_RATIO = NormalDist().inv_cdf(QUANT_PERCENTILE_EXTREME) / (
    NormalDist().inv_cdf(QUANT_PERCENTILE_STD)
)


def calculate_stats(
    perc_return: pd.Series, at_frequency: Frequency = Frequency.NATURAL
) -> dict[str, float]:
    """Summary statistics of a percentage-return series at a frequency.

    AFTS: ch1 · original: chapter1.calculate_stats
    """
    at_freq = sum_at_frequency(perc_return, at_frequency)
    mean = ann_mean(at_freq, at_frequency)
    std = ann_std(at_freq, at_frequency)
    drawdowns = calculate_drawdown(at_freq)
    return dict(
        ann_mean=mean,
        ann_std=std,
        sharpe_ratio=mean / std,
        skew=at_freq.skew(),
        avg_drawdown=drawdowns.mean(),
        max_drawdown=drawdowns.max(),
        quant_ratio_lower=quant_ratio_lower(at_freq),  # BUG-001
        quant_ratio_upper=quant_ratio_upper(at_freq),
    )


def periods_per_year(at_frequency: Frequency) -> float:
    """Number of periods per year at a frequency (256 for natural).

    AFTS: ch1 · original: chapter1.periods_per_year
    """
    if at_frequency == Frequency.NATURAL:
        return BUSINESS_DAYS_IN_YEAR
    return _PERIODS_PER_YEAR[at_frequency]


def years_in_data(some_data: pd.Series) -> float:
    """Length of the series' index in years.

    AFTS: ch1 · original: chapter1.years_in_data
    """
    datediff = some_data.index[-1] - some_data.index[0]
    return datediff.total_seconds() / SECONDS_PER_YEAR


def sum_at_frequency(
    perc_return: pd.Series, at_frequency: Frequency = Frequency.NATURAL
) -> pd.Series:
    """Sum returns within each period of the frequency.

    AFTS: ch1 · original: chapter1.sum_at_frequency
    """
    if at_frequency == Frequency.NATURAL:
        return perc_return
    return perc_return.resample(_RESAMPLE_RULES[at_frequency]).sum()


def ann_mean(perc_return_at_freq: pd.Series, at_frequency: Frequency) -> float:
    """Annualised mean return.

    AFTS: ch1 · original: chapter1.ann_mean_given_frequency
    """
    return perc_return_at_freq.mean() * periods_per_year(at_frequency)


def ann_std(perc_return_at_freq: pd.Series, at_frequency: Frequency) -> float:
    """Annualised standard deviation of returns.

    AFTS: ch1 · original: chapter1.ann_std_given_frequency
    """
    return perc_return_at_freq.std() * (periods_per_year(at_frequency) ** 0.5)


def calculate_drawdown(perc_return: pd.Series) -> pd.Series:
    """Drawdown from the running maximum of cumulative returns.

    AFTS: ch1 · original: chapter1.calculate_drawdown
    """
    cum_perc_return = perc_return.cumsum()
    max_cum_perc_return = cum_perc_return.rolling(
        len(perc_return) + 1, min_periods=1
    ).max()
    return max_cum_perc_return - cum_perc_return


def _demeaned_remove_zeros(x: pd.Series) -> pd.Series:
    # BUG-002: work on a copy, never mutate the caller's series.
    x_nz = x.where(x != 0)
    return x_nz - x_nz.mean()


def quant_ratio_lower(x: pd.Series) -> float:
    """Lower-tail quantile ratio relative to a normal distribution.

    AFTS: ch1 · original: chapter1.calculate_quant_ratio_lower
    """
    x_dm = _demeaned_remove_zeros(x)
    raw_ratio = x_dm.quantile(QUANT_PERCENTILE_EXTREME) / x_dm.quantile(
        QUANT_PERCENTILE_STD
    )
    return raw_ratio / NORMAL_DISTR_RATIO


def quant_ratio_upper(x: pd.Series) -> float:
    """Upper-tail quantile ratio relative to a normal distribution.

    AFTS: ch1 · original: chapter1.calculate_quant_ratio_upper
    """
    x_dm = _demeaned_remove_zeros(x)
    raw_ratio = x_dm.quantile(1 - QUANT_PERCENTILE_EXTREME) / x_dm.quantile(
        1 - QUANT_PERCENTILE_STD
    )
    return raw_ratio / NORMAL_DISTR_RATIO
