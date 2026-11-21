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
# # 00.2 Futures 101: solutions
#
# Worked answers to the exercises in `00_2_futures_101`. Try them yourself first!

# %%
from afts3.data.repository import ParquetRepository

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro")
catalogue = repo.catalogue()
sp500 = catalogue.get("SP500_micro")
multiplier = sp500.multiplier

# %% [markdown]
# ## Exercise 1: notional value
#
# Notional value = current price × multiplier. On 30 September 2022 the current price was
# 3,641.50 points, so one contract controlled 3,641.50 × 5 = \$18,207.50.

# %%
notional_last = prices["current"].iloc[-1] * multiplier
notional_last

# %%
_last_date = prices.index.max()
_checks.check_close(
    notional_last, prices.at[_last_date, "current"] * sp500.multiplier, "notional_last"
)

# %% [markdown]
# ## Exercise 2: P&L of holding one contract for a month
#
# Adjusted price on 31 August 2022: 3,976.25. On 30 September 2022: 3,641.50. The change
# is −334.75 points, times \$5 per point: a loss of \$1,673.75.

# %%
start, end = "2022-08-31", "2022-09-30"
pnl_adjusted = (prices.loc[end, "adjusted"] - prices.loc[start, "adjusted"]) * multiplier
pnl_adjusted

# %%
# Reference: add up the real day-by-day changes over September.
daily_pnl = prices["adjusted"].diff() * multiplier
_checks.check_close(
    pnl_adjusted, daily_pnl.loc["2022-09-01":"2022-09-30"].sum(), "pnl_adjusted"
)

# %% [markdown]
# ## Exercise 3: the same thing with the wrong series
#
# Current price on 31 August 2022 was 3,960.50 (the September contract); on 30 September it
# was 3,641.50 (the December contract). That gives −319 points, a "loss" of \$1,595.00.

# %%
pnl_current = (prices.loc[end, "current"] - prices.loc[start, "current"]) * multiplier
pnl_current

# %%
_checks.check_close(
    pnl_current,
    (prices["current"].iloc[-1] - prices.loc["2022-08-31", "current"]) * multiplier,
    "pnl_current",
)

# %% [markdown]
# The \$78.75 difference (15.75 points × \$5) is the price gap between the September and
# December contracts at the roll on 2 September. You never earned or lost it: rolling
# means selling one contract and buying the other, each at its own market price. The
# `adjusted` series has that gap removed, so only real price changes count.

# %%
print("difference:", pnl_adjusted - pnl_current, "USD")
