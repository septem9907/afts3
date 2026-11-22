"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Volatility estimates (chapters 2 and 3).
"""  # noqa: E501

from dataclasses import dataclass

import pandas as pd

from afts3.constants import BUSINESS_DAYS_IN_YEAR, ROOT_BDAYS_INYEAR


@dataclass(frozen=True, eq=False)
class VolEstimate:
    """A volatility series with the metadata needed to convert its units."""

    values: pd.Series
    current_price: pd.Series
    use_perc_returns: bool
    annualised: bool

    def daily_price_terms(self) -> pd.Series:
        """Daily standard deviation in price terms.

        AFTS: ch3 · original: chapter3.standardDeviation.daily_risk_price_terms
        """
        stdev = self.values
        if self.annualised:
            stdev = stdev / ROOT_BDAYS_INYEAR
        if self.use_perc_returns:
            stdev = stdev * self.current_price
        return stdev

    def annual_price_terms(self) -> pd.Series:
        """Annualised standard deviation in price terms.

        AFTS: ch3 · original: chapter3.standardDeviation.annual_risk_price_terms
        """
        stdev = self.values
        if not self.annualised:
            stdev = stdev * ROOT_BDAYS_INYEAR
        if self.use_perc_returns:
            stdev = stdev * self.current_price
        return stdev


def daily_returns(adjusted_price: pd.Series) -> pd.Series:
    """Daily price changes of the adjusted price.

    AFTS: ch3 · original: chapter3.calculate_daily_returns
    """
    return adjusted_price.diff()


def percentage_returns(
    adjusted_price: pd.Series, current_price: pd.Series
) -> pd.Series:
    """Daily price changes as a fraction of the previous current price.

    AFTS: ch3 · original: chapter3.calculate_percentage_returns
    """
    return daily_returns(adjusted_price) / current_price.shift(1)


def fixed_vol(
    adjusted_price: pd.Series, current_price: pd.Series, lookback: int = 30
) -> float:
    """Annualised std of the last ``lookback`` percentage returns.

    AFTS: ch2 · original:
    chapter2.calculate_standard_deviation_for_risk_targeting
    """
    returns = percentage_returns(adjusted_price, current_price)
    return float(returns.tail(lookback).std() * ROOT_BDAYS_INYEAR)


def blended_vol(
    adjusted_price: pd.Series,
    current_price: pd.Series,
    *,
    use_perc_returns: bool = True,
    annualise: bool = True,
    span: int = 32,
    long_run_years: int = 10,
    long_run_weight: float = 0.3,
) -> VolEstimate:
    """EWMA volatility blended with its long-run average.

    AFTS: ch3 · original:
    chapter3.calculate_variable_standard_deviation_for_risk_targeting
    """
    if use_perc_returns:
        returns = percentage_returns(adjusted_price, current_price)
    else:
        returns = daily_returns(adjusted_price)

    ewma = returns.ewm(span=span).std()
    if annualise:
        ewma = ewma * ROOT_BDAYS_INYEAR

    long_run = ewma.rolling(
        BUSINESS_DAYS_IN_YEAR * long_run_years, min_periods=1
    ).mean()
    blended = long_run_weight * long_run + (1 - long_run_weight) * ewma
    return VolEstimate(blended, current_price, use_perc_returns, annualise)
