"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Carry rule (chapter 10).
"""  # noqa: E501

import pandas as pd

from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.scaling import CARRY_SCALAR, cap
from afts3.risk.volatility import VolEstimate


def contract_year_fraction(contracts: pd.Series) -> pd.Series:
    """Convert YYYYMM00 contract ids to a fractional year.

    AFTS: ch10 · original: chapter10._total_year_frac_from_contract_series
    """
    x = contracts.astype("float64")
    return x // 10000 + (x % 10000 / 100) / 12


def annualised_carry(df_carry: pd.DataFrame) -> pd.Series:
    """Annualised carry (reversed if the price contract is later).

    AFTS: ch10 · original: chapter10.calculate_annualised_carry
    """
    raw = df_carry["price"] - df_carry["carry"]
    diff = contract_year_fraction(df_carry["carry_contract"]) - contract_year_fraction(
        df_carry["price_contract"]
    )
    return raw / diff


def vol_adjusted_carry(df_carry: pd.DataFrame, vol: VolEstimate) -> pd.Series:
    """Annualised carry over annualised price-terms vol, on the carry/price union.

    AFTS: ch10 · original: chapter10.calculate_vol_adjusted_carry
    """
    return annualised_carry(df_carry).ffill() / vol.annual_price_terms().ffill()


def smoothed_carry(df_carry: pd.DataFrame, vol: VolEstimate, span: int) -> pd.Series:
    """EWMA-smoothed vol-adjusted carry (BUG-004 fixed: span= not com).

    AFTS: ch10 · original: chapter10.calculate_smoothed_carry
    """
    return vol_adjusted_carry(df_carry, vol).ewm(span=span).mean()


@register("carry", needs=("carry",))
def carry_forecast(inputs: RuleInputs, span: int) -> pd.Series:
    """Scaled and capped carry forecast.

    AFTS: ch10 · original: chapter10.calculate_forecast_for_carry
    """
    if inputs.carry is None:
        raise ValueError("carry rule needs carry data")
    return cap(smoothed_carry(inputs.carry, inputs.vol, span) * CARRY_SCALAR)
