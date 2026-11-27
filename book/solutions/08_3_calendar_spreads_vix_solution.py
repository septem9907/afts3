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
# # 08.3 Calendar spreads (VIX): solutions
#
# Worked answers to the exercises in `08_3_calendar_spreads_vix`. Try them yourself first!

# %%
from pathlib import Path

import numpy as np
import pandas as pd

import afts3
from afts3.backtest.synthetic import synthetic_carry, synthetic_prices
from afts3.chapters import CONFIG_DIR
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.carry import annualised_carry, contract_year_fraction
from afts3.risk.volatility import percentage_returns

repo = ParquetRepository()
config_spread = load_config(CONFIG_DIR / "ch30_calendar_vix_spread.yaml")
PAIRS12 = config_spread.synthetic["VIX12"].pairs
VIX_CODES = ["VIX_C1", "VIX_C2", "VIX_C3"]
prices = {c: repo.daily_prices(c) for c in VIX_CODES}
carry_tables = {c: repo.carry(c) for c in VIX_CODES}
vix12 = synthetic_prices({c: prices[c]["adjusted"] for c in VIX_CODES[:2]}, {c: prices[c]["current"] for c in VIX_CODES[:2]}, PAIRS12, code="VIX12")

# %% [markdown]
# ### Exercise 1: spot the unusable volatility estimate
#
# Use the VIX12 prices built above (`vix12["adjusted"]` and `vix12["current"]`). Compute **by hand** the percentage return of each day, the change in the adjusted price divided by the previous current price.
# Set:
#
# - `n_infinite`: the number of days on which that return is infinite;
# - `n_opposite`: the number of days on which the percentage return and the price change have **opposite signs**.

# %%
with np.errstate(divide="ignore"):
    by_hand_returns = vix12["adjusted"].diff() / vix12["current"].shift(1)
n_infinite = int(np.isinf(by_hand_returns).sum())
# the previous price is negative on these days (or the sign of the change is the opposite of the return's)
n_opposite = int((np.sign(by_hand_returns) * np.sign(vix12["adjusted"].diff()) < 0).sum())
print(n_infinite, n_opposite, "| previous price negative on", int((vix12["current"].shift(1) < 0).sum()), "days")

# %%
_lib_returns = percentage_returns(vix12["adjusted"], vix12["current"])
_lib_change = vix12["adjusted"].diff()
_checks.check_close(n_infinite, int(np.isinf(_lib_returns).sum()), "n_infinite")
_checks.check_close(n_opposite, int((np.sign(_lib_returns) * np.sign(_lib_change) < 0).sum()), "n_opposite")

# %% [markdown]
# ### Exercise 2: the carry of a calendar spread
#
# Use the carry tables of the first and second series on **2015-03-04** (printed below). Compute **by hand**:
#
# - `carry_c2_alone`: the annualised carry of `VIX_C2` alone (price minus carry, over the distance in years from its price contract to its carry contract);
# - `carry_vix12`: the annualised carry of the spread VIX12 ($-1\times$ the second series $+1\times$ the first), with the base's contract spacing (here every series has the same spacing, NOTE-028, so the base's is also C2's).
#
# The helper `contract_year_fraction` turns a contract id such as `20150300` into years.

# %%
STAMP = pd.Timestamp("2015-03-04")
print(pd.concat({c: carry_tables[c].loc[STAMP] for c in ["VIX_C1", "VIX_C2"]}, axis=1).to_string())
def spacing_years(code):
    row = carry_tables[code].loc[STAMP]
    return float(contract_year_fraction(pd.Series([row["carry_contract"]]))[0] - contract_year_fraction(pd.Series([row["price_contract"]]))[0])


row1, row2 = carry_tables["VIX_C1"].loc[STAMP], carry_tables["VIX_C2"].loc[STAMP]
carry_c2_alone = (row2["price"] - row2["carry"]) / spacing_years("VIX_C2")
# the spread: -1 x C2 + 1 x C1, raw gaps summed, one division by the base's (C2's) spacing
raw_gap = -1.0 * (row2["price"] - row2["carry"]) + 1.0 * (row1["price"] - row1["carry"])
carry_vix12 = raw_gap / spacing_years("VIX_C2")
print(carry_c2_alone, carry_vix12)

# %%
_lib_c2 = annualised_carry(carry_tables["VIX_C2"].loc[[STAMP]]).iloc[0]
_lib_spread = annualised_carry(synthetic_carry({c: carry_tables[c] for c in ["VIX_C1", "VIX_C2"]}, PAIRS12, vix12.index, code="VIX12").loc[[STAMP]]).iloc[0]
_checks.check_close(carry_c2_alone, _lib_c2, "carry_c2_alone")
_checks.check_close(carry_vix12, _lib_spread, "carry_vix12")

# %% [markdown]
# ### Exercise 3: count the days at or below zero
#
# Build, **by hand** (no library function), a calendar spread of the **second and third** series, $-1\times$ the third $+1\times$ the second (the base is the third), from the repository's back-adjusted and current prices. Set:
#
# - `n_dates`: the number of dates on which it has an adjusted price;
# - `n_current_le_zero`: the number of those dates on which the **current** price of the synthetic is at or below zero (the current price is the same sum, aligned onto the adjusted price's dates with the last known value).

# %%
adj23 = pd.concat({"c3": -1.0 * prices["VIX_C3"]["adjusted"], "c2": prices["VIX_C2"]["adjusted"]}, axis=1, sort=True).sum(axis=1, skipna=False).dropna()
cur23 = pd.concat({"c3": -1.0 * prices["VIX_C3"]["current"], "c2": prices["VIX_C2"]["current"]}, axis=1, sort=True).sum(axis=1, skipna=False).dropna()
cur23 = cur23.reindex(adj23.index.union(cur23.index)).ffill().loc[adj23.index]
n_dates = len(adj23)
n_current_le_zero = int((cur23 <= 0).sum())
print(n_dates, n_current_le_zero)

# %%
_pairs23 = [("VIX_C3", -1.0), ("VIX_C2", 1.0)]
_lib23 = synthetic_prices(
    {c: prices[c]["adjusted"] for c, _ in _pairs23}, {c: prices[c]["current"] for c, _ in _pairs23}, _pairs23, code="CAL23"
)
_checks.check_close(n_dates, len(_lib23), "n_dates")
_checks.check_close(n_current_le_zero, int((_lib23["current"] <= 0).sum()), "n_current_le_zero")

