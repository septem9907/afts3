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
# # 05.9 Value
#
# ## Where this comes from
#
# Every trend rule so far follows a move. Chapter 22 does the opposite, slowly: if an instrument
# has **outperformed** its asset class over the last five years, bet that it will give some
# of that back; if it has underperformed, bet on a catch-up. This is a long-horizon
# **mean reversion** (the idea that a gap tends to shrink) rule, and it is built on the
# **relative price** of 05.6. The rule is `value` (**recipe 22**).
#
# | | |
# |---|---|
# | AFTS chapter | 22 (value) |
# | Original file | `legacy/afts_original/chapter22.py` (`value`, `calculate_forecast_for_value`), with the relative price of `chapter19.py` and the runner of `chapter20.py` |
# | `afts3` modules | `afts3.forecasts.rules.value` (`value`, `value_raw`), `afts3.forecasts.rules.prices` (`normalised_price`, `asset_class_price`, `relative_price`), `afts3.backtest.engine` |
# | Recipe id | `22` (`examples/configs/ch22_value.yaml`) |
# | Bug-log entries | [BUG-019](../docs/bug-log.md) (fixed: `ewm(smooth)` is a centre of mass, not a span), [BUG-017](../docs/bug-log.md) (fixed: the runner drops the rule's `scalar`, so the original scales twice) |
#
# What the original does, read from the code: it builds the relative price of the
# instrument (05.6), takes its change over `horizon_years × 256` days divided by that number
# of days (the average daily outperformance), flips the sign, smooths with an exponentially
# weighted average and multiplies by the scalar 7.27. The `value` function has `scalar=7.27`
# as a default **and** the recipe passes `scalar=7.27` to a runner that multiplies again;
# that is BUG-017, and the notebook measures what it does.

# %% [markdown]
# ## Why this matters
#
# 1. **A different kind of bet.** Trend (03.3, 05.8) and relative momentum (05.6) bet that a
#    move continues. Value bets that a five-year gap between an instrument and its peers
#    closes. Nothing says both cannot be true at different horizons.
# 2. **Two bugs that change the size of the forecast, in two different ways.** BUG-017
#    multiplies the forecast by 7.27 a second time; BUG-019 changes the smoothing. We
#    reproduce both from building blocks and see how large each effect is, which is a
#    method you can use on any code you did not write.
# 3. **A slow rule has no forecast for a long time.** A five-year look-back means the first
#    five years of data produce nothing. We measure how much of each instrument's history
#    that costs.

# %% [markdown]
# ## Learning objectives
#
# - Compute the average daily outperformance of a relative price over five years.
# - Explain why the sign is flipped and what the scalar and smoothing do.
# - Measure how much history is lost at the start for each instrument.
# - Show that `ewm(32)` has an effective span of 65 (BUG-019) and that the original scales
#   by 7.27 twice (BUG-017), and measure the effect of each.
# - Run recipe 22 and compare the original's behaviour with the port's.
#
# ## Prerequisites
#
# - 05.5 (normalised and asset class prices), 05.6 (the relative price and classes of two),
#   03.4 (scaling and capping, a target average absolute forecast of 10), 04.1/05.7 for the
#   habit of checking forecast sizes.

# %% [markdown]
# ## Intuition first
#
# ### A five-year gap
#
# 05.6 built the relative price: the instrument's normalised price minus its asset class
# price. It wanders around zero and rises when the instrument beats its class. Value looks
# at the *slope* of that line over five years: how much the relative price has risen,
# per day, on average. A steep climb means a large outperformance; the rule's forecast is
# **minus** that slope, so a large outperformance gives a negative forecast (short) and
# a large underperformance a positive one.
#
# We load the four instruments of recipe 22 as the engine does and build the relative prices.

# %%
import dataclasses

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.backtest.engine import build_universe, prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.prices import (
    asset_class_price,
    normalised_price,
    relative_price,
)
from afts3.forecasts.rules.value import VALUE_SCALAR, value, value_raw

repo = ParquetRepository()
config22 = load_config(CONFIG_DIR / "ch22_value.yaml")
universe = build_universe(config22, prepare_inputs(config22, repo))
CODES = list(universe.members)
print("asset classes:", dict(universe.asset_classes))
print("business days in a year:", BUSINESS_DAYS_IN_YEAR, "| book scalar:", VALUE_SCALAR)

norm = {
    code: normalised_price(m.adjusted_price, m.vol) for code, m in universe.members.items()
}
rel = {
    code: relative_price(
        norm[code], asset_class_price({p: norm[p] for p in universe.peers(code)})
    )
    for code in CODES
}
value_f = {
    code: value(dataclasses.replace(universe.members[code], universe=universe, code=code))
    for code in CODES
}

# %%
fig, (ax, ax2) = plt.subplots(2, 1, sharex=True, figsize=(9, 6))
ax.plot(rel["US10"], color="black")
ax.axhline(0, color="grey", linewidth=0.8)
ax.set_title("US10: relative price to its class (hundredths of a daily vol)")
ax2.plot(value_f["US10"], color="tab:red")
ax2.axhline(0, color="grey", linewidth=0.8)
ax2.set_title("US10: value forecast (rule output, before the engine's cap)")
fig.tight_layout()
plt.show()

# %% [markdown]
# The forecast (lower panel) is slow and, broadly, mirrors the five-year slope of the upper
# one with the sign flipped. It starts years after the relative price does.

# %% [markdown]
# ## The maths, explained
#
# ### From relative price to forecast
#
# Let $R_t$ be the relative price and $D = 256 \times$ `horizon_years` the number of trading
# days in the look-back ($D$ is 1280 for five years). Then
#
# $$ O_t = \frac{R_t - R_{t-D}}{D}, \qquad F_t = -\,s \times \operatorname{EWMA}_{\text{span}}(O)_t . $$
#
# In words: $O_t$ is how much the relative price has changed over the last $D$ days, divided
# by $D$ to give an average change **per day** (the *outperformance*). The minus sign
# makes the rule bet against it. The EWMA (03.3) smooths the day-to-day wobble with a span of
# 32 days, and $s$ is the scalar 7.27. For a trader: the bigger the five-year drift, the bigger
# the opposite bet, in proportion, with no cap in the rule.
#
# The library function `value_raw` returns the smoothed value *before* the scalar. With a
# smoothing span of 1 it does not smooth (an EWMA of span 1 is the value itself), which gives
# us a way to look at $O$ alone. Step by step for US10, checked:

# %%
r = rel["US10"]
D = BUSINESS_DAYS_IN_YEAR * 5
outperformance = (r - r.shift(D)) / D
unsmoothed_lib = -value_raw(r, 5, smooth=1)
print("same as the library:", bool(np.allclose(outperformance, unsmoothed_lib, equal_nan=True)))
by_hand = (-outperformance).ewm(span=32, min_periods=1).mean() * VALUE_SCALAR
inputs_us10 = dataclasses.replace(universe.members["US10"], universe=universe, code="US10")
print("full rule equals the by-hand version:", bool(np.allclose(by_hand, value(inputs_us10), equal_nan=True)))
pd.DataFrame(
    {"relative price": r, "5 years earlier": r.shift(D), "outperformance per day": outperformance}
).dropna().iloc[[0, 1, 500, 4000]].round(4)

# %% [markdown]
# ### The first five years have no forecast
#
# `r.shift(D)` is empty for the first $D$ rows, so $O$ is `NaN` there. Table for each
# instrument: when its price starts, when its relative price starts, and when its first
# forecast appears (the S&P 500's first forecast is left for Exercise 2). Note that the
# relative price needs the instrument's **class** (05.5): it starts when the second member
# of a class exists.

# %%
HELD_BACK = "SP500_micro"  # its first forecast date is Exercise 2, so the table hides it
rows = {}
for code in CODES:
    first_price = universe.members[code].adjusted_price.index[0]
    first_forecast = value_f[code].first_valid_index()
    rows[code] = {
        "first price": first_price.date(),
        "first relative price": rel[code].first_valid_index().date(),
        "first forecast": "Exercise 2" if code == HELD_BACK else first_forecast.date(),
        "years of price without a forecast": (
            "Exercise 2"
            if code == HELD_BACK
            else (first_forecast - first_price).days / 365.25
        ),
        "forecast rows": int(value_f[code].notna().sum()),
        "price rows": len(universe.members[code].adjusted_price),
    }
pd.DataFrame(rows).T

# %% [markdown]
# For the bonds, the relative price starts when US2 does, so US10 loses the years before
# US2 existed *and* then five more. For SP500_micro the effect is stronger: its class partner
# EUROSTX starts much later than SP500, so most of SP500's long history gives no value
# forecast (compare the last two columns). The backtest of this rule is therefore a backtest
# of a handful of years for the equities, which makes any Sharpe ratio from it very noisy.

# %% [markdown]
# ## How big are the forecasts?
#
# The book's scalars target an average absolute forecast of 10 (03.4). The rule is not
# capped, so we can look at it directly, and at the final forecast of the recipe (after the
# engine's ±20 cap).

# %%
result22 = run_recipe("22")
bt22 = result22.backtest
size = pd.DataFrame(
    {
        "rule output: mean |F|": {c: value_f[c].abs().mean() for c in CODES},
        "rule output: max |F|": {c: value_f[c].abs().max() for c in CODES},
        "final forecast: share of days at +-20": {
            c: float((bt22.forecasts[c].dropna().abs() >= 20 - 1e-9).mean()) for c in CODES
        },
    }
)
size.round(2)

# %% [markdown]
# The equities average a little above 10 and the bonds well below it (first column), and no
# final forecast reaches the cap (last column). The bond forecasts are smaller than the book's
# target and we leave them so: the scalar 7.27 is the book's constant, and changing it
# would be a decision that needs its own evidence (compare 05.7's scale test).

# %% [markdown]
# ## BUG-019: a centre of mass is not a span
#
# The original smooths with `forecast.ewm(smooth, min_periods=1).mean()`. The first positional
# argument of `ewm` is not the span but `com`, the **centre of mass**, a different way to name
# the same decay. The sibling rules (chapters 21 and 24) write `span=`. Two parametrisations
# of one thing, related by $\text{span} = 2\,\text{com} + 1$: a centre of mass of 32 is a span of 65.
# Check on the real outperformance:

# %%
raw = -outperformance
original_smooth = raw.ewm(32, min_periods=1).mean()
as_com = raw.ewm(com=32, min_periods=1).mean()
as_span_65 = raw.ewm(span=65, min_periods=1).mean()
as_span_32 = raw.ewm(span=32, min_periods=1).mean()
print("ewm(32) is ewm(com=32):", bool(np.allclose(original_smooth, as_com, equal_nan=True)))
print("ewm(com=32) is ewm(span=65):", bool(np.allclose(as_com, as_span_65, equal_nan=True)))
print("mean |span 32 - span 65| relative to mean |span 32|:",
      float((as_span_32 - as_span_65).abs().mean() / as_span_32.abs().mean()))

# %% [markdown]
# The last line (US10 only) is the average gap between the two smoothings as a fraction of
# the average size of the span-32 series: against a five-year look-back, the difference
# between smoothing over 32 and 65 days is small (the bug log notes the same, for the mean
# size). `afts3` uses `span=smooth`, so the original's behaviour is a port
# setting of `smooth=65`.

# %% [markdown]
# ## BUG-017: scaling twice
#
# The original `value` function already has `scalar=7.27` as a default, applies it inside
# `calculate_forecast_for_value`, and the recipe line `dict(function=value, horizon_years=5,
# scalar=7.27)` gives the runner (chapter 20) a `scalar` to multiply by. The runner *pops*
# that key, so the rule never receives it and the rule's default scalar applies, then the
# runner multiplies again. In `afts3` every rule applies its scalar once. To reproduce the
# original we pass the square of the scalar, in our own config, with `smooth=65` for BUG-019.
#
# First the size of the rule output for each combination, from building blocks:

# %%
def rule_output(code: str, smooth: int, scalar: float) -> pd.Series:
    return value_raw(rel[code], 5, smooth) * scalar


variants = {
    "port (span 32, scalar once)": (32, VALUE_SCALAR),
    "BUG-017 fixed only (span 65, scalar once)": (65, VALUE_SCALAR),
    "BUG-019 fixed only (span 32, scalar twice)": (32, VALUE_SCALAR**2),
    "original (span 65, scalar twice)": (65, VALUE_SCALAR**2),
}
means = pd.DataFrame(
    {name: {c: rule_output(c, *args).abs().mean() for c in CODES} for name, args in variants.items()}
)
means.round(2)

# %% [markdown]
# Scaling twice multiplies the rule output by the scalar itself, so the original rows are the
# port rows times 7.27 (the ratio is printed next). The *original's* average size is far above
# the book's target of 10 for every instrument.

# %%
print(
    "original / BUG-017-fixed mean |F| (same span 65):",
    (means.iloc[:, 3] / means.iloc[:, 1]).round(4).to_dict(),
)

# %% [markdown]
# The final forecast is capped at ±20, so a forecast several times the cap is a forecast
# that spends much of its time at the cap, a sign with no size. Here are the four set-ups run
# as backtests (all with costs, 03.2), made with `config.with_updates`, together with the
# share of days each has a final forecast at the cap:

# %%
runs = {}
for name, (smooth, scalar) in variants.items():
    bt = run_backtest(
        config22.with_updates(
            name="value_variant",
            rules=[{"rule": "value", "horizon_years": 5, "smooth": smooth, "scalar": scalar}],
        ),
        repo,
    )
    runs[name] = bt
    at_cap = pd.concat([bt.forecasts[c].dropna() for c in CODES]).abs() >= 20 - 1e-9
    stats = bt.stats["aggregate"]
    print(f"{name}: Sharpe {stats['sharpe_ratio']:.4f}, ann_std {stats['ann_std']:.4f}, "
          f"share of forecast days at +-20: {at_cap.mean():.3f}")
bt_original = runs["original (span 65, scalar twice)"]
print("risk target of the config:", config22.risk_target)

# %% [markdown]
# Reading it honestly:
#
# - The original row is the original script's output reproduced from building blocks (the bug
#   log records its aggregate Sharpe ratio for the original script; compare). The
#   BUG-017-only row matches the bug log's "BUG-017 alone" figure the same way.
# - The Sharpe ratios of all four are close to zero and differ by amounts we cannot tell from
#   noise on this data (few equity years, four instruments). The notebook does **not** show
#   that the fix makes the rule better; it shows the original was scaled in a way the book
#   did not intend, so we fixed it.
# - The share of days at the cap is far larger for the original: the forecast saturates, so
#   position sizing no longer reflects the strength of the signal. Compare each `ann_std`
#   with the risk target printed above, too; the ports and the original sit differently
#   relative to it.
# - Which one is "the book's" is the question the bug log answers from the scalar's
#   meaning: a forecast scaled once, to a target of 10.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the outperformance on one day
#
# On `day` set `outperf` to the **average daily outperformance** of US10's relative price over
# the last five years: the change of `rel["US10"]` between five years of trading days ago
# (`D` rows) and `day`, divided by `D` (no sign flip, no smoothing). Positive means US10
# outperformed its class.

# %%
day = pd.Timestamp("2020-03-16")
outperf = None  # TODO: average daily change of rel["US10"] over the last D rows, on `day`

# %%
_checks.check_close(
    outperf,
    float(-value_raw(rel["US10"], 5, smooth=1).loc[day]),
    "outperf",
)

# %% [markdown]
# ### Exercise 2: when does the first forecast appear?
#
# Find the first date on which SP500_micro's relative price (`rel["SP500_micro"]`) has a
# value, then count `D` rows ahead in that series' own index (the rows include dates on which
# the relative price is missing). Set `first_forecast_date` to that date. It should be the
# date of the instrument's first value forecast.

# %%
first_forecast_date = None  # TODO: the date D rows after the first relative price

# %%
_checks.check_true(
    None
    if first_forecast_date is None
    else pd.Timestamp(first_forecast_date) == value_f["SP500_micro"].first_valid_index(),
    "first_forecast_date",
    "The look-back needs D earlier rows of the relative price; count rows, not years.",
)

# %% [markdown]
# ### Exercise 3: reproduce the original for US10
#
# Using `rel["US10"]` and the formula, rebuild the **original** rule output for US10: the
# unsmoothed forecast $-O$ smoothed with `ewm(32, min_periods=1)` (the original's
# positional call), multiplied by the scalar twice (`VALUE_SCALAR` squared). Set
# `original_mean_abs` to its mean absolute value.

# %%
original_mean_abs = None  # TODO: mean |F| of the original US10 rule output

# %%
_checks.check_close(
    original_mean_abs,
    float(value(inputs_us10, smooth=65, scalar=VALUE_SCALAR**2).abs().mean()),
    "original_mean_abs",
)

# %% [markdown]
# ### Exercise 4: the original saturates
#
# Take the original US2 rule output (your own version of Exercise 3 for US2, via
# `rel["US2"]`) and set `share_at_cap` to the *share* of the days that have a value on which
# its absolute value is at least 20 (the engine's cap level; compare with `>= 20 - 1e-9`).

# %%
share_at_cap = None  # TODO: share of US2's original rule-output days with |F| >= 20

# %%
_checks.check_close(
    share_at_cap,
    float((bt_original.forecasts["US2"].dropna().abs() >= 20 - 1e-9).mean()),
    "share_at_cap",
)

# %% [markdown]
# ## The library way
#
# Recipe 22 (`ch22_value.yaml`): four instruments with equal weights and IDM 2, one rule
# `value` with `horizon_years: 5` (smooth and scalar at their defaults, 32 and 7.27), FDM
# `auto`, buffering. The rule needs the **universe** (the class members' prices). The
# comparison is recipe 19, cross-sectional momentum (05.6), on the same four instruments:
# the same relative price, a fast trend rule on it instead of a five-year reversion.

# %%
result19 = run_recipe("19")
_helpers.show_stats(
    {
        "recipe 22 value (the port)": result22.stats["aggregate"],
        "recipe 19 cross-sectional momentum": result19.stats["aggregate"],
    }
)

# %%
_helpers.show_stats(
    {
        code: {
            "value Sharpe": result22.backtest.stats[code]["sharpe_ratio"],
            "momentum Sharpe": result19.backtest.stats[code]["sharpe_ratio"],
        }
        for code in CODES
    }
)

# %% [markdown]
# - Value uses the same relative price as recipe 19 but years of it, and most of each
#   instrument's early history gives no value forecast (table above), so the two backtests
#   cover very different amounts of trading. A Sharpe ratio gap is not a verdict on either
#   idea.
# - The realised `ann_std` of value against the risk target is far below, which is consistent with
#   forecasts that average below 10 for bonds and are missing for years; the table does not
#   separate those causes.
# - Costs are included (03.2).
# - NOTE-011 (bug log): for the class-based recipes the original's buffering runs over the
#   union of the class price's dates and the average position's dates, while `afts3` works
#   on each instrument's own dates. The bug log records it as kept; it does not change the
#   forecasts or the statistics here.

# %% [markdown]
# ## Experiment
#
# Different look-backs and smoothing in your own config:

# %%
rows = {}
for years in (1, 2, 3, 5, 8):
    bt = run_backtest(
        config22.with_updates(name="v", rules=[{"rule": "value", "horizon_years": years}]), repo
    )
    rows[f"{years} years"] = {
        "Sharpe": bt.stats["aggregate"]["sharpe_ratio"],
        "mean |F| SP500": bt.forecasts["SP500_micro"].abs().mean(),
        "mean |F| US10": bt.forecasts["US10"].abs().mean(),
        "US10 forecast rows": int(bt.forecasts["US10"].notna().sum()),
    }
pd.DataFrame(rows).T.round(3)

# %%
smooth_rows = {}
for smooth in (8, 32, 128):
    bt = run_backtest(
        config22.with_updates(name="v", rules=[{"rule": "value", "horizon_years": 5, "smooth": smooth}]),
        repo,
    )
    smooth_rows[f"span {smooth}"] = {"Sharpe": bt.stats["aggregate"]["sharpe_ratio"]}
pd.DataFrame(smooth_rows).T.round(4)

# %% [markdown]
# Two things to notice. The look-back changes the average forecast size for the bonds
# (the rule divides by the look-back, and the scalar 7.27 is the same for every row), and the
# Sharpe ratio moves without a pattern you could rely on. With four instruments and a few
# usable years that is what noise looks like; do not pick the best row. Also try:
#
# - A scalar other than 7.27 in your config, and the mean forecast size that results.
# - Plot `value_f["US2"]` against the relative price of US2 and mark where the first
#   forecast appears.

# %% [markdown]
# ## Pitfalls
#
# - **Positional arguments hide meaning.** `ewm(32)` is a centre of mass of 32, not a span
#   (BUG-019); always name the parameter.
# - **Scaling twice.** A scalar passed to a function and again to its caller multiplies
#   twice (BUG-017). Check the mean absolute forecast.
# - **A long look-back costs history.** The first years, and for a class partner that starts
#   later, many more years have no forecast.
# - **Mean reversion fights trend.** A five-year bet against a gap is a bet against whatever
#   moved the gap; it can be wrong for a long time.
# - **The scalar is a published constant**, and the bond forecasts average below the target
#   of 10; measure, do not assume.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The **value** forecast is minus the **average daily outperformance** of the relative
#   price over five years, smoothed with a 32-day span and multiplied by 7.27.
# - It starts five years after the relative price does, so a lot of history has no forecast.
# - **BUG-019**: `ewm(32)` means a centre of mass of 32, an effective span of 65; fixed
#   (small effect). **BUG-017**: the original scales by 7.27 twice, which makes the rule
#   output about 7.27 times too large and the final forecast sit at the cap often; fixed.
# - The fixed bond forecasts average below the book's target of 10; that is reported, not
#   adjusted.
#
# ## Glossary terms
#
# - **Value**, **Average daily outperformance**.
# - **Centre of mass**, **Mean reversion**, **Relative price**, **Mean absolute forecast**,
#   **Forecast at the cap** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 22 (Strategy 22).
# - Previous: 05.8, *Breakout*.
# - Next: 05.10, *Acceleration* (Chapter 23).
