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
# # 01.2 Buy and hold a single contract: solutions
#
# Worked answers to the exercises in `01_2_buy_and_hold_one_contract`. Try them yourself
# first!

# %%
import pandas as pd

from afts3.analytics.returns import perc_returns
from afts3.analytics.stats import Frequency, calculate_stats
from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.risk.volatility import percentage_returns

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro").dropna()
adjusted, current = prices["adjusted"], prices["current"]
multiplier = repo.catalogue().get("SP500_micro").multiplier
fx = pd.Series(1.0, index=prices.index)
notional_capital = multiplier * current

# %% [markdown]
# ## Exercise 1: the notional capital on the last day
#
# 5 × 3,641.50 = \$18,207.50.

# %%
last_notional = multiplier * current.iloc[-1]
last_notional

# %%
_checks.check_close(
    last_notional,
    repo.catalogue().get("SP500_micro").multiplier * current.iloc[-1],
    "last_notional",
)

# %% [markdown]
# ## Exercise 2: recipe 1's daily returns
#
# One contract every day, capital equal to that day's notional value. `perc_returns`
# shifts the position by a day for us; the first day is `NaN` because there is no price
# change yet.

# %%
position = pd.Series(1, index=prices.index)
strategy1_returns = perc_returns(position, adjusted, fx, multiplier, notional_capital)
strategy1_returns.head()

# %%
_checks.check_close(
    strategy1_returns, run_recipe("1").outputs["perc_return"], "strategy1_returns"
)

# %% [markdown]
# ## Exercise 3: recipe 1's monthly Sharpe ratio
#
# About 0.31.

# %%
strategy1_sharpe = calculate_stats(strategy1_returns, Frequency.MONTH)["sharpe_ratio"]
strategy1_sharpe

# %%
_checks.check_close(
    strategy1_sharpe, run_recipe("1").stats["monthly"]["sharpe_ratio"],
    "strategy1_sharpe",
)

# %% [markdown]
# ## Exercise 4: the same, dividing by yesterday's notional
#
# With `capital = notional_capital.shift(1)` the multiplier cancels and the returns are
# exactly the percentage returns of notebook 01.1, $(a_t - a_{t-1}) / p_{t-1}$. The
# monthly Sharpe ratio is about 0.58, the same as in 01.1's Exercise 2. The annual mean
# rises from about 5.0% to about 8.7%, close to the 3.6 points the maths section
# predicted.

# %%
returns_yesterday = perc_returns(
    position, adjusted, fx, multiplier, notional_capital.shift(1)
)
stats_yesterday = calculate_stats(returns_yesterday, Frequency.MONTH)
sharpe_yesterday = stats_yesterday["sharpe_ratio"]
_helpers.show_stats(
    {
        "capital = today's notional": run_recipe("1").stats["monthly"],
        "capital = yesterday's notional": stats_yesterday,
    }
)

# %%
_checks.check_close(
    sharpe_yesterday,
    calculate_stats(percentage_returns(adjusted, current), Frequency.MONTH)[
        "sharpe_ratio"
    ],
    "sharpe_yesterday",
)
