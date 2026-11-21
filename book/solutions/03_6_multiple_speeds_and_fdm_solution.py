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
# # 03.6 Multiple trend speeds and the FDM: solutions
#
# Worked answers to the exercises in `03_6_multiple_speeds_and_fdm`. Try them yourself
# first!

# %%
import numpy as np
import pandas as pd

from afts3.data.parquet import ParquetRepository
from afts3.forecasts.combine import combine_forecasts
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.trend import ewmac_forecast
from afts3.forecasts.scaling import get_fdm
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
SPEEDS = [16, 32, 64]


def speed_forecasts(code: str) -> pd.DataFrame:
    """Capped EWMAC forecasts of one instrument, one column per fast span."""
    prices = repo.daily_prices(code)
    vol = blended_vol(prices["adjusted"], prices["current"])
    inputs = RuleInputs(prices["adjusted"], prices["current"], vol)
    return pd.DataFrame({n: ewmac_forecast(inputs, n) for n in SPEEDS})


forecasts = speed_forecasts("SP500_micro")
_w = np.full(3, 1 / 3)

# %% [markdown]
# ## Exercise 1: how correlated are fast and slow?
#
# About 0.63.

# %%
corr_16_64 = forecasts[16].corr(forecasts[64])
corr_16_64

# %%
_checks.check_close(corr_16_64, forecasts.corr().loc[16, 64], "corr_16_64")

# %% [markdown]
# ## Exercise 2: the FDM for SP500_micro
#
# About 1.074.

# %%
rho = forecasts.corr().to_numpy()
w = np.ones(3) / 3
fdm_sp500 = 1 / np.sqrt(w @ rho @ w)
fdm_sp500

# %%
_rho = forecasts.corr().to_numpy()
_checks.check_close(fdm_sp500, 1 / np.sqrt(_w @ _rho @ _w), "fdm_sp500")

# %% [markdown]
# ## Exercise 3: pooling two instruments
#
# About 1.080, essentially the table value 1.08.

# %%
us10_forecasts = speed_forecasts("US10")

# %%
pooled_rho = pd.concat([forecasts, us10_forecasts]).corr().to_numpy()
fdm_pooled = 1 / np.sqrt(w @ pooled_rho @ w)
fdm_pooled

# %%
_pooled = pd.concat([forecasts, us10_forecasts]).corr().to_numpy()
_checks.check_close(fdm_pooled, 1 / np.sqrt(_w @ _pooled @ _w), "fdm_pooled")

# %% [markdown]
# ## Exercise 4: the combined forecast

# %%
my_combined = (forecasts.mean(axis=1) * get_fdm(3, "trend")).clip(-20, 20)
my_combined.tail()

# %%
_checks.check_close(
    my_combined,
    combine_forecasts([forecasts[n] for n in SPEEDS], None, get_fdm(3, "trend")),
    "my_combined",
)
