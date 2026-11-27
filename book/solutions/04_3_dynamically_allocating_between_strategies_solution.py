# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.6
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
# # 04.3 Dynamically allocating between strategies: solutions
#
# Worked answers to the exercises in `04_3_dynamically_allocating_between_strategies`.
# Try them yourself first!

# %%
import numpy as np

from afts3.chapters import run_recipe
from afts3.portfolio.allocation import allocation_weight

result16 = run_recipe("16")
trend = result16.outputs["perc_return_agg_trend"]
carry = result16.outputs["perc_return_agg_carry"]
weight = result16.outputs["allocation_weight"]
RISK_TARGET = 0.20
WINDOW = 256
date = trend.loc["2015"].index[-1]

# %% [markdown]
# ## Exercise 1: the weight on one day
#
# Take the last 256 days up to `date`, sum the daily gap between the legs and divide by the
# risk target (a value of 1 would mean trend beat carry by a whole risk target). Then
# $0.5 + RP/2$ forced into $[0, 1]$.

# %%
rp_end_2015 = (trend - carry).loc[:date].iloc[-WINDOW:].sum() / RISK_TARGET
clipped_weight_end_2015 = min(max(0.5 + rp_end_2015 / 2, 0.0), 1.0)
rp_end_2015, clipped_weight_end_2015

# %%
_rp_series = (trend - carry).rolling(WINDOW).sum() / RISK_TARGET
_checks.check_close(rp_end_2015, _rp_series.loc[date], "rp_end_2015")
_checks.check_close(
    clipped_weight_end_2015,
    np.clip(0.5 + _rp_series.loc[date] / 2, 0.0, 1.0),
    "clipped_weight_end_2015",
)

# %% [markdown]
# ## Exercise 2: the weight, without the lag
#
# Rolling sum, divide by the risk target, `0.5 + rp / 2`, clip to `[0, 1]`, then smooth with
# `ewm(span=30)`. Written `ewm(30)` it would be `com=30` (BUG-005).

# %%
_rp = (trend - carry).rolling(WINDOW).sum() / RISK_TARGET
my_weight_unlagged = (0.5 + _rp / 2).clip(lower=0, upper=1).ewm(span=30).mean()

# %%
_expected_unlagged = allocation_weight(trend, carry, RISK_TARGET, lag=0)
_checks.check_true(
    np.allclose(my_weight_unlagged.dropna(), _expected_unlagged.dropna(), rtol=1e-9),
    "my_weight_unlagged",
    "rolling(256).sum() / 0.2, then 0.5 + rp / 2, clip(lower=0, upper=1), ewm(span=30).mean()",
)

# %% [markdown]
# ## Exercise 3: lag it
#
# `shift(1)` moves each value one day later, so day $t$ uses the weight computed on day
# $t-1$ (BUG-020).

# %%
my_weight = my_weight_unlagged.shift(1)

# %%
_checks.check_true(
    np.allclose(my_weight.loc["2015"], weight.loc["2015"], rtol=1e-9),
    "my_weight",
    "use .shift(1) so that day t uses the weight known at the close of day t-1",
)

# %% [markdown]
# ## Exercise 4: the total weight of the two legs
#
# The total is $0.4 + 0.2\,w$: smallest (0.4) at $w = 0$, largest (0.6) at $w = 1$, so it can
# never reach 1 (NOTE-009).

# %%
smallest_total_at_w = 0.0
can_reach_one = False

# %%
_grid = np.linspace(0, 1, 101)
_totals = 0.6 * _grid + 0.4 * (1 - _grid)
_checks.check_close(smallest_total_at_w, _grid[_totals.argmin()], "smallest_total_at_w")
_checks.check_true(
    can_reach_one == bool((_totals >= 1).any()),
    "can_reach_one",
    "the total is 0.4 + 0.2 w: what are its smallest and largest values on [0, 1]?",
)

# %% [markdown]
# ## Exercise 5: the allocated returns

# %%
my_allocated = trend * 0.6 * my_weight + carry * 0.4 * (1 - my_weight)

# %%
_checks.check_true(
    np.allclose(
        my_allocated.dropna(),
        result16.outputs["perc_return_allocated"].dropna(),
        rtol=1e-9,
    ),
    "my_allocated",
    "trend * 0.6 * weight + carry * 0.4 * (1 - weight)",
)
