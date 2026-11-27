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
# # 04.3 Dynamically allocating between strategies
#
# ## Where this comes from
#
# Chapter 16 of AFTS asks: if I run two strategies, must I split my risk between them
# with a fixed 60/40, or can I shift towards whichever is doing better? Carver's
# `chapter16.py` runs a trend leg and a carry leg (the strategies of 03.6 and 04.1, on
# the S&P 500 and natural gas), measures how much the trend leg has beaten the carry leg
# over the last year, turns that into a **weight** between 0 and 1, smooths it, and uses
# it to tilt a 60/40 starting mix. In `afts3` the pieces are `allocation_weight` and
# `allocate_between_strategies`, and the whole thing is **recipe 16**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 16 (dynamic allocation between strategies) |
# | Original file | `legacy/afts_original/chapter16.py` (its `__main__` block; there is no function in it) |
# | `afts3` modules | `afts3.portfolio.allocation` (`allocation_weight`, `allocate_between_strategies`), `afts3.chapters` (recipe `16`), `afts3.backtest.engine.run_backtest` |
# | Recipe id | `16` (legs configured in `examples/configs/ch16_trend_leg.yaml` and `ch16_carry_leg.yaml`) |
# | Bug-log entries | [BUG-005](../docs/bug-log.md), [BUG-020](../docs/bug-log.md), [NOTE-009](../docs/bug-log.md) |

# %% [markdown]
# ## Why this matters
#
# "Shift money to what is working" is one of the most tempting ideas in trading, and one
# of the easiest to fool yourself with. This notebook builds the idea, then shows how a
# single missing day of delay in the original code made it look much better than it was.
# That is the main lesson: **a weight may only use information that was known when the
# trade was made.**

# %% [markdown]
# ## Learning objectives
#
# - Measure the **relative performance** of two strategies over a trailing year, in units
#   of the risk target.
# - Turn it into a weight by **clipping** and **smoothing**, and say what each step is for.
# - Explain why the weight must be **lagged** by a day, and measure what happens if it
#   is not (BUG-020), and what a wrong smoothing parameter does (BUG-005).
# - See why the two leg weights `0.6 w` and `0.4 (1 - w)` do not add up to 1 (NOTE-009).
# - Compute the allocation weight by hand for one year and match recipe 16.
#
# ## Prerequisites
#
# - Notebook 04.2 (combining trend and carry; correlation and Sharpe ratio of returns).
# - Notebook 03.6 (the trend rules) and 04.1 (the carry rules): the two legs.
# - Notebook 01.1 (Sharpe ratio, annualisation).

# %% [markdown]
# ## Intuition first
#
# ### Two legs
#
# A **leg** here is one complete strategy, run on its own with its own positions and
# costs. Recipe 16 has two:
#
# - the **trend leg**: the three EWMAC rules of 03.6 (spans 16, 32, 64);
# - the **carry leg**: the four carry rules of 04.1 (spans 5, 20, 60, 120);
#
# both trading the S&P 500 and US natural gas, with a 20% risk target. Each leg's daily
# return is a percentage of capital. Let's run the recipe once and look at what we get.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.stats import calculate_stats
from afts3.chapters import run_recipe
from afts3.portfolio.allocation import allocate_between_strategies, allocation_weight

result16 = run_recipe("16")
print(list(result16.outputs))
trend = result16.outputs["perc_return_agg_trend"]
carry = result16.outputs["perc_return_agg_carry"]
weight = result16.outputs["allocation_weight"]
RISK_TARGET = 0.20
WINDOW = 256  # business days in a year
print(f"{trend.index[0].date()} to {trend.index[-1].date()}, {len(trend)} days")

# %%
fig, ax = plt.subplots()
trend.cumsum().plot(ax=ax, label="trend leg")
carry.cumsum().plot(ax=ax, label="carry leg")
ax.set_title("Cumulative sum of daily percentage returns of each leg")
ax.set_ylabel("sum of returns (1.0 = 100% of capital)")
ax.legend()
plt.show()
_helpers.show_stats(
    {"trend leg": calculate_stats(trend), "carry leg": calculate_stats(carry)}
)

# %% [markdown]
# The two legs are not equally good on these two instruments (see the Sharpe ratios
# above; compare 04.2). A fixed split ignores that. The dynamic idea: *if one leg has
# recently done better, give it more*. Is that sensible? It is a bet that
# **performance persists**: that a strategy which did well over the last year will keep
# doing better than its sibling over the next days. Whether that bet pays is exactly what
# we will test, and as in every notebook of this book the answer comes from a backtest
# of two instruments only, so treat it as an illustration and not a result.

# %% [markdown]
# ## The maths, explained
#
# ### Step 1: relative performance
#
# On day $t$ the trend leg returned $a_t$ and the carry leg $b_t$ (daily returns as
# fractions of capital). Over the last $N = 256$ business days, the gap between the legs
# is the sum of the daily differences. Divide it by the risk target $\tau$ (here 0.20) to
# express it in **risk-target units**:
#
# $$RP_t = \frac{1}{\tau}\sum_{i=t-N+1}^{t} (a_i - b_i)$$
#
# - $a_i - b_i$: how much better trend did than carry on day $i$.
# - the sum over $N$ days: the total gap over the past year.
# - dividing by $\tau$: a leg is run at about $\tau$ of capital in annual volatility, so
#   a gap of one $\tau$ (20% of capital) in a year is a gap of "one year's typical risk".
#   $RP_t = 1$ means trend beat carry by one full risk target, $RP_t = -1$ the reverse.
#
# We call this the **relative performance**. It is a *trailing* number: it looks only at
# the past.
#
# ### Step 2: from relative performance to a weight, with clipping
#
# $$\tilde w_t = \text{clip}_{[0,\,1]}\Big(0.5 + \tfrac{RP_t}{2}\Big)$$
#
# - If the two legs did equally well, $RP = 0$ and the weight is 0.5.
# - $RP = +1$ gives $0.5 + 0.5 = 1$: all trend. $RP = -1$ gives 0: all carry.
# - **Clipping** forces the result into $[0, 1]$. Without it, a spectacular year would
#   give a weight above 1 (a negative share of the other strategy). Clipping also means
#   that beyond a gap of one risk target the weight stops reacting: it saturates.
#
# ### Step 3: smoothing
#
# The clipped weight can jump around. An **exponentially weighted moving average**
# (EWMA, as in 03.1 and 01.4) with a **span** of 30 days smooths it:
#
# $$w_t = \text{EWMA}_{\text{span}=30}\big(\tilde w_t\big)$$
#
# A span of 30 means a smoothing factor $\alpha = 2/(30 + 1)$: each new value counts for
# about 6.5% of the average. Smoothing reduces how much you trade as the weight moves.
#
# ### Step 4: lag the weight by one day
#
# $$w^{\text{used}}_t = w_{t-1}$$
#
# The weight you apply to day $t$'s returns must be one you could have known *before* day
# $t$ began, so it may use returns only up to day $t-1$. The original code did not do
# this (**BUG-020**): see below.
#
# ### Step 5: the allocated portfolio
#
# Start from a 60% trend / 40% carry mix, and tilt it with the weight:
#
# $$R_t = 0.6\, w^{\text{used}}_t\, a_t + 0.4\,\big(1 - w^{\text{used}}_t\big)\, b_t$$
#
# When $w = 1$ the carry leg is switched off and the trend leg is held at 0.6; when
# $w = 0$ the reverse, carry at 0.4. Look at the leg weights in total:
# $0.6\,w + 0.4\,(1-w)$. We tabulate that next.

# %%
leg_weights = pd.DataFrame({"w": [0.0, 0.25, 0.5, 0.6, 0.75, 1.0]})
leg_weights["trend leg weight 0.6 w"] = 0.6 * leg_weights["w"]
leg_weights["carry leg weight 0.4 (1 - w)"] = 0.4 * (1 - leg_weights["w"])
leg_weights["sum of the two"] = (
    leg_weights["trend leg weight 0.6 w"] + leg_weights["carry leg weight 0.4 (1 - w)"]
)
leg_weights.set_index("w")

# %% [markdown]
# The two leg weights add up to between 0.4 and 0.6, never to 1 (**NOTE-009**).
# The original multiplies the starting weights by $w$ and $1 - w$ and does not
# renormalise, so the leg weights add up to 0.4 to 0.6, and
# the total varies with $w$. This is "kept" in `afts3` to match the original, but you
# should know it is there: the allocated portfolio's volatility will be lower than the
# legs', and it changes over time. Sharpe ratio does not care about a constant scale,
# but the changing scale is a small distortion of its own.

# %% [markdown]
# ## Build it yourself
#
# We will build the weight for **2015**, the way recipe 16 does, step by step. First we
# pick the last business day of 2015.

# %%
date = trend.loc["2015"].index[-1]
print(date.date())

# %% [markdown]
# ### Exercise 1: the weight on one day
#
# First compute `rp_end_2015`: the relative performance $RP_t$ on that date. Use only the
# last 256 daily returns up to and including `date`: for example
# `(trend - carry).loc[:date].iloc[-WINDOW:]`, then sum and divide by `RISK_TARGET`.
#
# Then turn it into `clipped_weight_end_2015`, the clipped weight $\text{clip}_{[0,1]}(0.5
# + RP/2)$ of step 2 (not yet smoothed or lagged).

# %%
rp_end_2015 = None  # TODO: sum of the last 256 days of (trend - carry), over RISK_TARGET
clipped_weight_end_2015 = None  # TODO: 0.5 + rp / 2, forced into [0, 1]

# %%
# Independent route: pandas' rolling window over the whole history, and np.clip.
_rp_series = (trend - carry).rolling(WINDOW).sum() / RISK_TARGET
_checks.check_close(rp_end_2015, _rp_series.loc[date], "rp_end_2015")
_checks.check_close(
    clipped_weight_end_2015,
    np.clip(0.5 + _rp_series.loc[date] / 2, 0.0, 1.0),
    "clipped_weight_end_2015",
)

# %% [markdown]
# ### Exercise 2: the weight, without the lag
#
# Build `my_weight_unlagged`, a series over the whole history: the rolling 256-day sum of
# `trend - carry` divided by `RISK_TARGET` (`.rolling(WINDOW).sum()`), turned into
# $0.5 + RP/2$, clipped to `[0, 1]` (`.clip(lower=0, upper=1)`) and smoothed with
# `.ewm(span=30).mean()`. Careful: the keyword is `span=`.

# %%
my_weight_unlagged = None  # TODO: rolling sum / RISK_TARGET -> 0.5 + rp / 2 -> clip -> ewm(span=30)

# %%
_expected_unlagged = allocation_weight(trend, carry, RISK_TARGET, lag=0)
_checks.check_true(
    None
    if my_weight_unlagged is None
    else np.allclose(
        my_weight_unlagged.dropna(), _expected_unlagged.dropna(), rtol=1e-9
    ),
    "my_weight_unlagged",
    "rolling(256).sum() / 0.2, then 0.5 + rp / 2, clip(lower=0, upper=1), ewm(span=30).mean()",
)

# %% [markdown]
# ### Exercise 3: lag it
#
# `my_weight` is the weight actually applied: the unlagged weight shifted by one day
# (`.shift(1)`). Then compare 2015 with recipe 16's `weight`.

# %%
my_weight = None  # TODO: my_weight_unlagged shifted by one day

# %%
_checks.check_true(
    None
    if my_weight is None
    else np.allclose(my_weight.loc["2015"], weight.loc["2015"], rtol=1e-9),
    "my_weight",
    "use .shift(1) so that day t uses the weight known at the close of day t-1",
)

# %%
if my_weight is not None:
    fig, ax = plt.subplots()
    my_weight.loc["2015"].plot(ax=ax, label="weight on trend (by hand)")
    weight.loc["2015"].plot(ax=ax, linestyle="--", label="recipe 16")
    ax.set_title("Allocation weight on the trend leg, 2015")
    ax.set_ylabel("w")
    ax.legend()
    plt.show()

# %% [markdown]
# ### Exercise 4: the total weight of the two legs
#
# The two leg weights add up to $0.6\,w + 0.4\,(1 - w)$. Set `smallest_total_at_w` to the
# value of $w$ in $[0, 1]$ where that total is smallest, and `can_reach_one` to `True` or
# `False`: can the total ever reach 1 for some $w$ in $[0, 1]$? (Try a few values of $w$, or
# look at the table above.)

# %%
smallest_total_at_w = None  # TODO: the w in [0, 1] where 0.6 w + 0.4 (1 - w) is smallest
can_reach_one = None  # TODO: True or False

# %%
_grid = np.linspace(0, 1, 101)
_totals = 0.6 * _grid + 0.4 * (1 - _grid)
_checks.check_close(smallest_total_at_w, _grid[_totals.argmin()], "smallest_total_at_w")
_checks.check_true(
    None if can_reach_one is None else can_reach_one == bool((_totals >= 1).any()),
    "can_reach_one",
    "the total is 0.4 + 0.2 w: what are its smallest and largest values on [0, 1]?",
)

# %% [markdown]
# ### Exercise 5: the allocated returns
#
# Build `my_allocated`: $0.6\,w\,a + 0.4\,(1-w)\,b$ using your lagged `my_weight`, the
# `trend` returns and the `carry` returns. Compare with recipe 16's
# `perc_return_allocated`.

# %%
my_allocated = None  # TODO: trend * 0.6 * my_weight + carry * 0.4 * (1 - my_weight)

# %%
_checks.check_true(
    None
    if my_allocated is None
    else np.allclose(
        my_allocated.dropna(),
        result16.outputs["perc_return_allocated"].dropna(),
        rtol=1e-9,
    ),
    "my_allocated",
    "trend * 0.6 * weight + carry * 0.4 * (1 - weight)",
)

# %% [markdown]
# ## The library way
#
# The recipe is exactly the three calls we just did by hand
# (`afts3.chapters._run_chapter16`):
#
# ```python
# trend = run_backtest(load_config(CONFIG_DIR / "ch16_trend_leg.yaml"), repo)
# carry = run_backtest(load_config(CONFIG_DIR / "ch16_carry_leg.yaml"), repo)
# weight = allocation_weight(trend.portfolio_returns, carry.portfolio_returns, risk_target)
# allocated = allocate_between_strategies(trend.portfolio_returns, carry.portfolio_returns, weight)
# ```
#
# Each leg is a normal backtest (costs charged, positions buffered; see 03.2 and 03.5).
# Only the allocation sits outside the engine: it works on returns, not positions.
#
# ### The weight through time
#
# How much of the time is the weight at its limits, where the clipping of step 2 bites?

# %%
raw_weight = 0.5 + (trend - carry).rolling(WINDOW).sum() / RISK_TARGET / 2
raw_weight = raw_weight.dropna()
print(f"days with raw weight above 1: {(raw_weight > 1).mean():.1%}")
print(f"days with raw weight below 0: {(raw_weight < 0).mean():.1%}")
print(f"days with raw weight inside [0, 1]: {raw_weight.between(0, 1).mean():.1%}")

fig, ax = plt.subplots()
weight.plot(ax=ax, label="smoothed, lagged weight on trend")
ax.axhline(0.5, color="black", linewidth=0.8)
ax.set_title("Allocation weight on the trend leg")
ax.set_ylabel("w")
ax.legend()
plt.show()

# %% [markdown]
# ## A tour of the two bugs
#
# ### BUG-020: using today's return to size today's weight
#
# In the original, the line that builds the weight ends on day $t$ and is multiplied by
# day $t$'s return without a shift. The weight of day $t$ therefore contains $a_t$ and
# $b_t$ themselves. If trend had a great day, the weight moves towards trend *on that
# very day*, and the great day is then multiplied by the bigger trend weight. A real
# trader cannot do this: the closing return is not known until the close, and the weight
# would have to be set before. This is **look-ahead**: using information from the future
# of the decision.
#
# We can measure it. If the weight reacts to the same-day difference of the legs, then
# the daily change in the weight correlates with today's gap $a_t - b_t$:

# %%
gap = trend - carry
weight_today = allocation_weight(trend, carry, RISK_TARGET, lag=0)
weight_lagged = allocation_weight(trend, carry, RISK_TARGET, lag=1)
print(
    "correlation of the weight's daily change with today's gap, lag=0:",
    round(weight_today.diff().corr(gap), 3),
)
print(
    "correlation of the weight's daily change with today's gap, lag=1:",
    round(weight_lagged.diff().corr(gap), 3),
)

# %% [markdown]
# With `lag=0` the weight clearly reacts to the return it is about to be multiplied by;
# with `lag=1` it does not (the weight of day $t$ cannot know day $t$). Does it matter to
# the result? Let us build the portfolio both ways. We also build the original's other
# error, **BUG-005**: `ewm(30)` in pandas means `com=30`, a *centre of mass*, not a span.
# The relation is $\text{span} = 2\,\text{com} + 1$, so the original smooths with a span of
# 61 days, about twice as slowly as Carver's formula (and comment) says.

# %%
com = (0.5 + gap.rolling(WINDOW).sum() / RISK_TARGET / 2).clip(0, 1)
weight_com30_lag0 = com.ewm(com=30).mean()  # the original: ewm(30), no shift
weight_com30_lag1 = com.ewm(com=30).mean().shift(1)  # BUG-005 only


def allocated_with(w: pd.Series) -> pd.Series:
    return allocate_between_strategies(trend, carry, w)


variants = {
    "static 60/40": 0.6 * trend + 0.4 * carry,
    "recipe 16 (span 30, lag 1)": allocated_with(weight_lagged),
    "BUG-020 only (span 30, lag 0)": allocated_with(weight_today),
    "BUG-005 only (com 30, lag 1)": allocated_with(weight_com30_lag1),
    "both bugs (com 30, lag 0)": allocated_with(weight_com30_lag0),
}
comparison = pd.DataFrame(
    {
        name: {
            "Sharpe ratio": calculate_stats(r.dropna())["sharpe_ratio"],
            "annualised mean": calculate_stats(r.dropna())["ann_mean"],
            "max drawdown": calculate_stats(r.dropna())["max_drawdown"],
        }
        for name, r in variants.items()
    }
).T
comparison.round(4)

# %% [markdown]
# Reading the table honestly:
#
# - Removing the same-day look-ahead (lag 1) lowers the Sharpe ratio compared with
#   `lag=0`: the difference between "BUG-020 only" and "recipe 16" is the gain that came
#   from knowing the day's return before the weight was chosen. That gain is not
#   available to a real trader.
# - The smoothing matters too, in the other direction: the slower `com=30` smoothing
#   (a span of 61) scores a little higher than span 30 at the same lag. Both effects are
#   small, and neither is a reason to prefer a setting: pick smoothing for how much you
#   trade, not for the backtest.
# - The **original** code ran `lag=0` *and* `com=30` *and* (BUG-004) a carry leg with its
#   own smoothing bug. The "both bugs" row reproduces the first two on the corrected
#   legs; the original script's own output, recorded in the bug log (BUG-020), is higher
#   still; most likely the rest of the gap is BUG-004's carry leg, though we have not
#   isolated it here. Recipe 16 is the only row without look-ahead.
# - Notice the **static 60/40** row. The dynamic version has a lower Sharpe ratio than not
#   allocating at all in this sample (and a smaller drawdown, partly because of
#   NOTE-009's lower risk, see below). Both the static and the dynamic mixes come from
#   two instruments and a single history; the differences are inside the noise (04.2),
#   and we have not subtracted anything for the weight's own turnover.
#
# What about the effect of NOTE-009? Compare the realised risk of the allocated portfolio
# with the legs:

# %%
risk = pd.Series(
    {
        "trend leg": trend.std() * np.sqrt(256),
        "carry leg": carry.std() * np.sqrt(256),
        "static 60/40": variants["static 60/40"].std() * np.sqrt(256),
        "recipe 16 allocated": variants["recipe 16 (span 30, lag 1)"].dropna().std()
        * np.sqrt(256),
    },
    name="annualised standard deviation",
)
risk.round(4)

# %% [markdown]
# The allocated portfolio's risk is well below each leg's because the
# leg weights sum to between 0.4 and 0.6 (NOTE-009). Nothing is wrong with the arithmetic;
# it is simply not "risk neutral" to the legs. If you want a mix that holds the full
# risk, divide by $0.6\,w + 0.4\,(1-w)$, or choose weights that sum to 1 from the start.
# Because Sharpe ratio is a ratio, the scale itself does not change it, but a scale that
# moves with $w$ does.

# %% [markdown]
# ## Experiment
#
# - Change the trailing window: `allocation_weight(trend, carry, 0.2, window=128)` and
#   `window=512`. Does the Sharpe ratio change a lot? If a shorter window "wins", ask
#   whether you picked it because it won (overfitting, 00.4).
# - Change the smoothing: `smooth_span=5` and `smooth_span=120`. How does the weight's
#   daily change (`weight.diff().abs().mean()`) look?
# - Fix NOTE-009 yourself: define `renormalised = allocated / (0.6 * w + 0.4 * (1 - w))`.
#   What happens to the realised risk and to the Sharpe ratio?
# - Try `lag=2` or `lag=5`: a weight that is stale by more days. Does the result move
#   much, or is the lag-0 gain a one-day effect?

# %% [markdown]
# ## Pitfalls
#
# - **Look-ahead (BUG-020).** Any signal derived from a window that includes today must
#   be shifted before it is traded. A cheap check: does the signal's change correlate
#   with today's return? If so, be suspicious.
# - **`ewm(30)` is not span 30 (BUG-005).** Always write `span=`, `com=` or `alpha=`
#   by name. The pandas default for the first positional argument is `com`.
# - **Leg weights that do not sum to 1 (NOTE-009).** The portfolio's risk is lower than
#   you think and changes with the weight.
# - **Performance chasing.** The weight is a bet that last year's winner keeps winning.
#   Over short windows relative performance is mostly noise, and a trailing-year
#   difference of two 2-instrument strategies is very noisy.
# - **Reading a small Sharpe ratio difference as skill.** Differences of the size
#   between the variants in the table above are inside the noise of a backtest of two
#   instruments (the sample length is printed at the top of this notebook).
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The allocation weight is $\text{clip}_{[0,1]}(0.5 + RP/2)$ smoothed by an EWMA of span
#   30 and lagged by a day, where $RP$ is the trailing-year gap between the legs in
#   risk-target units.
# - The lag is not optional: using the same day's returns (BUG-020) produced a better
#   backtest than one without look-ahead.
# - `ewm(30)` meant `com=30`, a span of 61 days (BUG-005); the port uses `span=30`.
# - The leg weights `0.6 w` and `0.4 (1 - w)` sum to 0.4 to 0.6, so the portfolio carries
#   less risk than its legs (NOTE-009, kept).
# - In this sample, honest dynamic allocation did not clearly beat the static 60/40.
#
# ## Glossary terms
#
# - **Allocation weight**, **relative performance**, **leg**.
# - **Clipping**, **look-ahead (bias)**, **centre of mass (`com`)**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 16.
# - The bug log entries BUG-005, BUG-020 and NOTE-009 in `docs/bug-log.md`.
# - Next: 05.1, *Adjusted trend* (the first notebook of Part V, *Improving forecasts*).
