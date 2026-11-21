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
# # 00.1 How to use this book: solutions
#
# Worked answers to the exercises in `00_1_how_to_use_this_book`. Try them yourself
# first!

# %%
import pandas as pd

dates = pd.date_range("2024-01-01", periods=5, freq="B")
prices = pd.Series([100.0, 102.0, 101.0, 105.0, 107.0], index=dates, name="price")

# %% [markdown]
# ## Exercise 1: daily price changes
#
# `prices.shift(1)` lines up yesterday's price with today's date, so subtracting it from
# `prices` gives today minus yesterday. The first value is `NaN` (no yesterday), exactly as
# with `.diff()`.

# %%
changes = prices - prices.shift(1)
changes

# %%
_checks.check_close(changes, prices.diff(), "changes")

# %% [markdown]
# ## Exercise 2: an exponentially weighted average by hand
#
# With $\alpha = 0.5$ each step is "halfway between today's price and yesterday's
# average":
#
# | day | price $p_t$ | average $m_t$ |
# |---|---|---|
# | 1 | 100 | 100 |
# | 2 | 102 | 0.5 × 102 + 0.5 × 100 = 101 |
# | 3 | 101 | 0.5 × 101 + 0.5 × 101 = 101 |
# | 4 | 105 | 0.5 × 105 + 0.5 × 101 = 103 |
# | 5 | 107 | 0.5 × 107 + 0.5 × 103 = 105 |

# %%
alpha = 2 / (3 + 1)
m = prices.iloc[0]
for p in prices.iloc[1:]:
    m = alpha * p + (1 - alpha) * m
ewm_last = m
ewm_last

# %%
_checks.check_close(ewm_last, prices.ewm(span=3, adjust=False).mean().iloc[-1], "ewm_last")
