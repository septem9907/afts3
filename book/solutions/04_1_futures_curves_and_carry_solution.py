# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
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
# # 04.1 Futures curves and carry: solutions
#
# Worked answers to the exercises in `04_1_futures_curves_and_carry`. Try them yourself
# first!

# %%
import pandas as pd

from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.carry import (
    annualised_carry,
    carry_forecast,
    contract_year_fraction,
    vol_adjusted_carry,
)
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
gas_carry = repo.carry("GAS_US")
gas_prices = repo.daily_prices("GAS_US")
gas_vol = blended_vol(gas_prices["adjusted"], gas_prices["current"])
gas_ann_carry = annualised_carry(gas_carry)
gas_vol_adj = vol_adjusted_carry(gas_carry, gas_vol)
DATE = "2022-01-03"

# %% [markdown]
# ## Exercise 1: a year fraction
#
# $2022 + 11/12 \approx 2022.9167$.

# %%
x = 20221100
year_fraction_nov22 = x // 10000 + (x % 10000 / 100) / 12
year_fraction_nov22

# %%
_checks.check_close(
    year_fraction_nov22,
    contract_year_fraction(pd.Series([20221100])).iloc[0],
    "year_fraction_nov22",
)

# %% [markdown]
# ## Exercise 2: annualised carry for gas, by hand
#
# On 3 January 2022 the strategy holds March 2022 at $P = 3.670$; the carry contract is
# the nearer February 2022 at $C = 3.816$. So
#
# $$\frac{3.670 - 3.816}{(2022 + 2/12) - (2022 + 3/12)} = \frac{-0.146}{-1/12}
#   = 1.752$$
#
# dollars per year. It is **positive**: the later (March) contract is cheaper than
# February, so the curve is in **backwardation**, as gas often is in mid-winter (see the
# monthly bar chart in the notebook).

# %%
row = gas_carry.loc[DATE]
y_price = 2022 + 3 / 12
y_carry = 2022 + 2 / 12
gas_ann_carry_jan22 = (row["price"] - row["carry"]) / (y_carry - y_price)
gas_ann_carry_jan22

# %%
_checks.check_close(gas_ann_carry_jan22, gas_ann_carry.loc[DATE], "gas_ann_carry_jan22")

# %% [markdown]
# ## Exercise 3: vol-adjusted carry
#
# The annual volatility in price points was about 2.14 that day, so the vol-adjusted carry
# is about $1.752 / 2.14 \approx 0.82$: carry alone would have paid about 0.8 standard
# deviations a year if the curve had kept its shape.

# %%
gas_vol_adj_jan22 = gas_ann_carry_jan22 / gas_vol.annual_price_terms().loc[DATE]
gas_vol_adj_jan22

# %%
_checks.check_close(gas_vol_adj_jan22, gas_vol_adj.loc[DATE], "gas_vol_adj_jan22")

# %% [markdown]
# ## Exercise 4: what span does `ewm(20)` really use?
#
# $2/(s+1) = 1/(1+c)$ gives $s + 1 = 2(1 + c)$, so $s = 2c + 1 = 41$.

# %%
equivalent_span = 2 * 20 + 1
equivalent_span

# %%
_alpha_com20 = 1 / (1 + 20)
_checks.check_close(equivalent_span, 2 / _alpha_com20 - 1, "equivalent_span")

# %% [markdown]
# ## Exercise 5: the span-20 carry forecast

# %%
my_carry_forecast = (gas_vol_adj.ewm(span=20).mean() * 30).clip(-20, 20)
my_carry_forecast.tail()

# %%
gas_inputs = RuleInputs(
    gas_prices["adjusted"], gas_prices["current"], gas_vol, carry=gas_carry
)
_checks.check_close(
    my_carry_forecast, carry_forecast(gas_inputs, 20), "my_carry_forecast"
)
