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
# # 01.3 Risk targeting with a fixed volatility: solutions
#
# Worked answers to the exercises in `01_3_fixed_risk_targeting`. Try them yourself
# first!

# %%
import pandas as pd

from afts3.chapters import run_recipe
from afts3.constants import ROOT_BDAYS_INYEAR
from afts3.data.parquet import ParquetRepository
from afts3.risk.sizing import position_fixed_risk
from afts3.risk.volatility import fixed_vol, percentage_returns

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro").dropna()
adjusted, current = prices["adjusted"], prices["current"]
multiplier = repo.catalogue().get("SP500_micro").multiplier
fx = pd.Series(1.0, index=prices.index)

capital = 100_000
risk_target = 0.2
returns = percentage_returns(adjusted, current)

# %% [markdown]
# ## Exercise 1: the 30-day volatility
#
# About 23.4% a year (the last 30 trading days, mid-August to September 2022, were
# turbulent).

# %%
sigma = returns.tail(30).std() * ROOT_BDAYS_INYEAR
sigma

# %%
_checks.check_close(sigma, fixed_vol(adjusted, current), "sigma")

# %% [markdown]
# ## Exercise 2: the position on the last day
#
# 100,000 × 0.2 / (5 × 3,641.50 × 1 × 0.234) ≈ 4.69 contracts.

# %%
last_position = capital * risk_target / (multiplier * current.iloc[-1] * 1.0 * sigma)
last_position

# %%
_checks.check_close(
    last_position,
    position_fixed_risk(
        capital, risk_target, current, fx, multiplier, fixed_vol(adjusted, current)
    ).iloc[-1],
    "last_position",
)

# %% [markdown]
# ## Exercise 3: the leverage on the last day
#
# 4.69 contracts × \$18,207.50 per contract ÷ \$100,000 ≈ 0.85, which is exactly
# $\tau/\sigma = 0.2 / 0.234$.

# %%
last_leverage = last_position * multiplier * current.iloc[-1] / capital
print(last_leverage, risk_target / sigma)

# %%
_last_n = position_fixed_risk(
    capital, risk_target, current, fx, multiplier, fixed_vol(adjusted, current)
).iloc[-1]
_checks.check_close(
    last_leverage, _last_n * multiplier * current.iloc[-1] / capital, "last_leverage"
)

# %% [markdown]
# ## Exercise 4: predict the realised volatility
#
# The strategy's return is exactly $\tau/\sigma$ times the instrument's percentage return
# (the position is sized with today's price and used for tomorrow's return, which is the
# same price that divides tomorrow's percentage return). So its volatility is
# $0.2 / 0.234 \times 19.1\% \approx 16.3\%$.

# %%
predicted_vol = risk_target / sigma * returns.std() * ROOT_BDAYS_INYEAR
predicted_vol

# %%
_checks.check_close(
    predicted_vol, run_recipe("2").stats["daily"]["ann_std"], "predicted_vol"
)
