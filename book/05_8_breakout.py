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
# # 05.8 Breakout
#
# ## Where this comes from
#
# Every trend rule so far (03.3, 03.6, 05.1 to 05.6) compared two moving averages of the
# price. Chapter 21 asks a simpler question: **where is today's price inside the range of
# the last N days?** If it sits at the very top of that range the market is "breaking out"
# upwards, so the rule is long; at the very bottom it is short; in the middle, nothing. The
# rule is `breakout` (**recipe 21**), run at six horizons from 10 to 320 days.
#
# | | |
# |---|---|
# | AFTS chapter | 21 (breakout) |
# | Original file | `legacy/afts_original/chapter21.py` (`breakout`, `calculate_forecast_for_breakout`) |
# | `afts3` modules | `afts3.forecasts.rules.breakout` (`breakout`, `breakout_raw`, `BREAKOUT_SCALARS`), `afts3.forecasts.scaling` (`get_fdm`), `afts3.backtest.engine` |
# | Recipe id | `21` (`examples/configs/ch21_breakout.yaml`) |
# | Bug-log entries | none for this rule. [BUG-017](../docs/bug-log.md) (the runner drops a rule's `scalar`) cannot affect it: the original `breakout` function has no scalar of its own, so the runner's multiplication is the only one. Recipe 21 matches the original script. |
#
# What the original does, read from the code: over the last `horizon` days it finds the
# highest and lowest price, takes the middle of the two, measures how far the price is
# above or below that middle in units of the width of the range, multiplies by 40, smooths
# the result with an exponentially weighted average of span `ceil(horizon / 4)`, and the
# runner multiplies by a scalar chosen per horizon. Nothing is capped by the rule; as in
# every recipe the *combined* forecast is capped at ±20 by the engine. A comment in the
# original's `__main__` block says it "assumes equal forecast weights" and "will not use the
# table 96 FDM values, but the more general ones" (we meet the FDM below).

# %% [markdown]
# ## Why this matters
#
# 1. **It is a trend rule with no averages in it.** EWMAC (03.3) needs two spans and a
#    volatility normalisation. The breakout needs only a window length, and it is
#    automatically in a fixed range, so there is no volatility step. That makes a good
#    contrast: the same idea (follow a persistent move) written in a different language.
# 2. **It teaches how a bounded rule behaves.** The unscaled output cannot leave the range
#    −20 to +20 (we prove it below), so the usual worry of this part of the book, "how big
#    are the forecasts, and do they hit the cap?", has a clean answer here. We measure it
#    rather than assume it.
# 3. **Data edges matter.** A flat price window has no range, so the formula divides zero by
#    zero. What the code does with that is subtle, and a good example of checking an edge
#    case on a toy example before writing a sentence about it.

# %% [markdown]
# ## Learning objectives
#
# - Compute the **channel position** of a price by hand and explain each symbol.
# - Explain why the unscaled forecast always lies between −20 and +20, and what the
#   **breakout scalar** does to that range.
# - Explain what the smoothing span is for, and how it changes with the horizon.
# - Predict and then check what happens when the window is flat.
# - Compare the horizons (how big, how fast they flip, how much they disagree).
# - Run recipe 21 and compare it with the same instruments under EWMAC.
#
# ## Prerequisites
#
# - 03.3 and 03.6 (trend forecasts, several speeds, the **FDM**), 03.4 (scaling and
#   capping, a target average absolute forecast of 10), 03.2 (costs are included in every
#   backtest here).

# %% [markdown]
# ## Intuition first
#
# ### A price inside its channel
#
# Take the last N daily prices. The highest is the **channel top** and the lowest the
# **channel bottom**; together they make a **channel** (also called a Donchian channel; we
# will use "channel"). Today's price is somewhere inside it, or exactly on the top or bottom
# if today is a new N-day high or low.
#
# - On the top edge: strongest long signal.
# - On the bottom edge: strongest short signal.
# - Halfway: no signal.
#
# That is the whole rule, apart from a smoothing step and a scalar. A toy first: ten
# prices that rise, stall and fall, with the channel of the last five days.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.backtest.engine import prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.breakout import BREAKOUT_SCALARS, breakout, breakout_raw
from afts3.forecasts.scaling import EWMAC_SCALARS, get_fdm

toy = pd.Series([10.0, 11, 13, 14, 14, 13, 12, 12, 10, 9])
window = toy.rolling(5, min_periods=1)
channel = pd.DataFrame(
    {
        "price": toy,
        "top (5-day max)": window.max(),
        "bottom (5-day min)": window.min(),
    }
)
channel["middle"] = (channel["top (5-day max)"] + channel["bottom (5-day min)"]) / 2
channel["position in channel, -1 to +1"] = (
    (channel["price"] - channel["middle"])
    / (channel["top (5-day max)"] - channel["bottom (5-day min)"])
    * 2
)
channel.round(2)

# %% [markdown]
# On the first row the window holds a single price, so top and bottom are the same and the
# position is undefined (0 divided by 0, shown as `NaN`; more on that below). On day 3 the
# price (13) is at the top of a rising window, position +1. On the last row the price (9) is
# the lowest of its window, so the position is −1. The last column runs from
# −1 (at the bottom) to +1 (at the top).
#
# Now the real thing: SP500 and a 40-day channel for the last few years of data.

# %%
repo = ParquetRepository()
config21 = load_config(CONFIG_DIR / "ch21_breakout.yaml")
inputs = prepare_inputs(config21, repo)
CODES = list(inputs)
rule_inputs = {c: RuleInputs(i.adjusted, i.current, i.vol) for c, i in inputs.items()}
HORIZONS = list(BREAKOUT_SCALARS)
print("instruments:", CODES, "| horizons:", HORIZONS)

price = inputs["SP500_micro"].adjusted
roll = price.rolling(40, min_periods=1)
fig, (ax, ax2) = plt.subplots(2, 1, sharex=True, figsize=(9, 6))
view = slice("2020", "2022")
ax.plot(price.loc[view], label="adjusted price", color="black")
ax.plot(roll.max().loc[view], label="40-day top", linestyle="--")
ax.plot(roll.min().loc[view], label="40-day bottom", linestyle="--")
ax.set_title("SP500_micro and its 40-day channel")
ax.legend()
ax2.plot(breakout_raw(price, 40).loc[view], color="tab:green")
ax2.axhline(0, color="grey", linewidth=0.8)
ax2.set_ylabel("channel position")
ax2.set_title("The channel position, before the scalar (horizon 40)")
fig.tight_layout()
plt.show()

# %% [markdown]
# When the price rides along the top of its channel the lower panel sits near its maximum;
# after the price falls through the channel it swings to the bottom. The lower panel is
# what the rule turns into a forecast. (It is smoothed; the next section explains how.)

# %% [markdown]
# ## The maths, explained
#
# ### The channel position
#
# A word on the name. "Channel position" appears in three forms in this notebook: the toy
# table's version from −1 to +1; the unsmoothed $B_t$ below (−20 to +20); and the smoothed
# $B_t$ that `breakout_raw` returns. We say "channel position" for $B_t$ and "smoothed
# channel position" for the output of `breakout_raw`.
#
# Let $P_t$ be the price (the **adjusted price**, 01.2, as for every rule that works on
# price levels) and, over the last $N$ days including today, let $H_t$ be the highest and
# $L_t$ the lowest price, with middle $M_t = (H_t + L_t)/2$. The unsmoothed forecast is
#
# $$ B_t = 40 \times \frac{P_t - M_t}{H_t - L_t} . $$
#
# In words: how far today's price is above or below the middle of its channel, measured in
# units of the channel's width, times 40. Why the range is ±20: $P_t$ lies between $L_t$ and
# $H_t$ (today is in the window), so $P_t - M_t$ lies between $-(H_t - L_t)/2$ and
# $+(H_t - L_t)/2$, and dividing by the width gives a number between $-\tfrac12$ and $+\tfrac12$.
# Times 40 that is between −20 and +20. The code does not say why the factor is 40; one
# reading is that it makes the extreme value equal to the ±20 cap of the other rules, which is
# what we measure below, but that is a reading, not something the code states.
#
# For a trader: the forecast does not depend on how volatile the market is. A 1% range and
# a 10% range give the same number if the price is at the same relative place in them.
# That is why this rule has no volatility normalisation.
#
# The window is the last $N$ = `horizon` rows. The code uses `min_periods=1`, so a shorter
# window is used at the start of the data (as in the toy above) instead of waiting for $N$
# prices to exist.
#
# ### The smoothing
#
# The raw position jumps: on a day when the price makes a new high it is exactly at the top,
# and one dip later it is lower. The code smooths it with an **exponentially weighted moving
# average** (EWMA, 03.3) of span $\lceil N/4 \rceil$, "N divided by 4, rounded up". A longer
# window gets a longer smoothing, and the smoothing is always a quarter of the horizon:

# %%
pd.DataFrame(
    {
        "horizon (days)": HORIZONS,
        "smoothing span": [int(np.ceil(h / 4)) for h in HORIZONS],
        "scalar": [BREAKOUT_SCALARS[h] for h in HORIZONS],
    }
).set_index("horizon (days)")

# %% [markdown]
# The third column is the **breakout scalar**, the published constant that multiplies the
# smoothed forecast. All of them are below 1. In the same way as in 03.4, a scalar is a
# number chosen so that the average absolute forecast has a target size (10 in this book).
# Whether these scalars do that on our data is something to measure, which we do below.
#
# ### Building it step by step
#
# For SP500 and a horizon of 20, from the formula, checked against `breakout_raw`:

# %%
h = 20
top, bottom = price.rolling(h, min_periods=1).max(), price.rolling(h, min_periods=1).min()
middle = (top + bottom) / 2
unsmoothed = 40 * (price - middle) / (top - bottom)
smoothed = unsmoothed.ewm(span=int(np.ceil(h / 4))).mean()
print("same as the library:", bool(np.allclose(smoothed, breakout_raw(price, h), equal_nan=True)))
pd.DataFrame(
    {
        "price": price,
        "top": top,
        "bottom": bottom,
        "unsmoothed": unsmoothed,
        "smoothed": smoothed,
    }
).iloc[[0, 1, 2, 30, 5000]].round(2)

# %% [markdown]
# The library function returns the smoothed value *before* the scalar; the rule `breakout`
# multiplies it by the scalar for its horizon (`scalar=None` takes the published value, and
# a horizon outside the table needs an explicit `scalar`).
#
# ### What happens when the window is flat
#
# If the window holds the same price on every day, then $H_t = L_t$ and the formula is
# $0/0$, which pandas gives as `NaN`. We saw it on the first row (a window of one price).
# Does a `NaN` on the unsmoothed forecast become a `NaN` in the final forecast? A toy
# series that rises, then goes flat in the middle of the window length, then moves again:

# %%
stall = pd.Series([1.0, 3, 2, 5, 4] + [4.0] * 6 + [6, 7, 5, 8])
top_s, bottom_s = stall.rolling(4, min_periods=1).max(), stall.rolling(4, min_periods=1).min()
flat_unsmoothed = 40 * (stall - (top_s + bottom_s) / 2) / (top_s - bottom_s)
flat_smoothed = flat_unsmoothed.ewm(span=3).mean()
pd.DataFrame(
    {
        "price": stall,
        "unsmoothed": flat_unsmoothed,
        "smoothed (span 3)": flat_smoothed,
    }
).round(2)

# %% [markdown]
# The unsmoothed column has `NaN` on every row whose last four prices are identical, but the
# smoothed column does not: the exponentially weighted mean *skips* a missing value and
# carries its previous value forward, so the forecast simply holds its last value through the
# flat stretch. Only a flat window at the very start of the data (before any valid value)
# leaves `NaN` in the output; that is the single missing row at the start of each instrument
# in the real data. Count the flat windows in the real prices:

# %%
flat_counts = {}
for code in CODES:
    p = inputs[code].adjusted
    flat_counts[code] = {
        f"horizon {hz}": int(
            (p.rolling(hz, min_periods=1).max() == p.rolling(hz, min_periods=1).min()).sum()
        )
        for hz in (10, 320)
    }
pd.DataFrame(flat_counts).T

# %% [markdown]
# Every flat window is the first row (a window of one price), so in this data the matter
# arises only there. It would matter if you fed the function a price that is constant for
# a long stretch (a stale or illiquid series).

# %% [markdown]
# ## How big are the forecasts, and do they reach the cap?
#
# The unscaled forecast is bounded by ±20, so with a scalar below 1 the scaled forecast of
# one rule is bounded by 20 times its scalar. Table: for each horizon and instrument, the
# mean absolute value of the **scaled** forecast (compare with the book's target of 10),
# the largest absolute value, and the largest unscaled value.

# %%
rows = {}
for code in CODES:
    for hz in HORIZONS:
        f = breakout(rule_inputs[code], hz)
        raw = breakout_raw(inputs[code].adjusted, hz)
        rows[(code, hz)] = {
            "mean |forecast|": f.abs().mean(),
            "max |forecast|": f.abs().max(),
            "max |unscaled|": raw.abs().max(),
            "20 x scalar": 20 * BREAKOUT_SCALARS[hz],
        }
size_table = pd.DataFrame(rows).T
size_table.index.names = ["instrument", "horizon"]
size_table.round(2)

# %%
after_start = pd.DataFrame(
    {
        hz: {code: breakout(rule_inputs[code], hz).iloc[320:].abs().max() for code in CODES}
        for hz in HORIZONS
    }
)
after_start.index.name = "max |forecast| after the first 320 rows"
after_start.columns.name = "horizon"
after_start.round(2)

# %% [markdown]
# Reading the table (and, for the largest values, the one above it):
#
# - The largest unscaled value is 20, as the maths says. The largest scaled value equals
#   `20 x scalar` (last column) exactly, but that exact value comes from
#   the very start of each series: on the second row the window holds two prices, the price
#   is the higher or the lower of them, and the EWMA of a single value is that value. The
#   second table leaves out the first 320 rows: later in the data the largest forecasts are
#   a little below the bound, so the bound is approached but not met. Either way the rule
#   alone stays well inside the ±20 cap.
# - The mean absolute forecast of each rule sits below the target of 10 for every
#   horizon and instrument. The published scalars are close to it but the data here give a
#   somewhat smaller average. One reading is that the scalars were estimated on a
#   larger set of instruments than our two; that is a reading, not something the code or
#   the bug log states, and a target is not a promise.
# - Compare the rows within an instrument: the mean grows from the fastest to the slowest
#   horizon, and the two instruments do not grow by the same amount, so these numbers depend
#   on the data.
#
# Now the combined forecast of recipe 21, after the FDM and the cap:

# %%
result21 = run_recipe("21")
bt21 = result21.backtest
combined = pd.DataFrame(
    {
        "mean |combined forecast|": bt21.forecasts.abs().mean(),
        "max |combined forecast|": bt21.forecasts.abs().max(),
        "share of days at +-20": (bt21.forecasts.abs() >= 20 - 1e-9).mean(),
    }
)
print("IDM of the config:", config21.idm, "| rules:", len(config21.rules))
print(
    "FDM for that many rules (config table", config21.fdm_table, "):",
    get_fdm(len(config21.rules), config21.fdm_table),
    "| trend table:", get_fdm(len(config21.rules), "trend"),
)
combined.round(3)

# %% [markdown]
# The combined forecast is the average of the six rule forecasts (equal weights) times the
# FDM (03.6). It stays below the cap on every day (middle column), so in this
# recipe the ±20 cap never binds. That is consistent with scalars below 1 and with rules
# that disagree with each other on some days. The FDM printed above is the one the config gets from `fdm: auto` (the
# "combined" table, 03.6), with the trend table's value for six rules printed next to it.
# One reading is that the original's comment about "the more general" values means the
# combined table; the comment does not say.

# %% [markdown]
# ## Fast and slow breakouts
#
# A short horizon reacts quickly: a 10-day channel is exceeded often, and the forecast flips
# between positive and negative within weeks. A long horizon changes slowly. Count it. For
# each horizon of SP500: the average absolute *daily change* of the forecast (a measure of
# how much the position would churn, and so of costs), and how often it agrees in sign with
# the slowest horizon (320).

# %%
fcst = {hz: breakout(rule_inputs["SP500_micro"], hz) for hz in HORIZONS}
churn = pd.DataFrame(
    {
        "mean |daily change|": {hz: fcst[hz].diff().abs().mean() for hz in HORIZONS},
        "share of days with the same sign as horizon 320": {
            hz: float((np.sign(fcst[hz]) == np.sign(fcst[320])).mean()) for hz in HORIZONS
        },
    }
)
churn.index.name = "horizon"
churn.round(3)

# %% [markdown]
# The first column falls with the horizon: the slow rules change their mind more gently, and
# so trade less (03.2, 03.5). The second column shows the agreement in sign with the
# slowest horizon rising as the horizon gets closer to it, while the fastest horizons are
# far from always agreeing with it. Rules that agree often add less diversification (03.6),
# which is what the FDM printed above accounts for.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: a channel position by hand
#
# On `day` (below), take the **last four** SP500_micro adjusted prices ending on that day
# (`adjusted.loc[:day].iloc[-4:]`) and compute the unsmoothed channel position of the last one
# with the formula $40 (P - M)/(H - L)$ over those four prices. Set `by_hand` to it. A
# horizon of 4 has a smoothing span of $\lceil 4/4 \rceil = 1$, and an EWMA with span 1 does
# not smooth at all, so `breakout_raw(adjusted, 4)` gives the same number to check against.

# %%
adjusted = inputs["SP500_micro"].adjusted
day = pd.Timestamp("2020-04-03")
by_hand = None  # TODO: 40 * (last price - middle) / (top - bottom) over the last four prices

# %%
_checks.check_close(by_hand, float(breakout_raw(adjusted, 4).loc[day]), "by_hand")

# %% [markdown]
# ### Exercise 2: a breakout for one horizon
#
# Write your own copy of the rule for **one horizon, 80 days**, from the price alone:
# rolling top and bottom (`min_periods=1`), the channel position, a smoothing EWMA of span
# $\lceil 80/4 \rceil$, and the scalar for horizon 80 (look it up in `BREAKOUT_SCALARS`).
# Apply it to the US10 adjusted price and set `mean_abs_h80` to the mean absolute value of
# the result.

# %%
us10_adjusted = inputs["US10"].adjusted
mean_abs_h80 = None  # TODO: mean |forecast| of your own horizon-80 breakout on US10

# %%
_checks.check_close(
    mean_abs_h80,
    float(breakout(rule_inputs["US10"], 80).abs().mean()),
    "mean_abs_h80",
)

# %% [markdown]
# ### Exercise 3: the largest forecast a rule can give
#
# (The check compares your bound with the largest value in the data, which, as the tables
# above show, is met exactly only at the start of each series.)
#
# Without looking at the table: what is the largest absolute forecast a **horizon-160**
# breakout can ever produce, given what you know about the range of the unscaled value and
# the scalar for that horizon? Set `largest_h160` to it.

# %%
largest_h160 = None  # TODO: the bound on |forecast| for horizon 160

# %%
_checks.check_close(
    largest_h160,
    max(float(breakout(rule_inputs[c], 160).abs().max()) for c in CODES),
    "largest_h160",
)

# %% [markdown]
# ### Exercise 4: fast against slow
#
# For SP500_micro, set `disagree` to the *share of days* on which the horizon-10 and the
# horizon-320 forecasts have **opposite signs** (one positive and the other negative; use
# `fcst`). Count only days on which **both** forecasts have a value (drop the others
# first); the sign-agreement column of the table above counts differently, so it will not
# equal one minus your answer.

# %%
disagree = None  # TODO: share of days with one forecast positive and the other negative

# %%
_both = pd.concat([fcst[10], fcst[320]], axis=1, keys=["fast", "slow"]).dropna()
_checks.check_close(
    disagree,
    float((_both["fast"] * _both["slow"] < 0).mean()),
    "disagree",
)

# %% [markdown]
# ## The library way
#
# Recipe 21 (`ch21_breakout.yaml`): SP500_micro and US10 with equal weights, IDM from the
# config, the six breakout rules (one for each horizon), FDM `auto`, buffering. Rules are
# `{rule: breakout, horizon: N}`; the scalar is left at the published value. The comparison
# is the same two instruments with the six EWMAC speeds (03.6), made with
# `config.with_updates`.

# %%
ewmac_six = run_backtest(
    config21.with_updates(
        name="ewmac_six",
        rules=[{"rule": "ewmac", "fast_span": s} for s in EWMAC_SCALARS],
    ),
    repo,
)
print("risk target of the config:", config21.risk_target)
_helpers.show_stats(
    {
        "recipe 21 breakout (six horizons)": result21.stats["aggregate"],
        "six EWMAC speeds, same instruments": ewmac_six.stats["aggregate"],
    }
)

# %%
_helpers.show_stats(
    {
        code: {
            "breakout Sharpe": bt21.stats[code]["sharpe_ratio"],
            "EWMAC Sharpe": ewmac_six.stats[code]["sharpe_ratio"],
        }
        for code in CODES
    }
)

# %% [markdown]
# Reading these honestly:
#
# - Two instruments over one history give noisy Sharpe ratios (04.2): the gap between the
#   two rows is not evidence that breakout beats EWMAC in general. The per-instrument table
#   shows how much the ranking can differ from one market to the next.
# - Compare each `ann_std` with the risk target printed above. For breakout, a realised
#   risk below the target is consistent with the combined forecast averaging below 10 (see
#   the combined-forecast table above); this table does not prove that cause.
# - Costs are included (03.2). The fast horizons change their forecast the most (churn
#   table), so they should pay the most in trading costs; the Experiment table lets you compare the
#   Sharpe ratios of the single horizons, but does not separate out the costs.

# %% [markdown]
# ## Experiment
#
# One horizon at a time, in your own copy of the config (the package is untouched):

# %%
singles = {}
for hz in HORIZONS:
    one = run_backtest(
        config21.with_updates(name=f"breakout_{hz}", rules=[{"rule": "breakout", "horizon": hz}]),
        repo,
    )
    singles[f"horizon {hz}"] = {
        "Sharpe": one.stats["aggregate"]["sharpe_ratio"],
        "ann_std": one.stats["aggregate"]["ann_std"],
        "mean |forecast| SP500": one.forecasts["SP500_micro"].abs().mean(),
        "mean |forecast| US10": one.forecasts["US10"].abs().mean(),
    }
pd.DataFrame(singles).T.round(3)

# %% [markdown]
# Each row is a single rule with the FDM for one rule. Look at how the Sharpe ratio moves
# with the horizon, and also at how much it would change with a different history; with
# two instruments the rows are not independent experiments. Then try for yourself:
#
# - Pass a horizon outside the table in your own config (for example 50), together with an
#   explicit `scalar`. What goes wrong if you leave the scalar out?
# - Drop the three fastest horizons from `rules` and compare the aggregate row with recipe
#   21 (the FDM changes with the number of rules, so look at `get_fdm` too).
# - Plot `breakout_raw(price, 10)` and `breakout_raw(price, 320)` over a year and mark the
#   days they disagree.

# %% [markdown]
# ## Pitfalls
#
# - **The scalar is not "scale to 10" for your data.** It is a published constant; measure
#   the mean absolute forecast on your own instruments.
# - **A flat window gives `NaN`, then a held value.** Only a flat start leaves `NaN` in the
#   output; a flat stretch later is silently carried through the smoothing.
# - **Window includes today.** The channel contains the current price, which is why the
#   position is bounded and why a new high reads exactly at the top.
# - **Short horizons trade a lot.** Check costs before reading a Sharpe ratio (03.2).
# - **Noisy evidence.** Two instruments, one history.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The **breakout** forecast is the **channel position** of the price (how far it is from
#   the middle of the last N days' range, in units of the range) times 40, smoothed with an
#   EWMA of span $\lceil N/4 \rceil$, times a **breakout scalar** per horizon.
# - Before the scalar it lies between −20 and +20 by construction; with the scalars below 1
#   a single rule never reaches the ±20 cap.
# - A flat window gives 0/0 = `NaN`; the smoothing skips it and holds the previous value,
#   so only a flat start of the data leaves `NaN`.
# - Fast horizons change more day to day; neighbouring horizons mostly agree in sign.
# - Recipe 21 combines six horizons with equal weights and the FDM.
#
# ## Glossary terms
#
# - **Breakout**, **Channel**, **Channel position**, **Breakout scalar**.
# - **Mean absolute forecast**, **Forecast diversification multiplier (FDM)**,
#   **Forecast at the cap** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 21 (Strategy 21).
# - Previous: 05.7, *Cross-sectional carry*.
# - Next: 05.9, *Value* (Chapter 22).
