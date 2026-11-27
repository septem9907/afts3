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
# # 01.5 Position sizing, minimum capital and turnover: solutions
#
# Worked answers to the exercises in `01_5_position_sizing_and_minimum_capital`. Try them
# yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.chapters import run_recipe
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.risk.sizing import minimum_capital, position_variable_risk
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
catalogue = repo.catalogue()
capital = 100_000
risk_target = 0.2

sp = repo.daily_prices("SP500_micro").dropna()
sp_multiplier = catalogue.get("SP500_micro").multiplier
sp_fx = pd.Series(1.0, index=sp.index)
sp_vol = blended_vol(sp["adjusted"], sp["current"])
sp_position = position_variable_risk(capital, risk_target, sp_fx, sp_multiplier, sp_vol)

# %% [markdown]
# ## Exercise 1: the risk you actually get after rounding
#
# The ideal position is about 5.49 contracts; rounded, 5. Five contracts carry
# 5 × 5 × 3,641.50 × 0.200 ≈ \$18,200 of yearly dollar risk, about 18.2% of capital instead
# of the 20% target.

# %%
sp_price = sp["current"].iloc[-1]
sp_sigma = sp_vol.values.iloc[-1]
rounded = np.round(sp_position.iloc[-1])
rounded_risk = rounded * sp_multiplier * sp_price * 1.0 * sp_sigma / capital
print(f"ideal {sp_position.iloc[-1]:.2f}, rounded {rounded:.0f}, risk {rounded_risk:.1%}")

# %%
_n = position_variable_risk(capital, risk_target, sp_fx, sp_multiplier, sp_vol).iloc[-1]
_checks.check_close(
    rounded_risk,
    np.round(_n) * sp_multiplier * sp["current"].iloc[-1] * sp_vol.values.iloc[-1]
    / capital,
    "rounded_risk",
)

# %% [markdown]
# ## Exercise 2: minimum capital for `SP500_micro`
#
# 4 × 5 × 3,641.50 × 1 × 0.200 / 0.2 ≈ \$72,900. (This is also recipe 3's
# `minimum_capital`.)

# %%
sp_min_capital = 4 * sp_multiplier * sp_price * 1.0 * sp_sigma / risk_target
sp_min_capital

# %%
_checks.check_close(
    sp_min_capital,
    minimum_capital(
        sp_multiplier, sp["current"].iloc[-1], 1.0, sp_vol.values.iloc[-1], risk_target
    ),
    "sp_min_capital",
)

# %% [markdown]
# ## Exercise 3: minimum capital for `US10`
#
# 4 × 1,000 × 112.48 × 1 × 0.083 / 0.2 ≈ \$187,000: two and a half times the S&P 500
# micro's, because one bond contract carries about \$9,300 of yearly dollar risk against
# about \$3,600 for one micro S&P 500 contract.

# %%
us10 = repo.daily_prices("US10").dropna()
us10_multiplier = catalogue.get("US10").multiplier
us10_sigma = blended_vol(us10["adjusted"], us10["current"]).values.iloc[-1]
us10_min_capital = (
    4 * us10_multiplier * us10["current"].iloc[-1] * 1.0 * us10_sigma / risk_target
)
us10_min_capital

# %%
_us10 = repo.daily_prices("US10").dropna()
_checks.check_close(
    us10_min_capital,
    minimum_capital(
        catalogue.get("US10").multiplier,
        _us10["current"].iloc[-1],
        1.0,
        blended_vol(_us10["adjusted"], _us10["current"]).values.iloc[-1],
        risk_target,
    ),
    "us10_min_capital",
)

# %% [markdown]
# ## Exercise 4: turnover of recipe 3
#
# Divide each day's absolute trade by the previous day's position, average, and scale to
# a year. About 5.7.

# %%
daily_trade_fraction = sp_position.diff().abs() / sp_position.shift(1)
sp_turnover = daily_trade_fraction.mean() * BUSINESS_DAYS_IN_YEAR
sp_turnover

# %%
_checks.check_close(
    sp_turnover, run_recipe("3").stats["extra"]["turnover"], "sp_turnover"
)
