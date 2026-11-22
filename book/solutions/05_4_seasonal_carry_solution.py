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
# # 05.4 Seasonal carry, and look-ahead bias: solutions
#
# Worked answers to the exercises in `05_4_seasonal_carry`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.chapters import run_recipe
from afts3.forecasts.rules.carry import (
    average_seasonal,
    seasonal_component_on_index,
    seasonally_adjusted_carry,
    shifted_average_seasonal,
)

result15 = run_recipe("15")
vac = result15.outputs["vol_adjusted_carry"]
seasonal = result15.outputs["average_seasonal"]
shifted = result15.outputs["shifted_average_seasonal"]
causal = seasonally_adjusted_carry(vac, 4, lookahead=False)
n_years = vac.index.year.nunique()
vac_edited = vac.copy()
vac_edited.loc["2021"] *= 2

# %% [markdown]
# ## Exercise 1: the shift
#
# The shift is `int(365.25 / 4)` days (91). `np.roll` moves values forward and wraps the
# end of the year round to the start, so the value on day d is the seasonal 91 days earlier.

# %%
my_shifted = np.roll(seasonal.to_numpy(), int(365.25 / 4))

# %%
_checks.check_true(
    bool(np.allclose(my_shifted, shifted_average_seasonal(seasonal, 4))),
    "my_shifted",
    "the shift is int(365.25 / rolls_per_year) places",
)

# %% [markdown]
# ## Exercise 2: how much do the years weigh?
#
# Each year back multiplies the weight by 1 - alpha = 5/6, so across `n_years` years the
# newest weighs (6/5) to the power `n_years - 1` times the oldest.

# %%
alpha = 1 / (1 + 5)
newest_over_oldest = (1 - alpha) ** -(n_years - 1)
newest_over_oldest

# %%
_ones = np.eye(n_years)
_oldest = float(pd.Series(_ones[0]).ewm(com=5).mean().iloc[-1])
_newest = float(pd.Series(_ones[-1]).ewm(com=5).mean().iloc[-1])
_checks.check_close(newest_over_oldest, _newest / _oldest, "newest_over_oldest")

# %% [markdown]
# ## Exercise 3: a causal seasonal for one year
#
# History strictly before 2019, its seasonal and shifted seasonal, then the adjustment on the
# dates of 2019.

# %%
target = vac.loc["2019"]
history = vac[vac.index < pd.Timestamp(2019, 1, 1)]
seasonal_2019 = average_seasonal(history)
shifted_2019 = shifted_average_seasonal(seasonal_2019, 4)
adj_2019 = (
    target
    - seasonal_component_on_index(seasonal_2019, target.index)
    + seasonal_component_on_index(shifted_2019, target.index)
)

# %%
_checks.check_close(
    np.asarray(adj_2019, dtype=float), causal.loc["2019"].to_numpy(), "adj_2019"
)

# %% [markdown]
# ## Exercise 4: your own look-ahead test
#
# The causal 2019 values use only data before 2019, so editing 2021 cannot move them. The
# whole-sample seasonal does use 2021.

# %%
y2019 = slice("2019-01-01", "2019-12-31")
changes = {}
for flag in (False, True):
    before = seasonally_adjusted_carry(vac, 4, lookahead=flag).loc[y2019]
    after = seasonally_adjusted_carry(vac_edited, 4, lookahead=flag).loc[y2019]
    changes[flag] = float((after - before).abs().max())
change_causal, change_lookahead = changes[False], changes[True]
print(change_causal, change_lookahead)

# %%
_checks.check_true(
    bool(change_causal == 0.0 and 0.01 < change_lookahead < 1.0),
    "change_causal and change_lookahead",
    "one of the two values is known from how each estimate is built; the other is a number to compute",
)
