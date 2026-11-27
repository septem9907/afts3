# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.6
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
import sys

sys.path.insert(0, "..")

# %%
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 05.3 Spot trend: solutions
#
# Worked answers to the exercises in `05_3_spot_trend`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.carry import annualised_carry
from afts3.forecasts.rules.prices import SECONDS_IN_YEAR, spot_trend, synthetic_spot
from afts3.forecasts.rules.trend import ewmac, ewmac_forecast
from afts3.forecasts.scaling import EWMAC_SCALARS, cap
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
CODES = ["SP500_micro", "GAS_US"]
prices = {code: repo.daily_prices(code) for code in CODES}
carry = {code: repo.carry(code) for code in CODES}
vols = {code: blended_vol(p["adjusted"], p["current"]) for code, p in prices.items()}
inputs = {
    code: RuleInputs(p["adjusted"], p["current"], vols[code], carry[code])
    for code, p in prices.items()
}
spot = {code: synthetic_spot(prices[code]["adjusted"], carry[code]) for code in CODES}

toy_dates = pd.to_datetime(["2020-01-01", "2020-07-01"])
toy_carry = pd.DataFrame(
    {
        "price": [100.0, 104.0],
        "carry": [99.0, 102.0],
        "price_contract": [20200600, 20200600],
        "carry_contract": [20201200, 20201200],
    },
    index=toy_dates,
)
toy_adjusted = pd.Series([100.0, 104.0], index=toy_dates)

# %% [markdown]
# ## Exercise 1: years elapsed
#
# Subtracting two timestamps gives a `Timedelta`; `.total_seconds()` converts it.

# %%
d0, d1 = toy_dates
years_elapsed = (d1 - d0).total_seconds() / SECONDS_IN_YEAR
years_elapsed

# %%
_checks.check_close(years_elapsed, 182 / 365.25, "years_elapsed")

# %% [markdown]
# ## Exercise 2: the toy synthetic spot by hand
#
# Carry earned over the period is `years_elapsed * 4`; subtract it from the adjusted
# price of the second date.

# %%
toy_spot_second = float(toy_adjusted.iloc[1] - years_elapsed * 4.0)
toy_spot_second

# %%
_checks.check_close(
    toy_spot_second,
    float(synthetic_spot(toy_adjusted, toy_carry).iloc[1]),
    "toy_spot_second",
)

# %% [markdown]
# ## Exercise 3: write `my_synthetic_spot`
#
# Annualised carry, years between neighbouring rows (the first is 0), carry per period,
# running total, subtract. Pandas aligns the subtraction on dates, so the result lives on
# the union of the price and carry dates and is NaN where either is missing.

# %%
def my_synthetic_spot(adjusted_price: pd.Series, carry_table: pd.DataFrame) -> pd.Series:
    ann_carry = annualised_carry(carry_table)
    seconds = ann_carry.index.to_series().diff().dt.total_seconds()
    years = (seconds / SECONDS_IN_YEAR).fillna(0.0)
    cumulated_carry = (years * ann_carry).cumsum()
    return adjusted_price - cumulated_carry


# %%
_mine_toy = my_synthetic_spot(toy_adjusted, toy_carry)
_mine_gas = my_synthetic_spot(prices["GAS_US"]["adjusted"], carry["GAS_US"])
_checks.check_true(
    bool(
        np.allclose(
            np.asarray(_mine_toy, dtype=float),
            synthetic_spot(toy_adjusted, toy_carry),
            equal_nan=True,
        )
        and _mine_gas.index.equals(spot["GAS_US"].index)
        and np.allclose(
            np.asarray(_mine_gas, dtype=float), spot["GAS_US"], equal_nan=True
        )
    ),
    "my_synthetic_spot",
    "years = diff of the carry index in seconds / SECONDS_IN_YEAR, first = 0; "
    "spot = adjusted - (years * ann_carry).cumsum()",
)

# %% [markdown]
# ## Exercise 4: the spot-trend forecast
#
# The same recipe as the plain EWMAC forecast, with the synthetic spot as the price. The
# volatility is the real instrument's.

# %%
my_spot_forecast = cap(
    ewmac(spot["GAS_US"], 64, 4 * 64)
    / vols["GAS_US"].daily_price_terms()
    * EWMAC_SCALARS[64]
)
my_spot_forecast.dropna().tail(3)

# %%
_checks.check_true(
    bool(
        np.allclose(
            np.asarray(my_spot_forecast, dtype=float),
            spot_trend(inputs["GAS_US"], 64),
            equal_nan=True,
        )
    ),
    "my_spot_forecast",
    "the vol is the real instrument's vol; only the price series changes",
)

# %% [markdown]
# ## Exercise 5: how different is it from plain EWMAC?

# %%
_spot64 = spot_trend(inputs["GAS_US"], 64)
_plain64 = ewmac_forecast(inputs["GAS_US"], 64)
corr_gas = float(_spot64.corr(_plain64))
size_ratio = float(_spot64.abs().mean() / _plain64.abs().mean())
corr_gas, size_ratio

# %%
_checks.check_true(
    0.5 < corr_gas < 1.0,
    "corr_gas",
    "a correlation lies between -1 and 1; these forecasts share most of their signal",
)
_checks.check_true(
    0.3 < size_ratio < 1.5,
    "size_ratio",
    "a ratio of two mean absolute forecasts, both on the same scale",
)
