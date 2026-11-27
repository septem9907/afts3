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
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 05.5 Normalised and asset-class trend
#
# ## Where this comes from
#
# Every trend rule so far looked at one instrument's own price, in its own units: index
# points, dollars per unit of gas, bond points. Chapters 17 and 18 change the price the
# trend rule looks at.
#
# - **Chapter 17, normalised trend.** Convert each daily price change into units of that
#   instrument's own daily volatility and add them up. The result, the **normalised price**,
#   is a price series in comparable units for every instrument. The rule is
#   `normalised_trend` (**recipe 17**, S&P 500 and gas).
# - **Chapter 18, asset-class trend.** Average the normalised price changes of all the
#   instruments in the same **asset class** (equities with equities, bonds with bonds) to
#   make an **asset class price**, and run the trend rule on that. The rule is
#   `asset_class_trend` (**recipe 18**, two equity indices and two bonds).
#
# | | |
# |---|---|
# | AFTS chapters | 17 (normalised trend) and 18 (asset class trend) |
# | Original files | `legacy/afts_original/chapter17.py` (`calculate_normalised_price`), `chapter18.py` (`get_normalised_price_for_asset_class`), with the EWMAC rule from `chapter11.py` |
# | `afts3` modules | `afts3.forecasts.rules.prices` (`normalised_price`, `asset_class_price`, `normalised_trend`, `asset_class_trend`), `afts3.backtest.engine` |
# | Recipe ids | `17` (`examples/configs/ch17_normalised_trend.yaml`), `18` (`ch18_asset_class_trend.yaml`) |
# | Bug-log entries | [BUG-021](../docs/bug-log.md) (**open**: forecast size depends on the price level), [NOTE-011](../docs/bug-log.md) (positions on unpriced dates) |
#
# What the original does, read from the code: it builds the normalised price (or asset class
# price), feeds it to chapter 11's EWMAC function *unchanged* (speeds 16, 32 and 64, equal
# weights), and sizes, buffers and costs positions as before. The last words, "unchanged",
# are where the trouble starts, and most of this notebook is about it.

# %% [markdown]
# ## Why this matters
#
# The idea is sensible: comparing or averaging prices across markets only makes sense if
# they are in common units, and a trend in a whole asset class might be a steadier signal than
# a trend in one contract. The *implementation* in the original has a property that is easy to
# miss: the size of its forecasts depends on how big an instrument's price is. We will measure
# that. It is an **open** question in the bug log (BUG-021): the intended fix is not evidenced,
# so we describe what happens and do not claim to know the cure. It is also a good lesson
# in checking that a signal has the **scale** it is supposed to have before looking at any
# profit.

# %% [markdown]
# ## Learning objectives
#
# - Build the **normalised price** step by step and check it against `normalised_price`.
# - Build an **asset class price** from members' normalised prices and explain how it treats
#   missing dates.
# - Compute the average size of a forecast and the share of days it sits at the ±20 cap, and
#   explain why that exposes the scale problem of BUG-021.
# - Run recipes 17 and 18 and compare them with plain EWMAC on the same instruments.
# - Say what NOTE-011 means.
#
# ## Prerequisites
#
# - Notebooks 03.4 (forecast scaling and capping; the scalars target an average absolute forecast
#   of 10) and 03.6 (speeds), 01.4 (volatility estimates).

# %% [markdown]
# ## Intuition first
#
# ### Prices in different units
#
# A gas future, an S&P 500 future and a bond future are quoted in very different units
# (the last adjusted price column of the table further down shows how different) and
# cannot be compared by looking at their price levels. What *can* be compared is "how
# many daily standard deviations did it move today?". Take the daily change in the
# adjusted price, divide by the daily price volatility (in price points, 01.4), and you get
# a unit-free move: a typical day is about 1, a big day is 3. Add those moves up through time
# and you have a **normalised price**: the price series you would see if every instrument were
# quoted in units of its own volatility.
#
# We load all five instruments in the data set and look at two of them.

# %%
import dataclasses

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.backtest.engine import build_universe, prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.prices import (
    asset_class_price,
    asset_class_trend,
    normalised_price,
    normalised_trend,
)
from afts3.forecasts.rules.trend import ewmac, ewmac_forecast
from afts3.forecasts.scaling import EWMAC_SCALARS
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
CODES = ["SP500_micro", "EUROSTX", "US10", "US2", "GAS_US"]
prices = {code: repo.daily_prices(code) for code in CODES}
vols = {code: blended_vol(p["adjusted"], p["current"]) for code, p in prices.items()}
inputs = {
    code: RuleInputs(p["adjusted"], p["current"], vols[code]) for code, p in prices.items()
}
norm = {code: normalised_price(prices[code]["adjusted"], vols[code]) for code in CODES}

fig, axes = plt.subplots(1, 2, figsize=(11, 4))
for ax, code in zip(axes, ["SP500_micro", "GAS_US"], strict=True):
    ax.plot(prices[code]["adjusted"], label="adjusted price (left)")
    ax.set_title(code)
    ax.set_ylabel("price units")
    twin = ax.twinx()
    twin.plot(norm[code], color="tab:orange", label="normalised price (right)")
    twin.set_ylabel("units of 100 x daily vol")
    twin.grid(False)
fig.tight_layout()
plt.show()

# %% [markdown]
# The shapes are alike (the normalised price is a re-weighted running total of the same
# daily changes) but the right-hand axis is a different world. We will come back to the
# size of those axis numbers: they are the root of BUG-021.

# %% [markdown]
# ## The maths, explained
#
# ### The normalised price
#
# Let $A_t$ be the adjusted price and $\sigma_t$ the **daily price volatility** (the daily
# standard deviation of price changes, in price points, `vol.daily_price_terms()`).
#
# $$ r_t = 100 \times \frac{A_t - A_{t-1}}{\sigma_t}, \qquad N_t = \sum_{s \le t} r_s , $$
#
# with any missing $r_t$ set to 0 before the running total. In words: $r_t$ is today's price
# change measured in daily volatilities (times 100, a constant the code applies; the code
# does not say why, but it makes a one-volatility move equal 100 units rather than 1). $N_t$
# is the running total, the **normalised price**. The `fillna(0)` means a day without a
# usable return (the very first day, or a day where the volatility is not yet available) adds
# nothing, instead of poisoning the whole running total with a missing value.
#
# Step by step on real data, checked against `normalised_price`:

# %%
code = "SP500_micro"
adj, vol = prices[code]["adjusted"], vols[code]
daily_vol = vol.daily_price_terms()
r = 100 * adj.diff() / daily_vol
my_norm = r.fillna(0.0).cumsum()
print("same as the library:", bool(np.allclose(my_norm, norm[code])))
print("first price date:", adj.index[0].date(), "| first date with a return value:", r.first_valid_index().date())
pd.DataFrame(
    {"adjusted": adj, "daily price vol": daily_vol, "return in vols x100": r, "normalised": my_norm}
).iloc[[0, 1, 2, 500, 5000]].round(3)

# %% [markdown]
# On the first rows the return is NaN (no previous price, or no volatility yet) and the
# normalised price stays at 0; once returns exist it moves. Note that the volatility divides
# *the same day's* change: in `blended_vol` (01.4), $\sigma_t$ comes from an exponentially
# weighted standard deviation of returns **that includes day $t$'s own return**, so a big move
# on day $t$ also raises the $\sigma_t$ it is divided by.
#
# ### The asset class price
#
# For a class with members $m = 1 \dots M$, each with normalised price $N^{(m)}$:
#
# 1. put all the $N^{(m)}$ side by side on the **union** of their dates and forward-fill
#    (a member missing on a day keeps its last value);
# 2. take each member's daily change (a difference);
# 3. average the changes across members, skipping missing ones: $\bar r_t$;
# 4. add them up: $C_t = \sum_{s\le t} \bar r_s$.
#
# The class **includes the instrument itself**. Two edge cases matter, and a toy example
# shows both. Member A trades every day; member B starts later and misses one day.

# %%
days = pd.to_datetime(
    ["2020-01-01", "2020-01-02", "2020-01-03", "2020-01-04", "2020-01-05", "2020-01-06"]
)
toy_a = pd.Series([0.0, 1.0, 2.0, 3.0, 4.0, 5.0], index=days)
toy_b = pd.Series([10.0, 13.0, 18.0], index=days[[2, 3, 5]])  # starts on day 3, no day-5 row
side_by_side = pd.concat([toy_a, toy_b], axis=1, keys=["A", "B"], sort=True).ffill()
changes = side_by_side.diff()
pd.DataFrame(
    {
        "A": side_by_side["A"],
        "B (forward-filled)": side_by_side["B"],
        "A change": changes["A"],
        "B change": changes["B"],
        "mean change": changes.mean(axis=1),
        "class price": asset_class_price({"A": toy_a, "B": toy_b}),
    }
)

# %% [markdown]
# Read the columns for B:
#
# - **Before B's first row**, B is NaN, so its change is NaN and the mean skips it: the class
#   is just A. On B's *first* row (day 3), B's change is also NaN (there is no previous B), so
#   its jump from "nothing" to 10 is not counted.
# - **A day with no row for B** (day 5) is forward-filled, so B's change is exactly 0 and *is
#   counted* in the mean: the class change on that day is pulled towards 0 by the missing day,
#   rather than ignoring B. The move is delayed, not lost: on day 6 B's change is the whole
#   two-day change (18 minus 13), so it reaches the class price one day late.
#
# In short: rows *before* a member exists are skipped; rows *missing in the middle* count as
# no change on that day, and the member's next row carries the whole change. The first value of the class price is NaN (the first day has no change).
#
# ### The trend forecast on these prices
#
# In both strategies the forecast is then the familiar chain (03.4), but applied to the new
# price $P$ ($N_t$ or $C_t$) instead of the adjusted price:
#
# $$ F = \text{cap}\left( \text{scalar} \times \frac{\text{EWMA}_\text{fast}(P) - \text{EWMA}_\text{slow}(P)}{\sigma_t} \right) , $$
#
# with slow span four times the fast span and $\sigma_t$ the instrument's daily price
# volatility. For a *raw* adjusted price this is right: the numerator is in price points, the
# denominator in price points per day, so the ratio is a pure number (a trend measured in
# daily volatilities) and the scalar maps it to an average absolute value of 10. But here $P$
# is not in price points. It is in "100 daily volatilities" and the denominator is still in
# price points. Let us measure what that does.

# %% [markdown]
# ## BUG-021: the size of the forecast depends on the price
#
# A forecast that is *meant* to have an average absolute value of 10 (03.4) should look the
# same for every instrument. We compute, for each instrument and for the three speeds the
# recipes use, the **mean absolute forecast before the cap** for plain EWMAC (adjusted price),
# for the normalised price, and, for the four recipe-18 instruments, the asset class price.
# Then the share of days that the capped normalised forecast sits at the ±20 cap.

# %%
SPEEDS = (16, 32, 64)
config18 = load_config(CONFIG_DIR / "ch18_asset_class_trend.yaml")
universe = build_universe(config18, prepare_inputs(config18, repo))
print("asset classes (from the instrument catalogue):", universe.asset_classes)
class_prices = {
    code: asset_class_price(
        {
            peer: normalised_price(
                universe.members[peer].adjusted_price, universe.members[peer].vol
            )
            for peer in universe.peers(code)
        }
    )
    for code in universe.asset_classes
}


def uncapped(price: pd.Series, vol_estimate, fast_span: int) -> pd.Series:
    """EWMAC of ``price`` over daily price vol, times the scalar, before any cap."""
    return (
        ewmac(price, fast_span, 4 * fast_span)
        / vol_estimate.daily_price_terms()
        * EWMAC_SCALARS[fast_span]
    )


def mean_abs(price: pd.Series, code: str) -> float:
    """Mean |uncapped forecast|, averaged over the three speeds."""
    return float(np.mean([uncapped(price, vols[code], s).abs().mean() for s in SPEEDS]))


rows = {}
for code in CODES:
    median_vol = float(vols[code].daily_price_terms().median())
    plain = mean_abs(prices[code]["adjusted"], code)
    normalised = mean_abs(norm[code], code)
    rows[code] = {
        "last adjusted price": float(prices[code]["adjusted"].iloc[-1]),
        "median daily price vol": median_vol,
        "plain EWMAC": plain,
        "normalised": normalised,
        "asset class": mean_abs(class_prices[code], code) if code in class_prices else np.nan,
        "normalised / plain": normalised / plain,
        "100 / median daily vol": 100 / median_vol,
    }
scale_table = pd.DataFrame(rows).T
print("mean absolute forecast before the cap (average of speeds 16, 32 and 64):")
scale_table.round(2)

# %% [markdown]
# The book's scalars are meant to give an average absolute forecast of about 10 for a plain
# EWMAC forecast (compare the plain column: it is of that order for every instrument, though
# not exactly 10). The normalised and asset class columns do not: for some instruments they are
# larger by factors of tens, hundreds or thousands.
#
# Why? Suppose the volatility were constant. Then $N_t = (100/\sigma)\,A_t + \text{const}$,
# and the EWMAC of $N$ is $(100/\sigma)$ times the EWMAC of $A$. The forecast then divides by
# $\sigma$ *again*, so it comes out about $100/\sigma$ times the plain forecast. The last two
# columns of the table put that back-of-envelope multiple next to the measured one. They are
# of the same order of magnitude (volatility is not constant, so they are not equal): the
# forecast size follows $100/\sigma$, the reciprocal of the instrument's daily volatility in
# *price points*. For an instrument whose price points are small (gas, short bonds) that is
# a very large number; for one whose price points are big (an index) it is smaller.
#
# What does a forecast thousands of times too big do after the cap at ±20?

# %%
cap_rows = {}
for code in CODES:
    f_norm = normalised_trend(inputs[code], 64).dropna()
    f_plain = ewmac_forecast(inputs[code], 64).dropna()
    cap_rows[code] = {
        "plain EWMAC 64: share of days at the cap": float((f_plain.abs() >= 20).mean()),
        "normalised 64: share of days at the cap": float((f_norm.abs() >= 20).mean()),
    }
for code in universe.asset_classes:
    f_class = asset_class_trend(dataclasses.replace(universe.members[code], universe=universe, code=code), 64).dropna()
    cap_rows[code]["asset class 64: share of days at the cap"] = float((f_class.abs() >= 20).mean())
pd.DataFrame(cap_rows).T.round(3)

# %% [markdown]
# For the instruments whose multiple was large, the forecast sits at the cap most of the days.
# A forecast pinned at +20 or −20 is not a *strength* any more: it is only a sign, long or short
# at the maximum size. The idea of a forecast that fades as a trend weakens (03.4) is lost.
#
# Look at what it does to the instrument over time as well:

# %%
code = "US10"
f64 = normalised_trend(inputs[code], 64)
fig, ax = plt.subplots()
ax.plot(f64.loc["2015":"2018"], label="capped normalised-trend forecast (span 64)")
ax.plot(ewmac_forecast(inputs[code], 64).loc["2015":"2018"], label="plain EWMAC forecast (span 64)")
ax.axhline(0, color="grey", linewidth=0.8)
ax.set_title("US10: the same span, two prices")
ax.legend()
plt.show()

# %% [markdown]
# ### What the bug log says, and what it does not
#
# BUG-021 records exactly this: EWMAC of the normalised price is divided by the
# price-point volatility, so the forecast size depends on the price level. The entry also
# says that the intended normaliser is **not evidenced**. The normalised price *already* has
# volatility removed, so one might expect the divisor to be dropped or replaced by something
# that does not depend on the price level, but neither the code nor the bug log shows what the
# author meant, and the book text has not been checked against it. `afts3` therefore keeps the
# original behaviour (so recipes 17 and 18 reproduce the original's numbers) and does not
# offer a fix. **Treat the backtests of recipes 17 and 18 as a demonstration of the
# construction, not as evidence about normalised or class trend as such**: for the large-multiple
# instruments they are close to a sign-only trend rule.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: one normalised return
#
# For S&P 500 on 2020-03-16 (a very volatile day), compute `norm_return`: 100 times the change
# in the adjusted price from the previous trading day, divided by that day's daily price
# volatility. `adj` and `daily_vol` are defined above.

# %%
day = pd.Timestamp("2020-03-16")
norm_return = None  # TODO: 100 * (adjusted price change on `day`) / daily vol on `day`

# %%
_checks.check_close(norm_return, float(norm["SP500_micro"].diff().loc[day]), "norm_return")

# %% [markdown]
# ### Exercise 2: the class price of two instruments
#
# Write `my_class_price(norm_a, norm_b)` for two normalised prices: put them side by side
# (`pd.concat(..., axis=1, sort=True)`), forward-fill, take daily differences, average across
# the two columns (pandas skips missing values in a mean) and add up. Then apply it to the two
# bonds, US2 and US10.

# %%
def my_class_price(norm_a: pd.Series, norm_b: pd.Series) -> pd.Series:
    # TODO: concat on the union of dates -> ffill -> diff -> mean across columns -> cumsum
    return None


# %%
my_bond_price = my_class_price(norm["US10"], norm["US2"])
_checks.check_true(
    None
    if my_bond_price is None
    else bool(
        np.allclose(
            np.asarray(my_bond_price, dtype=float),
            class_prices["US10"].reindex(my_bond_price.index),
            equal_nan=True,
        )
        and my_bond_price.index.equals(class_prices["US10"].index)
    ),
    "my_class_price",
    "compare with the library's class price of the bonds, on the same dates",
)

# %% [markdown]
# ### Exercise 3: how often at the cap?
#
# For **US2**, build the capped span-64 forecast of the *normalised* price yourself: the
# EWMAC (`ewmac(price, 64, 256)`) of `norm["US2"]` divided by the instrument's daily price
# vol, times `EWMAC_SCALARS[64]`, clipped to ±20 (`np.clip`). Set `share_at_cap` to the share of
# its days (those with a value) with an absolute forecast of 20.

# %%
share_at_cap = None  # TODO: share of non-NaN days with |forecast| == 20

# %%
_checks.check_close(
    share_at_cap,
    float((normalised_trend(inputs["US2"], 64).dropna().abs() >= 20).mean()),
    "share_at_cap",
)

# %% [markdown]
# ### Exercise 4: predict the size
#
# Without computing any forecast for US10: use the back-of-envelope rule from the text
# (normalised forecast ≈ plain forecast × 100 / σ) to set `predicted_multiple` for **US10**,
# with σ the median daily price volatility (`vols["US10"].daily_price_terms()`).
# Then `measured_multiple` is the mean absolute normalised-trend forecast (uncapped, span 64)
# divided by the mean absolute plain forecast (uncapped, span 64), using `uncapped` from above.
# The two should agree to within a factor of two.

# %%
predicted_multiple = None  # TODO: 100 / median daily price vol of US10
measured_multiple = None  # TODO: mean |uncapped normalised 64| / mean |uncapped plain 64|

# %%
_us10_measured = float(
    uncapped(norm["US10"], vols["US10"], 64).abs().mean()
    / uncapped(prices["US10"]["adjusted"], vols["US10"], 64).abs().mean()
)
_checks.check_true(
    None
    if predicted_multiple is None or measured_multiple is None
    else bool(
        np.isclose(measured_multiple, _us10_measured, rtol=1e-6)
        and 0.5 < predicted_multiple / measured_multiple < 2.0
    ),
    "predicted_multiple and measured_multiple",
    "the measured value is a ratio of two mean absolute forecasts of the same span",
)

# %% [markdown]
# ## The library way
#
# Recipe 17 (`ch17_normalised_trend.yaml`): S&P 500 and gas, rule `normalised_trend` at speeds
# 16, 32 and 64, FDM, buffering. Recipe 18 (`ch18_asset_class_trend.yaml`): four instruments,
# rule `asset_class_trend` at the same speeds. Both rules take their instrument's own price
# volatility; `asset_class_trend` also needs the **universe** (every instrument and its
# asset class from the catalogue), which the engine builds. The fair comparison for each is
# the same instruments with plain EWMAC at the same speeds; we make it with
# `config.with_updates`.

# %%
result17, result18 = run_recipe("17"), run_recipe("18")
config17 = load_config(CONFIG_DIR / "ch17_normalised_trend.yaml")
plain_rules = [{"rule": "ewmac", "fast_span": n} for n in SPEEDS]
plain17 = run_backtest(config17.with_updates(name="plain17", rules=plain_rules), repo)
plain18 = run_backtest(config18.with_updates(name="plain18", rules=plain_rules), repo)

_helpers.show_stats(
    {
        "recipe 17 normalised trend": result17.stats["aggregate"],
        "plain EWMAC, recipe 17 instruments": plain17.stats["aggregate"],
        "recipe 18 asset class trend": result18.stats["aggregate"],
        "plain EWMAC, recipe 18 instruments": plain18.stats["aggregate"],
    }
)

# %%
print("risk target of the configs:", config17.risk_target, config18.risk_target)
share = {}
for name, bt in [
    ("recipe 17", result17.backtest),
    ("plain 17", plain17),
    ("recipe 18", result18.backtest),
    ("plain 18", plain18),
]:
    for code, f in bt.forecasts.items():
        share[(name, code)] = float((f.dropna().abs() >= 20 - 1e-9).mean())
pd.Series(share, name="share of days the combined forecast is at +-20").unstack(0).round(3)

# %% [markdown]
# Reading these honestly:
#
# - The aggregate standard deviation of the recipes is the realised risk of the whole
#   strategy; the configs aim for the risk target printed above. Compare the realised
#   `ann_std` of each recipe with that target and with the plain-EWMAC rows; and look at the
#   drawdowns. The realised risk being above the target is consistent with forecasts pinned
#   at the cap (positions at the maximum size whatever the trend strength), but these tables
#   do not prove that this is the cause.
# - The second table puts the share of days at the cap for each combined forecast next to its
#   plain counterpart.
# - Sharpe ratios here come from two or four instruments over one history, so differences
#   between rows are small compared with their noise (04.2). They do not say that
#   normalised or class trend is better or worse, only that this implementation, as the
#   bug log explains, is not the construction in the book's text with a sensible forecast scale.
#   Costs are included (03.2).
# - Both rules reproduce the original's numbers; the golden Sharpe ratios are recorded in the
#   bug log. Matching a buggy original is what "reproduce" means here.

# %% [markdown]
# ### NOTE-011: positions on days with no price
#
# The class price lives on the union of the members' dates, so the class forecast exists on
# dates when a member has no price. EUROSTX's own prices start much later than its class's
# (the table below counts the rows), because the S&P 500 is in the same class. The original then buffered and held a position on
# *every* date of that union, including dates when the instrument had no price. `afts3` works
# on each instrument's own price dates. The profit and loss are the same; only the stored
# buffered position differs on the unpriced dates (NOTE-011: a representational difference).

# %%
bt18 = result18.backtest
eurostx = pd.Series(
    {
        "class price rows (EUROSTX's class)": int(class_prices["EUROSTX"].notna().sum()),
        "EUROSTX price rows": int(prices["EUROSTX"]["adjusted"].notna().sum()),
        "rows in the forecast table": len(bt18.forecasts["EUROSTX"]),
        "forecast rows with a value, EUROSTX": int(bt18.forecasts["EUROSTX"].notna().sum()),
        "position rows with a value, EUROSTX": int(bt18.positions["EUROSTX"].notna().sum()),
    }
)
eurostx

# %% [markdown]
# The table shows the class price reaching back well before EUROSTX has any price, while the
# forecast and the position of `afts3` have a value only on EUROSTX's own price dates.
# This is also a quiet advantage of class prices: the class trend exists for an instrument
# that has a short history, because its peers fill in the past.

# %% [markdown]
# ## Experiment
#
# - Plot the normalised prices of all five instruments on one axis. Which one has the
#   widest swings, and does that match the table in the BUG-021 section?
# - Compute the scale table for a single speed (16 only, then 64 only). Does the multiple
#   change much between speeds?
# - Write `my_relative = norm[code] - class_prices[code]` for US10 and plot it: this is
#   the relative price of chapter 19 (notebook 05.6).
# - In your own copy of `uncapped`, try to compute the forecast without the final division by
#   the daily price vol, and look at the mean absolute value for each instrument. Do the
#   instruments now look alike? (That is a diagnostic, not a claim about what the author
#   intended; BUG-021 says the intended normaliser is not evidenced.)
# - Repeat exercise 2 for the two equity indices.

# %% [markdown]
# ## Pitfalls
#
# - **Check the scale of every forecast.** Before reading any profit, check the mean absolute
#   forecast and the share of days at the cap. A forecast pinned at ±20 is a sign, not a
#   strength (BUG-021).
# - **The same function does not mean the same units.** Re-using an EWMAC forecast function
#   on a price in different units silently changes what its output means.
# - **Missing days count as no change** on that day in the class price when they fall in the
#   middle of a member's history (the move arrives with the member's next row), but days
#   before a member exists are skipped (toy example).
# - **A class includes the instrument itself**, so an instrument's class trend is partly its
#   own trend; with two members it is half of it.
# - **Unpriced dates (NOTE-011).** A class forecast exists on dates where an instrument has
#   no price; positions there are not real trades.
# - **Few instruments.** Classes of two members are a weak diversifier; the class price of a
#   one-member class is the instrument's own normalised price.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The **normalised price** is the running total of 100 times each daily price change divided
#   by the daily price volatility; it puts instruments in comparable units.
# - The **asset class price** is the running total of the average normalised change of the
#   class members; days before a member exists are skipped, missing days in the middle count
#   as zero change.
# - Trend rules on these prices reuse the EWMAC chain, which divides by the price-point
#   volatility again, so the forecast size follows the price level (BUG-021, open); for the
#   large-multiple instruments the forecast sits at the ±20 cap most days.
# - Recipes 17 and 18 reproduce the original; the fix is not evidenced, so none is offered.
# - NOTE-011: the original holds buffered positions on unpriced dates; `afts3` does not,
#   and the profit and loss are identical.
#
# ## Glossary terms
#
# - **Normalised price**, **Asset class price**, **Mean absolute forecast**,
#   **Forecast at the cap**, **Normalised trend**, **Asset-class trend**.
# - **Asset class** (existing term, extended).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapters 17 and 18 (Strategies 17
#   and 18).
# - Next: 05.6, *Cross-sectional momentum* (Chapter 19).
