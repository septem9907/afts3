"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Position sizing and minimum capital (chapters 2, 3, 4 and 7).
"""  # noqa: E501

import numpy as np
import pandas as pd

from afts3.constants import ROOT_BDAYS_INYEAR
from afts3.risk.volatility import VolEstimate


def position_fixed_risk(
    capital: float,
    risk_target: float,
    current_price: pd.Series,
    fx: pd.Series,
    multiplier: float,
    ann_vol: float,
) -> pd.Series:
    """Contracts needed for a fixed annualised percentage vol.

    AFTS: ch2 · original: chapter2.calculate_position_series_given_fixed_risk
    """
    return capital * risk_target / (multiplier * current_price * fx * ann_vol)


def position_variable_risk(
    capital: float,
    risk_target: float,
    fx: pd.Series,
    multiplier: float,
    vol: VolEstimate,
) -> pd.Series:
    """Contracts needed given a time-varying vol estimate.

    NaN where the denominator is not positive (zero or negative vol).

    AFTS: ch3 · original: chapter3.calculate_position_series_given_variable_risk
    AFTS: new — NaN guard where the denominator is <= 0.
    """
    denominator = multiplier * fx * vol.daily_price_terms() * ROOT_BDAYS_INYEAR
    denominator = denominator.where(denominator > 0, np.nan)
    return capital * risk_target / denominator


def average_position(
    capital: float,
    risk_target: float,
    idm: float,
    weight: float,
    fx: pd.Series,
    multiplier: float,
    vol: VolEstimate,
) -> pd.Series:
    """Average position for an instrument within a portfolio.

    AFTS: ch4 · original:
    chapter4.calculate_position_series_given_variable_risk_for_dict
    """
    return position_variable_risk(
        capital * idm * weight, risk_target, fx, multiplier, vol
    )


def position_from_forecast(
    forecast: pd.Series, average_position: pd.Series
) -> pd.Series:
    """Scale the average position by the forecast (average |forecast| is 10).

    AFTS: ch7 · original: chapter7.calculate_position_with_trend_forecast_applied
    """
    return forecast * average_position / 10


def minimum_capital(
    multiplier: float,
    price: float,
    fx: float,
    ann_vol: float,
    risk_target: float,
    idm: float = 1.0,
    weight: float = 1.0,
    contracts: int = 4,
) -> float:
    """Minimum capital to hold ``contracts`` contracts of a sub-strategy.

    AFTS: ch2 · original: chapter2.calculate_minimum_capital, merged with
    chapter4.minimum_capital_for_sub_strategy (idm and weight default to 1).
    """
    return contracts * multiplier * price * fx * ann_vol / (risk_target * idm * weight)


def weight_per_contract(
    price: pd.Series | np.ndarray | float,
    fx: pd.Series | np.ndarray | float,
    multiplier: np.ndarray | float,
    capital: float,
) -> pd.Series | np.ndarray | float:
    """Share of capital one contract is worth: ``multiplier × price × fx / capital``.

    Takes and returns Series or floats (any mix gives a Series), or arrays with one
    entry per instrument. Negative for a negative price.

    AFTS: ch25 · original: chapter25objects_and_functions.weightPerContract
    (via notionalExposurePerContract)
    """
    return multiplier * price * fx / capital
