"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Hourly mean-reversion forecast, limit prices and trend overlay (chapters 26-27).

These are building blocks of an hourly strategy, not a daily pipeline rule, so
nothing here is registered with ``afts3.forecasts.registry``. Daily inputs (the
equilibrium and the volatility) count as known from the next midnight
(``known_next_day``, BUG-028): a daily row holds a price from later that day.
Nothing is rounded here.
"""  # noqa: E501

import numpy as np
import pandas as pd

from afts3.constants import AVG_ABS_FORECAST, FORECAST_CAP
from afts3.forecasts.scaling import cap
from afts3.risk.volatility import VolEstimate
from afts3.timeseries import align_to_index, known_next_day

MR_SCALAR = 9.3
EQUILIBRIUM_COM = 5.0


def equilibrium(
    adjusted_daily: pd.Series,
    hourly_index: pd.DatetimeIndex,
    com: float = EQUILIBRIUM_COM,
) -> pd.Series:
    """Exponentially weighted daily equilibrium price on the hourly index.

    Day *t*'s value (which uses a price from later that day) is first visible
    from midnight of *t* + 1 (BUG-028). ``com=5`` as in the original (BUG-006).
    A NaN daily row keeps the last known value (``align_to_index``).

    AFTS: ch26 · original: chapter26.calculate_equilibrium
    """
    daily = adjusted_daily.ewm(com=com).mean()
    return align_to_index(known_next_day(daily), hourly_index)


def price_vol(vol: VolEstimate, hourly_index: pd.DatetimeIndex) -> pd.Series:
    """Daily standard deviation in price terms on the hourly index.

    Day *t*'s value is first visible from midnight of *t* + 1 (BUG-028). A NaN
    daily row keeps the last known value (``align_to_index``).

    AFTS: ch26 · original: chapter26.calculate_sigma_p
    """
    return align_to_index(known_next_day(vol.daily_price_terms()), hourly_index)


def mr_forecast(
    price: pd.Series | float,
    equilibrium: pd.Series | float,
    price_vol: pd.Series | float,
    scalar: float = MR_SCALAR,
) -> pd.Series | float:
    """Uncapped mean-reversion forecast: (equilibrium - price) / vol * scalar.

    The caller passes a finite, positive ``price_vol``: zero divides
    (``ZeroDivisionError`` for Python floats, inf for numpy); the order functions
    of ``afts3.backtest.event.mean_reversion`` check before calling.

    AFTS: ch26 · original: chapter26.mr_forecast_unclipped
    """
    return (equilibrium - price) / price_vol * scalar


def mr_forecast_series(
    hourly_price: pd.Series,
    equilibrium: pd.Series,
    price_vol: pd.Series,
    scalar: float = MR_SCALAR,
) -> pd.Series:
    """Mean-reversion forecast over a series of hourly prices, capped at +-20.

    AFTS: ch26 · original: chapter26.generate_mr_forecast_series_for_instrument
    """
    return cap(mr_forecast(hourly_price, equilibrium, price_vol, scalar), FORECAST_CAP)


def optimal_position(forecast: float, average_position: float) -> float:
    """Position for a forecast, clipped to +-20, scaled by the average position.

    AFTS: ch26 · original: chapter26.optimal_position_given_unclipped_forecast
    """
    clipped = float(np.clip(forecast, -FORECAST_CAP, FORECAST_CAP))
    return clipped * average_position / AVG_ABS_FORECAST


def limit_price(
    contracts: int,
    equilibrium: float,
    price_vol: float,
    average_position: float,
    attenuation: float = 1.0,
    scalar: float = MR_SCALAR,
) -> float:
    """Price at which the unclipped optimal position equals ``contracts``.

    With ``attenuation`` (the chapter 27 overlay) the forecast is multiplied by
    it before sizing. Unrounded: the caller applies the tick size. The caller
    passes finite, positive ``price_vol``, ``average_position``, ``attenuation``
    and ``scalar``: a zero divides (``ZeroDivisionError`` for Python floats, inf
    for numpy); the order functions of ``afts3.backtest.event.mean_reversion``
    check before calling.

    AFTS: ch26 · original: chapter26.get_limit_price_given_resulting_position;
    ch27 · original: chapter27.get_limit_price_given_resulting_position_with_overlay
    """
    return equilibrium - (
        contracts
        * AVG_ABS_FORECAST
        * price_vol
        / (scalar * attenuation * average_position)
    )


def apply_overlays(forecast: float, trend_sign: float, attenuation: float) -> float:
    """Zero a forecast that disagrees with the trend sign, then attenuate it.

    A zero or NaN trend sign never agrees, so the result is 0. A disagreeing
    forecast returns 0 before the attenuation is applied.

    AFTS: ch27 · original: chapter27.required_orders_for_mr_system_with_overlays
    """
    if np.sign(forecast) != trend_sign:
        return 0.0
    return forecast * attenuation
