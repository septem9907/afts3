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
# # 01.1 Returns and performance statistics: solutions
#
# Worked answers to the exercises in `01_1_returns_and_statistics`. Try them yourself
# first!

# %%
from afts3.analytics.stats import Frequency, calculate_stats
from afts3.constants import ROOT_BDAYS_INYEAR
from afts3.data.parquet import ParquetRepository
from afts3.risk.volatility import percentage_returns

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro").dropna()
returns = percentage_returns(prices["adjusted"], prices["current"])

# %% [markdown]
# ## Exercise 1: annualised volatility
#
# The standard deviation of daily returns is about 1.2%; multiplying by
# $\sqrt{256} = 16$ gives about 19% a year.

# %%
annual_vol = returns.std() * ROOT_BDAYS_INYEAR
annual_vol

# %%
_checks.check_close(annual_vol, calculate_stats(returns)["ann_std"], "annual_vol")

# %% [markdown]
# ## Exercise 2: the monthly Sharpe ratio
#
# Sum the daily returns within each month, then annualise the mean with 12 and the
# standard deviation with $\sqrt{12}$. The answer, about 0.58, is higher than the daily
# Sharpe ratio (about 0.46) because monthly volatility is lower than 16 × daily volatility
# would suggest.

# %%
monthly_returns = returns.resample("ME").sum()
monthly_sharpe = (12 * monthly_returns.mean()) / (12**0.5 * monthly_returns.std())
monthly_sharpe

# %%
_checks.check_close(
    monthly_sharpe, calculate_stats(returns, Frequency.MONTH)["sharpe_ratio"],
    "monthly_sharpe",
)

# %% [markdown]
# ## Exercise 3: the maximum drawdown of monthly returns
#
# The running total is `cumsum()`, its best value so far is `cummax()` of that, and the
# drawdown is the gap. The largest gap is about 0.67 (March 2000 to February 2009).

# %%
running_total = monthly_returns.cumsum()
drawdown = running_total.cummax() - running_total
monthly_max_drawdown = drawdown.max()
monthly_max_drawdown

# %%
_checks.check_close(
    monthly_max_drawdown, calculate_stats(returns, Frequency.MONTH)["max_drawdown"],
    "monthly_max_drawdown",
)
