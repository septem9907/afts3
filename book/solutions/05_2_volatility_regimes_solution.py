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
# # 05.2 Volatility regimes: solutions
#
# Worked answers to the exercises in `05_2_volatility_regimes`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.regime import (
    expanding_quantile,
    normalised_vol,
    regime_multiplier,
    vol_attenuation,
)
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
CODES = ["SP500_micro", "GAS_US"]
prices = {code: repo.daily_prices(code) for code in CODES}
vols = {code: blended_vol(p["adjusted"], p["current"]) for code, p in prices.items()}
att = {code: vol_attenuation(vols[code].values) for code in CODES}
norm = {code: normalised_vol(vols[code].values) for code in CODES}

# %% [markdown]
# ## Exercise 1: a quantile by hand
#
# The earlier values are 5, 3, 8, 1, 9, 4. Strictly below 4: the 3 and the 1 (the earlier 4
# is a tie and does not count). Two values out of seven rows so far: 2/7.

# %%
toy = pd.Series([5.0, 3.0, 8.0, 1.0, 9.0, 4.0, 4.0])
toy_q_last = 2 / 7
toy_q_last

# %%
_checks.check_close(toy_q_last, float(expanding_quantile(toy).iloc[-1]), "toy_q_last")

# %% [markdown]
# ## Exercise 2: write the expanding quantile
#
# For row `i` count the strictly smaller values among the earlier rows `data[:i]` and divide
# by `i + 1`. A NaN compares as False, so a NaN row counts nothing and gets 0; earlier NaNs
# are never smaller than anything.

# %%
def my_quantile(values: pd.Series) -> pd.Series:
    data = values.to_numpy(dtype=float)
    results = []
    for i in range(len(data)):
        count_less = (data[:i] < data[i]).sum()
        results.append(count_less / (i + 1))
    return pd.Series(results, index=values.index)


# %%
_rng = np.random.default_rng(11)
_noisy = pd.Series(_rng.normal(size=300))
_noisy.iloc[_rng.choice(300, 15, replace=False)] = np.nan
_mine = [my_quantile(toy), my_quantile(_noisy)]
_checks.check_true(
    bool(
        np.allclose(np.asarray(_mine[0], dtype=float), expanding_quantile(toy))
        and np.allclose(np.asarray(_mine[1], dtype=float), expanding_quantile(_noisy))
    ),
    "my_quantile",
    "for row i: (data[:i] < data[i]).sum() / (i + 1); NaN rows count 0",
)

# %% [markdown]
# ## Exercise 3: is there look-ahead?
#
# The expanding quantile of row $t$ uses rows before $t$ only, so adding rows at the end
# cannot change the first seven values: `True`. A full-sample rank compares each value with
# *all* the rows, including the new ones, so the first seven change: `False`.

# %%
extended = pd.concat([toy, pd.Series(np.full(50, 0.5))], ignore_index=True)
expanding_unchanged = True
rank_unchanged = False

# %%
_exp_same = bool(
    np.allclose(expanding_quantile(extended).iloc[:7], expanding_quantile(toy))
)
_rank_same = bool(np.allclose(extended.rank(pct=True).iloc[:7], toy.rank(pct=True)))
_checks.check_true(
    expanding_unchanged == _exp_same,
    "expanding_unchanged",
    "the expanding quantile looks only at earlier rows",
)
_checks.check_true(
    rank_unchanged == _rank_same,
    "rank_unchanged",
    "a full-sample rank changes when rows are added after today",
)

# %% [markdown]
# ## Exercise 4: build the attenuation
#
# Normalise, take the quantile, map with $2 - 1.5q$ (missing becomes 1), smooth with an
# EWMA of span 10.

# %%
def my_attenuation(vol: pd.Series) -> pd.Series:
    quantile = my_quantile(normalised_vol(vol))
    multiplier = (2 - 1.5 * quantile).fillna(1.0)
    return multiplier.ewm(span=10).mean()


# %%
gas_vol = vols["GAS_US"].values
my_gas_att = my_attenuation(gas_vol)

# %%
_checks.check_true(
    bool(
        np.allclose(
            np.asarray(my_gas_att, dtype=float),
            vol_attenuation(gas_vol),
            equal_nan=True,
        )
    ),
    "my_gas_att",
    "quantile first, then 2 - 1.5 q, then the span-10 EWMA",
)

# %% [markdown]
# ## Exercise 5: a test of intent
#
# High vol should mean a small multiplier, so the correlation with normalised vol must be
# negative. This is the property that BUG-016's version fails.

# %%
intent_corr = float(att["SP500_micro"].corr(norm["SP500_micro"]))
intent_says_negative = True
intent_corr

# %%
_checks.check_close(
    intent_corr,
    float(att["SP500_micro"].corr(norm["SP500_micro"])),
    "intent_corr",
)
_checks.check_true(
    intent_says_negative is True,
    "intent_says_negative",
    "high vol should mean a smaller multiplier",
)
