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
# # 03.1 Trend filter: long only: solutions
#
# Worked answers to the exercises in `03_1_trend_filter_long_only`. Try them yourself
# first!

# %%
from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.trend import ewmac, trend_filter_position

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro").dropna()
adjusted = prices["adjusted"]

# %% [markdown]
# ## Exercise 1: the EWMAC

# %%
my_ewmac = (
    adjusted.ewm(span=16, min_periods=2).mean()
    - adjusted.ewm(span=64, min_periods=2).mean()
)
my_ewmac.tail()

# %%
_checks.check_close(my_ewmac, ewmac(adjusted, 16, 64), "my_ewmac")

# %% [markdown]
# ## Exercise 2: how often is the filter long?
#
# 7,159 of the 10,188 days (about 70%). The first day's EWMAC is `NaN` and counts as
# neither positive nor negative.

# %%
days_long = int((my_ewmac > 0).sum())
days_long

# %%
_checks.check_close(days_long, int((ewmac(adjusted) > 0).sum()), "days_long")

# %% [markdown]
# ## Exercise 3: the long-only position
#
# `where` keeps the average position wherever the condition is true. Using
# `my_ewmac >= 0` as the condition would wrongly zero the `NaN` day; the filter only zeroes
# days that are known to be bearish, so the condition is "not negative".

# %%
result5 = run_recipe("5")
average = result5.outputs["average_position__sp500"].reindex(adjusted.index)

# %%
my_filtered = average.where(~(my_ewmac < 0), 0)
my_filtered.tail()

# %%
_checks.check_close(
    my_filtered,
    trend_filter_position(adjusted, average, long_short=False),
    "my_filtered",
)

# %% [markdown]
# ## Exercise 4: the bond market
#
# About 0.63.

# %%
us10_adjusted = repo.daily_prices("US10")["adjusted"]
us10_frac_long = float((ewmac(us10_adjusted) > 0).mean())
us10_frac_long

# %%
_checks.check_close(
    us10_frac_long, float((ewmac(us10_adjusted) > 0).mean()), "us10_frac_long"
)
