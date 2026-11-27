# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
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
# # 01.4 Estimating volatility that changes
#
# ## Where this comes from
#
# Strategy 3 of AFTS: the same risk targeting as Strategy 2, but with a volatility
# estimate that is updated every day. Carver's `chapter3.py` blends a fast-moving
# **exponentially weighted** volatility with its own 10-year average; in `afts3` the
# estimate is `blended_vol` and the strategy is **recipe 3**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 3 (Strategy 3: buy and hold with variable risk scaling) |
# | Original file | `legacy/afts_original/chapter3.py` (`calculate_variable_standard_deviation_for_risk_targeting`, class `standardDeviation`, `calculate_position_series_given_variable_risk`) |
# | `afts3` modules | `afts3.risk.volatility` (`blended_vol`, `VolEstimate`), `afts3.risk.sizing.position_variable_risk` |
# | Recipe id | `3` |

# %% [markdown]
# ## Why this matters
#
# Markets have calm years and storms. If your position size ignores that, your account is
# far riskier than you planned exactly when markets are most dangerous; a volatility
# estimate that adapts keeps your risk close to the level you chose.

# %% [markdown]
# ## Learning objectives
#
# - Show with data that volatility comes in clusters.
# - Explain how an **EWMA** volatility weights recent days, derive its weights, and compute
#   its **half-life**.
# - Explain why Carver blends the EWMA estimate with its 10-year average.
# - Implement the blended volatility estimate in pandas and match `blended_vol`.
# - Size positions with a changing volatility (recipe 3) and compare its realised risk with
#   recipe 2.
#
# ## Prerequisites
#
# - Notebook 00.1 (the `ewm` average and $\alpha = 2/(\text{span}+1)$).
# - Notebook 01.3 (the position-sizing formula and recipe 2).

# %% [markdown]
# ## Intuition first
#
# ### Volatility clusters
#
# Big moves tend to follow big moves, and quiet days follow quiet days. The *direction* of
# tomorrow's move is close to unpredictable, but its *size* is not. You can see this by
# comparing two **autocorrelations** (the correlation of a series with itself one day
# earlier; 0 means "yesterday tells you nothing about today"):

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.chapters import run_recipe
from afts3.constants import BUSINESS_DAYS_IN_YEAR, ROOT_BDAYS_INYEAR
from afts3.data.parquet import ParquetRepository
from afts3.risk.sizing import position_variable_risk
from afts3.risk.volatility import blended_vol, percentage_returns

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro").dropna()
adjusted, current = prices["adjusted"], prices["current"]
multiplier = repo.catalogue().get("SP500_micro").multiplier
fx = pd.Series(1.0, index=prices.index)
returns = percentage_returns(adjusted, current)

print(f"autocorrelation of returns:      {returns.autocorr():+.3f}")
print(f"autocorrelation of |returns|:    {returns.abs().autocorr():+.3f}")

# %% [markdown]
# Returns themselves are almost uncorrelated from one day to the next, but their **sizes**
# (absolute values, `abs()`) are clearly positively correlated. A plot of 30-day
# volatility over time makes the same point: long calm stretches, then sudden storms
# (1987, 2000–2002, 2008, 2020) that fade over weeks or months.

# %%
ax = (returns.rolling(30).std() * ROOT_BDAYS_INYEAR).plot(
    title="SP500_micro: 30-day volatility (annualised)"
)
ax.set_ylabel("volatility")
plt.show()

# %% [markdown]
# ### Three ways to estimate today's volatility
#
# 1. **A fixed number** (recipe 2): simple, but wrong most of the time.
# 2. **A moving window**, such as the standard deviation of the last 30 days: every day in
#    the window counts equally, and a crash drops out of the estimate all at once 30 days
#    later, giving a sudden jump in your position for no new reason.
# 3. **An exponentially weighted moving average (EWMA)**: every past day counts, but
#    weights fade smoothly with age, so recent days matter most and nothing ever drops out
#    abruptly. Carver uses a **span** of 32 days.
#
# ### Why blend with the long run?
#
# Volatility also **mean-reverts**: storms calm down and calm periods end, so it tends to
# drift back towards its long-run level. The EWMA alone is noisy and over-reacts to the
# last few weeks. Carver's estimate therefore mixes 70% of the EWMA with 30% of the
# average EWMA over the last 10 years: mostly responsive, partly anchored.

# %% [markdown]
# ## The maths, explained
#
# ### EWMA weights
#
# From notebook 00.1, an EWMA updates each day by moving a fraction $\alpha$ of the way
# towards the new value:
#
# $$m_t = \alpha\, y_t + (1-\alpha)\, m_{t-1}, \qquad \alpha = \frac{2}{\text{span}+1}$$
#
# ($y_t$ is today's value, $m_t$ today's average.) Substitute the same rule for $m_{t-1}$,
# then for $m_{t-2}$, and so on:
#
# $$m_t = \alpha y_t + \alpha(1-\alpha) y_{t-1} + \alpha(1-\alpha)^2 y_{t-2} + \dots
#   = \sum_{k=0}^{\infty} w_k\, y_{t-k}, \qquad w_k = \alpha (1-\alpha)^k$$
#
# - $k$: how many days ago the value was observed (0 is today).
# - $w_k$: the weight on that day. Each day back multiplies the weight by $(1-\alpha)$,
#   a number a little below 1, so weights fade **geometrically**.
#
# The weights add up to 1, so $m_t$ is a proper average. This uses the sum of a geometric
# series, $1 + q + q^2 + \dots = 1/(1-q)$ for $0 \le q < 1$, with $q = 1-\alpha$:
#
# $$\sum_{k=0}^{\infty} \alpha(1-\alpha)^k = \alpha \times \frac{1}{1-(1-\alpha)} = 1$$
#
# ### Half-life
#
# How many days until a return's weight has halved? Solve $(1-\alpha)^h = \tfrac12$ by
# taking logarithms of both sides:
#
# $$h = \frac{\ln(1/2)}{\ln(1-\alpha)}$$
#
# For span 32, $\alpha = 2/33 \approx 0.061$ and $h \approx 11$ trading days, a bit over
# two weeks. A return from two months ago (about 44 trading days, four half-lives) carries
# only about $1/16$ of today's weight.
#
# ### From average to volatility
#
# The EWMA **volatility** applies the same weights to squared deviations from the
# (weighted) mean and takes the square root: a weighted standard deviation. pandas does
# this in `returns.ewm(span=32).std()`, including a small correction for the first few
# days, when there is little history, and for the bias of estimating the mean from the
# same data. We annualise with $\sqrt{256} = 16$:
#
# $$\sigma^{\text{EWMA}}_t = 16 \times \text{EWMA standard deviation of } r_t
#   \text{ (span 32)}$$
#
# ### The blend
#
# $$\bar\sigma_t = \text{average of } \sigma^{\text{EWMA}} \text{ over the last }
#   10 \times 256 = 2{,}560 \text{ days}$$
#
# $$\sigma_t = 0.3\,\bar\sigma_t + 0.7\,\sigma^{\text{EWMA}}_t$$
#
# - $\bar\sigma_t$ ("sigma bar"): the long-run average. In the first ten years of data
#   there are fewer than 2,560 days, so it averages whatever history exists so far.
# - $\sigma_t$: the blended estimate used for sizing on day $t$.
#
# ### The position
#
# The formula of notebook 01.3, with $\sigma_t$ in place of a fixed $\sigma$:
#
# $$N_t = \frac{C \times \tau}{M \times p_t \times x_t \times \sigma_t}$$
#
# Every input on the right is known at the close of day $t$, so the position can be set
# then and held into day $t+1$. There is no look-ahead, unlike recipe 2.
#
# Let's check the weights numerically: the explicit weighted sum of the last 1,000 returns
# matches pandas' EWMA mean.

# %%
alpha = 2 / (32 + 1)
recent = returns.iloc[-1000:]
weights = (1 - alpha) ** np.arange(len(recent))[::-1]  # today's return gets (1-alpha)^0
manual = (weights * recent).sum() / weights.sum()
print(f"weighted sum by hand: {manual:.10f}")
print(f"pandas ewm mean:      {returns.ewm(span=32).mean().iloc[-1]:.10f}")

# %% [markdown]
# (We divide by the sum of the weights because we only used 1,000 of them; the weights
# older than that are smaller than $10^{-26}$ and change nothing.)

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: alpha for span 32
#
# Compute $\alpha$ for a span of 32.

# %%
my_alpha = None  # TODO: 2 / (span + 1)

# %%
# Reference: one EWMA step from 0 towards 1 moves exactly alpha of the way.
_checks.check_close(
    my_alpha,
    pd.Series([0.0, 1.0]).ewm(span=32, adjust=False).mean().iloc[-1],
    "my_alpha",
)

# %% [markdown]
# ### Exercise 2: the half-life
#
# Using your $\alpha$, compute the half-life $h$ in trading days. Hint: `np.log`.

# %%
half_life = None  # TODO: log(1/2) / log(1 - alpha)

# %%
_alpha = pd.Series([0.0, 1.0]).ewm(span=32, adjust=False).mean().iloc[-1]
_checks.check_close(half_life, np.log(0.5) / np.log(1 - _alpha), "half_life")

# %% [markdown]
# ### Exercise 3: the EWMA volatility
#
# Build `ewma_vol`: the EWMA standard deviation of the daily `returns` with span 32,
# annualised. Hint: `returns.ewm(span=32).std()` (always name the `span=` argument;
# see Pitfalls). The check compares the whole series.

# %%
ewma_vol = None  # TODO: annualised EWMA standard deviation, span 32

# %%
# Reference: blended_vol with no weight on the long run is the pure EWMA volatility.
_checks.check_close(
    ewma_vol, blended_vol(adjusted, current, long_run_weight=0.0).values, "ewma_vol"
)

# %% [markdown]
# ### Exercise 4: the blended volatility
#
# Now build `my_blended_vol`:
#
# 1. the long-run average: the rolling mean of `ewma_vol` over
#    `10 * BUSINESS_DAYS_IN_YEAR` days, using as many days as are available at the start
#    (`min_periods=1`);
# 2. the blend: 0.3 × long-run + 0.7 × `ewma_vol`.

# %%
my_blended_vol = None  # TODO: 0.3 * rolling 10-year mean of ewma_vol + 0.7 * ewma_vol

# %%
_checks.check_close(
    my_blended_vol, blended_vol(adjusted, current).values, "my_blended_vol"
)

# %% [markdown]
# ## The library way
#
# `blended_vol(adjusted, current)` returns a `VolEstimate`: the volatility series in
# `.values`, plus what is needed to convert it to other units. `.daily_price_terms()`
# gives the daily volatility in **price points** ($\sigma_t \times p_t / 16$), which is
# what `position_variable_risk` uses (it multiplies back by 16). Keyword arguments
# (`span`, `long_run_years`, `long_run_weight`) let you change the recipe.

# %%
vol = blended_vol(adjusted, current)
position = position_variable_risk(100_000, 0.2, fx, multiplier, vol)
print(f"latest blended vol: {vol.values.iloc[-1]:.1%}")
print(f"latest position:    {position.iloc[-1]:.2f} contracts")

# %%
ax = vol.values.plot(label="blended (recipe 3)")
(returns.ewm(span=32).std() * ROOT_BDAYS_INYEAR).plot(ax=ax, alpha=0.5, label="EWMA only")
ax.set_title("SP500_micro volatility estimates")
ax.set_ylim(0, 0.8)
ax.legend()
plt.show()

# %% [markdown]
# The blended estimate follows the EWMA but never strays as far: it falls less in calm
# years and rises a little less in crises. (The October 1987 peak, above 100%, is off the
# chart.)
#
# `run_recipe("3")` runs Strategy 3 with capital 100,000 and $\tau = 0.2$. Compare its
# realised risk with recipe 2's:

# %%
result3 = run_recipe("3")
result2 = run_recipe("2")
print("recipe 3 outputs:", list(result3.outputs))
rolling = pd.DataFrame(
    {
        "recipe 2 (fixed vol)": result2.outputs["perc_return"],
        "recipe 3 (blended vol)": result3.outputs["perc_return"],
    }
).rolling(BUSINESS_DAYS_IN_YEAR).std() * ROOT_BDAYS_INYEAR
ax = rolling.plot(title="Realised volatility, rolling 1 year")
ax.axhline(0.2, color="black", linestyle="--", label="target 20%")
ax.legend()
plt.show()

# %%
_helpers.show_stats(
    {
        "recipe 2 (fixed vol)": result2.stats["daily"],
        "recipe 3 (blended vol)": result3.stats["daily"],
    }
)

# %% [markdown]
# Recipe 3's yearly risk stays much closer to 20% (roughly between 13% and 32%, compared
# with roughly 5% to 39% for recipe 2), and its average volatility is almost exactly on
# target. The Sharpe ratios are similar (recipe 3's is slightly higher): here, adapting to volatility mainly made the
# *risk* more predictable. It does not prevent losses: the position is cut only *after*
# volatility has risen, so a crash that starts on a calm day (like 19 October 1987) still
# hits a full-sized position.

# %% [markdown]
# ## Experiment
#
# - Try `span=16` and `span=64` in `blended_vol`. How much more or less does the position
#   change from day to day? (Notebook 01.5 measures this as turnover.)
# - Set `long_run_weight=0.0` and `long_run_weight=0.6`. How does the rolling realised
#   risk change?
# - `blended_vol(adjusted, current, use_perc_returns=False, annualise=False)` measures
#   volatility in daily price points instead. Compare `.daily_price_terms()` of both
#   versions: they are close on recent dates, but over the whole history the price-point
#   version is usually lower. Why? (Hint: its 10-year average mixes in years when the
#   price, and so a typical move in points, was much smaller.)
# - Estimate the blended volatility of `GAS_US`. How does it compare with the S&P 500's?

# %% [markdown]
# ## Pitfalls
#
# - **`ewm(32)` is not `ewm(span=32)`.** The first positional argument of pandas' `ewm` is
#   the *centre of mass*, not the span; `ewm(32)` is equivalent to a span of 65. This exact
#   slip appears in several of Carver's later scripts (BUG-004 to BUG-006 in
#   `docs/bug-log.md`). Always write `span=` explicitly.
# - **Mixing units.** `vol.values` is a yearly fraction of price; `.daily_price_terms()` is
#   daily price points. Feeding one where the other is expected is off by a factor of
#   16 times the price.
# - **The start-up period.** In the first weeks of data the EWMA rests on very few
#   returns; in the first ten years the long-run average is shorter than ten years.
# - **Expecting protection from crashes.** A volatility estimate reacts to what has
#   happened; it does not forecast the next shock.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Volatility clusters and mean-reverts, so the estimate should change over time.
# - EWMA weights are $\alpha(1-\alpha)^k$, adding up to 1; span 32 gives
#   $\alpha \approx 0.061$ and a half-life of about 11 days.
# - Carver's estimate: $0.3 \times$ the 10-year average of the EWMA volatility plus
#   $0.7 \times$ the EWMA volatility (`blended_vol`).
# - Recipe 3 sizes with $\sigma_t$ every day; its realised risk is far closer to target
#   than recipe 2's.
#
# ## Glossary terms
#
# - **Autocorrelation**: correlation of a series with its own past values.
# - **Volatility clustering**: big moves tend to follow big moves.
# - **Mean reversion**: drifting back towards a long-run average.
# - **Half-life**: time for an EWMA weight to fall by half.
# - **Span** and **centre of mass**: two ways of setting how fast an EWMA forgets.
# - **Blended volatility**: Carver's mix of EWMA and long-run volatility.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 3 (Strategy 3).
# - pandas documentation for `DataFrame.ewm` (the `span`, `com`, `halflife` and `adjust`
#   arguments).
# - Next: notebook 01.5, *Position sizing, minimum capital and turnover*.
