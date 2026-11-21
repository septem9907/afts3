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
# # 00.4 Honest expectations: solutions
#
# Worked answers to the exercises in `00_4_honest_expectations`. Try them yourself first!

# %%
import numpy as np

from afts3.constants import BUSINESS_DAYS_IN_YEAR, ROOT_BDAYS_INYEAR
from afts3.data.repository import ParquetRepository

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro")
returns = (prices["adjusted"].diff() / prices["current"].shift(1)).dropna()
instrument_vol = returns.std() * ROOT_BDAYS_INYEAR

# %% [markdown]
# ## Exercise 1: the volatility of a leveraged account
#
# Multiplying every daily return by 3 multiplies their standard deviation by 3:
# 3 × 19.1% ≈ 57.2% a year. An account like that would typically be up or down more than
# half its value in a year.

# %%
account_vol = 3 * instrument_vol
account_vol

# %%
# Reference: measure it directly from the leveraged daily returns.
_checks.check_close(account_vol, (3 * returns).std() * ROOT_BDAYS_INYEAR, "account_vol")

# %% [markdown]
# ## Exercise 2: from yearly to daily
#
# $\sqrt{256} = 16$, so 20% a year is 0.20 / 16 = 1.25% on a typical day.

# %%
daily_vol = 0.20 / np.sqrt(BUSINESS_DAYS_IN_YEAR)
daily_vol

# %%
_checks.check_close(daily_vol, np.sqrt(0.20**2 / BUSINESS_DAYS_IN_YEAR), "daily_vol")

# %% [markdown]
# ## Exercise 3: the cost of a habit
#
# 52 round trips are 104 trades. At \$0.875 per trade that is \$91 a year, or 0.91% of a
# \$10,000 account.

# %%
sp500 = repo.catalogue().get("SP500_micro")
capital = 10_000
yearly_cost_fraction = 52 * 2 * sp500.cost_per_contract / capital
yearly_cost_fraction

# %%
_checks.check_close(
    yearly_cost_fraction, 52 * 2 * sp500.cost_per_contract / capital, "yearly_cost_fraction"
)
