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
# # 01.4 Estimating volatility that changes: solutions
#
# Worked answers to the exercises in `01_4_variable_volatility`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.constants import BUSINESS_DAYS_IN_YEAR, ROOT_BDAYS_INYEAR
from afts3.data.parquet import ParquetRepository
from afts3.risk.volatility import blended_vol, percentage_returns

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro").dropna()
adjusted, current = prices["adjusted"], prices["current"]
returns = percentage_returns(adjusted, current)

# %% [markdown]
# ## Exercise 1: alpha for span 32
#
# $\alpha = 2/33 \approx 0.0606$: each day the average moves about 6% of the way towards
# the new value.

# %%
my_alpha = 2 / (32 + 1)
my_alpha

# %%
_checks.check_close(
    my_alpha,
    pd.Series([0.0, 1.0]).ewm(span=32, adjust=False).mean().iloc[-1],
    "my_alpha",
)

# %% [markdown]
# ## Exercise 2: the half-life
#
# About 11.1 trading days.

# %%
half_life = np.log(0.5) / np.log(1 - my_alpha)
half_life

# %%
_alpha = pd.Series([0.0, 1.0]).ewm(span=32, adjust=False).mean().iloc[-1]
_checks.check_close(half_life, np.log(0.5) / np.log(1 - _alpha), "half_life")

# %% [markdown]
# ## Exercise 3: the EWMA volatility
#
# pandas' `ewm(span=32).std()` is the EWMA standard deviation of daily returns; multiply
# by 16 to annualise.

# %%
ewma_vol = returns.ewm(span=32).std() * ROOT_BDAYS_INYEAR
ewma_vol.tail()

# %%
_checks.check_close(
    ewma_vol, blended_vol(adjusted, current, long_run_weight=0.0).values, "ewma_vol"
)

# %% [markdown]
# ## Exercise 4: the blended volatility
#
# `rolling(2560, min_periods=1).mean()` averages the last ten years of EWMA volatility, or
# all the history available so far at the start of the data.

# %%
long_run = ewma_vol.rolling(10 * BUSINESS_DAYS_IN_YEAR, min_periods=1).mean()
my_blended_vol = 0.3 * long_run + 0.7 * ewma_vol
my_blended_vol.tail()

# %%
_checks.check_close(
    my_blended_vol, blended_vol(adjusted, current).values, "my_blended_vol"
)
