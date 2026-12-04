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
# ### Exercise 1: count the rolls in the carry table
#
# Drop the rows without a contract first: comparing with a missing id gives a missing result, and the count falls short. Then compare each id with the one before and count the changes by the year of the row.

# %%
price_contract = carry["GAS_US"]["price_contract"].dropna()
changed = price_contract.diff().iloc[1:] != 0
rolls_by_year = pd.Series(1, index=price_contract.index[1:][changed.to_numpy()]).groupby(lambda d: d.year).sum()
gas_rolls = int(rolls_by_year.sum())
busiest_year = int(rolls_by_year.idxmax())
busiest_year_rolls = int(rolls_by_year.max())
print(gas_rolls, busiest_year, busiest_year_rolls)

# %%
_ids = carry["GAS_US"]["price_contract"].dropna().astype("int64")
_starts = _ids.index[1:][(_ids.to_numpy()[1:] != _ids.to_numpy()[:-1])]
_per_year = pd.Series(_starts.year).value_counts()
_checks.check_close(gas_rolls, len(_starts), "gas_rolls")
_checks.check_close(busiest_year, int(_per_year.idxmax()), "busiest_year")
_checks.check_close(busiest_year_rolls, int(_per_year.max()), "busiest_year_rolls")

# %% [markdown]
# ### Exercise 2: the gap on a roll row
#
# The gap is adjusted minus current; its step on a day is the difference with the row before. A roll can leave the gap unchanged, and a difference of two floats is zero only up to rounding, so compare with a tolerance.

# %%
gap = daily["GAS_US"]["adjusted"] - daily["GAS_US"]["current"]
steps = gap.diff().loc[roll_rows("GAS_US")]
biggest_step = float(steps.loc[steps.abs().idxmax()])
flat_rolls = int((steps.abs() <= 1e-9).sum())
print(biggest_step, flat_rolls)

# %%
_g = daily["GAS_US"]["adjusted"].to_numpy() - daily["GAS_US"]["current"].to_numpy()
_where = daily["GAS_US"].index.get_indexer(roll_rows("GAS_US"))
_steps = _g[_where] - _g[_where - 1]
_checks.check_close(biggest_step, _steps[np.abs(_steps).argmax()], "biggest_step")
_checks.check_close(flat_rolls, int(np.isclose(_steps, 0.0, atol=1e-9).sum()), "flat_rolls")

# %% [markdown]
# ### Exercise 3: where US10's two prices disagree
#
# Join the two tables on the dates both have. The carry price can be missing on a common date, which counts as "not agreeing". For the late stamp, compare the carry price on a date with the daily `current` of the row before.

# %%
both = daily["US10"][["current"]].join(carry["US10"]["price"].rename("carry price"), how="inner")
n_agree = int(((both["current"] - both["carry price"]).abs() <= 1e-9).sum())
n_late = int(((both["carry price"] - both["current"].shift(1)).abs() <= 1e-9).sum())
print(n_agree, n_late)

# %%
_d, _c = daily["US10"]["current"].to_numpy(), carry["US10"]["price"].reindex(daily["US10"].index).to_numpy()
_checks.check_close(n_agree, int(np.sum(np.abs(_d - _c) <= 1e-9)), "n_agree")
_checks.check_close(n_late, int(np.sum(np.abs(_d[:-1] - _c[1:]) <= 1e-9)), "n_late")
