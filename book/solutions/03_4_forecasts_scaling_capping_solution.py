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
# # 03.4 Forecasts: scaling and capping: solutions
#
# Worked answers to the exercises in `03_4_forecasts_scaling_capping`. Try them yourself
# first!

# %%
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.trend import ewmac, ewmac_forecast
from afts3.forecasts.scaling import EWMAC_SCALARS, cap
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro")
adjusted, current = prices["adjusted"], prices["current"]
vol = blended_vol(adjusted, current)
inputs = RuleInputs(adjusted, current, vol)

# %% [markdown]
# ## Exercise 1: the risk-adjusted EWMAC

# %%
risk_adjusted = ewmac(adjusted, 16, 64) / vol.daily_price_terms()
risk_adjusted.describe()

# %%
_checks.check_close(
    None if risk_adjusted is None else cap(risk_adjusted * EWMAC_SCALARS[16]),
    ewmac_forecast(inputs, 16),
    "risk_adjusted",
)

# %% [markdown]
# ## Exercise 2: estimate the forecast scalar
#
# About 5.05, compared with Carver's 4.1. (`mean` skips the missing first values.)

# %%
my_scalar = 10 / risk_adjusted.abs().mean()
my_scalar

# %%
_raw = ewmac(adjusted, 16, 64) / vol.daily_price_terms()
_checks.check_close(my_scalar, 10 / _raw.abs().mean(), "my_scalar")

# %% [markdown]
# ## Exercise 3: the forecast

# %%
my_forecast = (risk_adjusted * EWMAC_SCALARS[16]).clip(-20, 20)
my_forecast.tail()

# %%
_checks.check_close(my_forecast, ewmac_forecast(inputs, 16), "my_forecast")

# %% [markdown]
# ## Exercise 4: average size and capping
#
# The average absolute forecast is about 8.1 and the cap binds on about 2.4% of days.

# %%
forecast16 = ewmac_forecast(inputs, 16).dropna()

# %%
mean_abs_forecast = forecast16.abs().mean()
frac_capped = (forecast16.abs() >= 20).mean()
print(mean_abs_forecast, frac_capped)

# %%
_checks.check_close(mean_abs_forecast, forecast16.abs().mean(), "mean_abs_forecast")
_checks.check_close(frac_capped, (forecast16.abs() >= 20).mean(), "frac_capped")
