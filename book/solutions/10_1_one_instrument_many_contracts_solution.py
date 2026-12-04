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
# # 10.1 One instrument, many contracts: solutions
#
# Worked answers to the exercises in `10_1_one_instrument_many_contracts`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.data.parquet import ParquetRepository

repo = ParquetRepository()
CODES = ["SP500_micro", "US10", "GAS_US"]
daily = {code: repo.daily_prices(code) for code in CODES}
carry = {code: repo.carry(code) for code in CODES}


def roll_rows(code: str) -> pd.DatetimeIndex:
    """Daily rows of `code` whose price contract differs from the previous daily row's."""
    contract = carry[code]["price_contract"].reindex(daily[code].index).dropna()
    changed = contract.diff().iloc[1:] != 0
    return contract.index[1:][changed.to_numpy()]


# %% [markdown]
# ### Exercise 1: rolls in the carry table, in a sub-period
#
# Drop the rows without a contract first: comparing with a missing id gives a missing result, and rolls just after a gap are lost. Compare each id with the one before, keep the roll dates in the window, and look them up in the daily table's index.

# %%
price_contract = carry["GAS_US"]["price_contract"].dropna()
changed = price_contract.diff().iloc[1:] != 0
roll_dates = price_contract.index[1:][changed.to_numpy()]
window = roll_dates[(roll_dates >= "2014-01-01") & (roll_dates <= "2022-12-31")]
rolls_2014_on = len(window)
rolls_carry_only = int((~window.isin(daily["GAS_US"].index)).sum())
print(rolls_2014_on, rolls_carry_only)

# %%
# a hidden reference by another route: a roll is the first appearance of a contract id (ids never come back)
_ids = carry["GAS_US"]["price_contract"].dropna().astype("int64")
_first = _ids.groupby(_ids).head(1).iloc[1:].loc["2014-01-01":"2022-12-31"]
_checks.check_close(rolls_2014_on, len(_first), "rolls_2014_on")
_checks.check_close(rolls_carry_only, int((~_first.index.isin(daily["GAS_US"].index)).sum()), "rolls_carry_only")
_checks.check_true(
    None if rolls_2014_on is None or rolls_carry_only is None else 0 <= rolls_carry_only <= rolls_2014_on,
    "rolls_carry_only is a part of rolls_2014_on",
    "the second count is a subset of the first",
)

# %% [markdown]
# ### Exercise 2: the steps of the gap on roll rows
#
# The gap is adjusted minus current; its step is the difference with the row before. A difference of two floats is zero only up to rounding, so "real" steps are those above the tolerance; the smallest real step is the one of smallest absolute size among them.

# %%
gap = daily["GAS_US"]["adjusted"] - daily["GAS_US"]["current"]
steps = gap.diff().loc[roll_rows("GAS_US")]
real = steps[steps.abs() > 1e-9]
smallest_step = float(real.loc[real.abs().idxmin()])
small_steps = int((real.abs() < 0.15).sum())
print(smallest_step, small_steps)

# %%
# hidden reference by another route: the step is the change of adjusted minus the change of current
_dsteps = (daily["GAS_US"]["adjusted"].diff() - daily["GAS_US"]["current"].diff()).loc[roll_rows("GAS_US")]
_real = _dsteps[_dsteps.abs() > 1e-9]
_checks.check_close(smallest_step, _real.loc[_real.abs().idxmin()], "smallest_step")
_checks.check_close(small_steps, int((_real.abs() < 0.15).sum()), "small_steps")

# %% [markdown]
# ### Exercise 3: where US10's two prices disagree, from 2010
#
# Join on the dates both tables have, keep 2010 on, and drop the dates where the carry price is missing before comparing (a missing price is not a disagreement). For the late stamp, compare the carry price on a date with the daily `current` of the row before, taken in the daily table.

# %%
both = daily["US10"][["current"]].join(carry["US10"]["price"].rename("carry price"), how="inner").loc["2010-01-01":]
present = both.dropna()
n_disagree_2010 = int(((present["current"] - present["carry price"]).abs() > 1e-9).sum())
previous_current = daily["US10"]["current"].shift(1).reindex(both.index)
n_late_2010 = int(((both["carry price"] - previous_current).abs() <= 1e-9).sum())
print(n_disagree_2010, n_late_2010)

# %%
# hidden reference by another route: align the carry price on the daily dates and compare as arrays
_daily_us = daily["US10"]["current"]
_carry_us = carry["US10"]["price"].reindex(_daily_us.index)
_from = np.asarray(_daily_us.index >= pd.Timestamp("2010-01-01"))
_d, _c = _daily_us.to_numpy(), _carry_us.to_numpy()
_present = _from & ~np.isnan(_c) & ~np.isnan(_d)
_checks.check_close(n_disagree_2010, int(np.sum(np.abs(_d - _c)[_present] > 1e-9)), "n_disagree_2010")
_late = _from.copy()
_late[0] = False
_late[1:] &= np.abs(_d[:-1] - _c[1:]) <= 1e-9
_checks.check_close(n_late_2010, int(_late.sum()), "n_late_2010")
