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
# # 08.2 Triplets: solutions
#
# Worked answers to the exercises in `08_2_triplets`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.backtest.engine import prepare_inputs
from afts3.backtest.synthetic import synthetic_prices
from afts3.chapters import CONFIG_DIR
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository

repo = ParquetRepository()
catalogue = repo.catalogue()
config29 = load_config(CONFIG_DIR / "ch29_triplet_bonds.yaml")
CODE = "US5_US2_US10"
PAIRS = config29.synthetic[CODE].pairs
CODES = [c for c, _ in PAIRS]
RATIOS = dict(PAIRS)
M_BASE = catalogue.get(CODES[0]).multiplier
prices = {c: repo.daily_prices(c) for c in CODES}
adjusted = pd.concat({c: prices[c]["adjusted"] for c in CODES}, axis=1, sort=True)
by_hand = (adjusted * pd.Series(RATIOS)).sum(axis=1, skipna=False).dropna()
changes = adjusted.loc[by_hand.index].diff()
changes["triplet"] = by_hand.diff()
changes = changes.dropna()
inputs29 = prepare_inputs(config29, repo)[CODE]

# %% [markdown]
# ### Exercise 1: build a different triplet
#
# Build, **by hand** (no library function), a triplet from the repository's back-adjusted prices with US5 as the base and the ratios $-1$ (US5), $2$ (US2) and $0.5$ (US10). Set:
#
# - `n_dates`: the number of dates on which it has a price;
# - `price_on_day`: its price on 2015-06-30.

# %%
EX1_RATIOS = {"US5": -1.0, "US2": 2.0, "US10": 0.5}
frame1 = pd.concat({c: prices[c]["adjusted"] for c in EX1_RATIOS}, axis=1, sort=True)
triplet1 = (frame1 * pd.Series(EX1_RATIOS)).sum(axis=1, skipna=False).dropna()
n_dates = len(triplet1)
price_on_day = triplet1.loc["2015-06-30"]
print(n_dates, price_on_day)

# %%
_lib1 = synthetic_prices(
    {c: prices[c]["adjusted"] for c in EX1_RATIOS},
    {c: prices[c]["current"] for c in EX1_RATIOS},
    list(EX1_RATIOS.items()),
    code="exercise",
)["adjusted"]
_checks.check_close(n_dates, len(_lib1), "n_dates")
_checks.check_close(price_on_day, _lib1.loc["2015-06-30"], "price_on_day")

# %% [markdown]
# ### Exercise 2: the ratio of US10 and the triplet's volatility
#
# Keep $-1$ for US5 and $1.5$ for US2 and let the ratio of US10 take the values $0, 0.05, 0.10,\dots,1.00$. For each, compute the standard deviation of the triplet's daily change over the triplet's dates (the `changes` table above).
# Set:
#
# - `best_ratio`: the ratio on that grid with the **lowest** standard deviation;
# - `lowest_std`: that standard deviation.
#
# (A ratio of zero is not a valid synthetic in the package, but by hand it is just the pair.)

# %%
ratio_grid = np.round(np.arange(0.0, 1.0001, 0.05), 2)
stds = {r: (-changes["US5"] + 1.5 * changes["US2"] + r * changes["US10"]).std() for r in ratio_grid}
best_ratio = min(stds, key=stds.get)
lowest_std = stds[best_ratio]
print(best_ratio, lowest_std)

# %%
# an independent route: the least-squares slope of -(rest of the triplet) on US10's change is the ratio that minimises the variance
_rest = -changes["US5"] + 1.5 * changes["US2"]
_r_star = float(np.polyfit(changes["US10"], -_rest, 1)[0])
_nearest = float(np.round(_r_star / 0.05) * 0.05)
_checks.check_true(None if best_ratio is None else abs(best_ratio - _nearest) < 1e-9, "best_ratio", "compute the daily-change std for each ratio and look for the minimum")
_checks.check_close(lowest_std, (_rest + _nearest * changes["US10"]).std(), "lowest_std")

# %% [markdown]
# ### Exercise 3: contracts per leg at the average position
#
# On 2010-03-04 the triplet's blended volatility (annualised, in price points) and the FX rate are given below. Capital, risk target, IDM and weight come from the config. Set:
#
# - `average_synthetic`: the average position in synthetic contracts;
# - `us2_contracts`: the number of US2 contracts that position holds.

# %%
STAMP = pd.Timestamp("2010-03-04")
vol_on_day = float(inputs29.vol.values.loc[STAMP])
fx_on_day = float(inputs29.fx.loc[STAMP])
print("annualised price-difference vol:", round(vol_on_day, 4), "| FX:", fx_on_day, "| multiplier of the synthetic:", inputs29.multiplier)
print("capital", config29.capital, "| risk target", config29.risk_target, "| IDM", config29.idm, "| weight", config29.instruments[CODE].weight)
# N = capital x risk target x IDM x weight / (multiplier x FX x annual price vol); US2 holds 1.5 x 1000 / 2000 contracts per synthetic contract
average_synthetic = (
    config29.capital * config29.risk_target * config29.idm * config29.instruments[CODE].weight
    / (inputs29.multiplier * fx_on_day * vol_on_day)
)
us2_contracts = average_synthetic * 1.5 * M_BASE / catalogue.get("US2").multiplier
print(average_synthetic, us2_contracts)

# %%
_n_us2 = RATIOS["US2"] * M_BASE / catalogue.get("US2").multiplier
_checks.check_close(average_synthetic, inputs29.average_position.loc[STAMP], "average_synthetic")
_checks.check_close(us2_contracts, inputs29.average_position.loc[STAMP] * _n_us2, "us2_contracts")
