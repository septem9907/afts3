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
# # 03.1 Trend filter: long only
#
# ## Where this comes from
#
# Strategy 5 of AFTS: hold the risk-targeted position of Part I only while the market is
# trending up, and nothing otherwise. Carver's `chapter5.py` measures the trend with the
# difference of two moving averages (`ewmac`); in `afts3` this is
# `afts3.forecasts.rules.trend` and the strategy is **recipe 5**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 5 (Strategy 5: slow trend following, long only) |
# | Original file | `legacy/afts_original/chapter5.py` (`ewmac`, `calculate_position_with_trend_filter_applied`) |
# | `afts3` modules | `afts3.forecasts.rules.trend` (`ewmac`, `trend_filter_position`), `afts3.backtest.engine.run_backtest` |
# | Recipe id | `5` |

# %% [markdown]
# ## Why this matters
#
# Buy and hold sits through every crash. A simple rule that steps aside when prices have
# been falling is the oldest idea in systematic trading, and the first step from "owning
# a market" to "trading a strategy".

# %% [markdown]
# ## Learning objectives
#
# - Explain what a **trend** is and how a **moving average crossover** detects one.
# - Compute the **EWMAC** (exponentially weighted moving average crossover) 16/64 of a
#   price in pandas and match `ewmac`.
# - Turn it into a **long-only trend filter**: hold the average position when the trend is
#   up, nothing when it is down.
# - Run recipe 5 and compare it with buy and hold (recipe 4), honestly.
#
# ## Prerequisites
#
# - Notebook 00.1 (the EWMA and its span) and 01.4 (EWMA weights).
# - Notebook 01.5 (the **average position**: the risk-targeted position you would hold on
#   average). Recipe 4 holds two instruments at once; portfolios are covered properly in
#   Part II (notebook 02.1). Here you only need to know that recipe 4 holds
#   the average position of `SP500_micro` and `US10` all the time.

# %% [markdown]
# ## Intuition first
#
# ### What is a trend?
#
# A **trend** is a persistent drift in one direction: prices that have been rising for
# months keep rising a little more often than chance would suggest, and the same for
# falling prices. This is an observed tendency across many markets over many decades
# (often called **momentum**), not a law of nature: it can disappear for years, and on any
# single instrument it is weak.
#
# **Trend following** means betting that recent drifts continue. A **long-only trend
# filter** is the most cautious version: be long when the trend is up, hold nothing (be
# **flat**) when it is down. You never bet on prices falling; you just step aside.
#
# ### Spotting a trend with two averages
#
# Daily prices are noisy, so we smooth them with moving averages. Recall from 00.1 that an
# **EWMA** (exponentially weighted moving average) with a short span follows prices
# closely, and one with a long span moves slowly. Compare them:
#
# - If the **fast** average (span 16) is **above** the **slow** one (span 64), recent
#   prices are higher than older prices: the trend is up (**bullish**).
# - If it is below, the trend is down (**bearish**).
#
# The point where the two lines cross is a **crossover**. Let's look at the 2007–2009
# financial crisis.

# %%
import matplotlib.pyplot as plt
import pandas as pd

from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.trend import ewmac, trend_filter_position

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro").dropna()
adjusted = prices["adjusted"]

window = slice("2007-01-01", "2010-12-31")
fast = adjusted.ewm(span=16, min_periods=2).mean()
slow = adjusted.ewm(span=64, min_periods=2).mean()

fig, ax = plt.subplots()
adjusted.loc[window].plot(ax=ax, color="grey", alpha=0.6, label="adjusted price")
fast.loc[window].plot(ax=ax, label="fast EWMA (span 16)")
slow.loc[window].plot(ax=ax, label="slow EWMA (span 64)")
bearish = (fast - slow).loc[window] < 0
ax.fill_between(
    bearish.index, *ax.get_ylim(), where=bearish.values, color="red", alpha=0.08,
    label="bearish (fast below slow)",
)
ax.set_title("SP500_micro, 2007-2010: two moving averages")
ax.legend()
plt.show()

# %% [markdown]
# The fast line dropped below the slow one in November 2007 and, apart from a short
# up-trend in spring 2008, stayed below until April 2009: a long-only filter would have
# been flat through most of the crash. Notice too that the
# filter is **late**: it turns bearish only after prices have already fallen for a while,
# and bullish again only after they have recovered for a while. That delay is the price of
# smoothing out noise, and it is called **lag**.
#
# Notice the short red slivers in 2010 (two or three weeks each in February and August):
# the trend flipped briefly and flipped back. Such false alarms are called **whipsaws**;
# each one costs you a sell and a buy back for nothing. Over the whole history the sign of
# the EWMAC 16/64 of the S&P 500 changes about four times a year.

# %% [markdown]
# ## The maths, explained
#
# Write $p_t$ for the back-adjusted price on day $t$ (notebook 00.2) and $\text{EWMA}_n(p)_t$
# for its EWMA with span $n$ (weights $\alpha(1-\alpha)^k$, $\alpha = 2/(n+1)$, notebook
# 01.4). The **EWMAC** with fast span 16 and slow span 64 is
#
# $$\text{EWMAC}_t = \text{EWMA}_{16}(p)_t - \text{EWMA}_{64}(p)_t$$
#
# - It is measured in **price points** (index points for the S&P 500), so its size cannot
#   be compared between instruments yet; notebook 03.4 fixes that. Here only its **sign**
#   matters.
# - Carver always uses a slow span **four times** the fast span (16 and 64 here).
# - `min_periods=2` in pandas means the average is `NaN` until there are two prices.
#
# Write $A_t$ for the average position (in contracts) from Part I. The **long-only trend
# filter** position is
#
# $$N_t = \begin{cases} A_t & \text{if } \text{EWMAC}_t \ge 0 \text{ (or not yet known)}\\
#   0 & \text{if } \text{EWMAC}_t < 0 \end{cases}$$
#
# As always, the position set at the close of day $t$ earns the price change of day $t+1$
# (notebook 01.2), so the rule uses only information available at the time.
#
# Why use the **adjusted** price? Because its changes are the real gains and losses of
# holding the futures (notebook 00.2). The raw price of the current contract jumps at every
# roll, which would create fake trends.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the EWMAC
#
# Build `my_ewmac`, the fast EWMA (span 16) minus the slow EWMA (span 64) of `adjusted`,
# each with `min_periods=2`. Always name the `span=` argument (notebook 01.4, Pitfalls).

# %%
my_ewmac = None  # TODO: adjusted.ewm(span=16, ...).mean() minus the span-64 version

# %%
_checks.check_close(my_ewmac, ewmac(adjusted, 16, 64), "my_ewmac")

# %% [markdown]
# ### Exercise 2: how often is the filter long?
#
# Count the number of days on which the EWMAC 16/64 of `SP500_micro` is **strictly
# positive** (the trend is up). Hint: `(series > 0).sum()`. You can use `ewmac(adjusted)`
# if you did not finish Exercise 1.

# %%
days_long = None  # TODO: number of days with EWMAC > 0

# %%
_checks.check_close(days_long, int((ewmac(adjusted) > 0).sum()), "days_long")

# %% [markdown]
# ### Exercise 3: the long-only position
#
# Below is recipe 5's average position for `SP500_micro` (`average`). Build
# `my_filtered`: a copy of `average` that is set to 0 on every day where the EWMAC is
# negative. Hint: `average.where(condition, 0)` keeps values where `condition` is true and
# puts 0 elsewhere; be careful that days where the EWMAC is `NaN` keep the average position.

# %%
result5 = run_recipe("5")
average = result5.outputs["average_position__sp500"].reindex(adjusted.index)

# %%
my_filtered = None  # TODO: average, but 0 where ewmac(adjusted) < 0

# %%
_checks.check_close(
    my_filtered,
    trend_filter_position(adjusted, average, long_short=False),
    "my_filtered",
)

# %% [markdown]
# ### Exercise 4: the bond market
#
# What **fraction** of days (a number between 0 and 1) is the EWMAC 16/64 of `US10`
# strictly positive? Use all days of the `US10` price history. Hint: the mean of a
# true/false series is the fraction of trues.

# %%
us10_adjusted = repo.daily_prices("US10")["adjusted"]
us10_frac_long = None  # TODO: fraction of days with EWMAC(us10_adjusted) > 0

# %%
_checks.check_close(
    us10_frac_long, float((ewmac(us10_adjusted) > 0).mean()), "us10_frac_long"
)

# %% [markdown]
# For the S&P 500 the filter is long about 70% of the time and for US 10-year bonds about
# 63%: both markets rose over most of 1982–2022, so up-trends dominate.

# %% [markdown]
# ## The library way
#
# `ewmac(adjusted, fast_span, slow_span)` returns the crossover and
# `trend_filter_position(adjusted, average_position, long_short=False)` applies the
# filter. Recipe 5 (`examples/configs/ch05_trend_filter_long_only.yaml`) runs it on a
# two-instrument portfolio with capital 1,000,000, the same settings as Carver's
# `chapter5.py`; it is recipe 4's buy and hold with the filter switched on via
# `forecast_mode: trend_filter_long_only`. Recipe 5 also charges trading costs, the
# subject of the next notebook (recipe 4 does not, but its costs would be tiny).

# %%
result4 = run_recipe("4")
_helpers.show_stats(
    {
        "buy and hold (recipe 4)": result4.stats["aggregate"],
        "long-only filter (recipe 5)": result5.stats["aggregate"],
    }
)

# %%
cumulative = pd.DataFrame(
    {
        "buy and hold (recipe 4)": result4.outputs["perc_return_agg"],
        "long-only filter (recipe 5)": result5.outputs["perc_return_agg"],
    }
).cumsum()
ax = cumulative.plot(title="Cumulative (summed) returns, SP500_micro + US10")
ax.set_ylabel("sum of daily returns")
plt.show()

# %% [markdown]
# What the table shows (for the two-instrument portfolio, 1982–2022):
#
# - The filter **earns less** in total (average return about 13% a year against about 16%):
#   it is out of the market roughly a third of the time, and these markets mostly rose.
# - It is **much less risky**: lower volatility, and its maximum drawdown (summed returns,
#   notebook 01.1) is about half that of buy and hold.
# - The Sharpe ratios are close (about 0.78 against 0.75). The filter mainly changed the
#   *shape* of the risk, not the return per unit of risk.
#
# Did the filter actually avoid bad days? Split recipe 4's buy-and-hold returns into days
# the filter would have been long and days it would have been flat (yesterday's EWMAC
# decides today's position), and compare their average returns, annualised:

# %%
def split_by_filter(code: str, short: str) -> dict[str, float]:
    """Average buy-and-hold return (annualised) on days the filter is long or flat."""
    adj = repo.daily_prices(code)["adjusted"]
    flat = (ewmac(adj) < 0).shift(1, fill_value=False)
    ret = result4.outputs[f"perc_return__{short}"].reindex(adj.index)
    return {
        "long days": ret[~flat].mean() * 256,
        "flat days": ret[flat].mean() * 256,
        "fraction flat": flat.mean(),
    }


_helpers.show_stats(
    {
        "SP500_micro": split_by_filter("SP500_micro", "sp500"),
        "US10": split_by_filter("US10", "us10"),
    }
)

# %% [markdown]
# A surprise worth sitting with: for the **S&P 500**, buy and hold earned *at least as much*
# on the days the filter was flat as on the days it was long. The filter did not time the
# equity market at all in this data; it lowered risk by sitting out, and gave up return to
# do it. For **bonds** the flat days were much weaker than the long days, so there the
# filter did dodge poor periods. Two instruments and one history are far too little to
# judge a rule; Carver tests his rules on a much larger set of instruments in the book.

# %% [markdown]
# ## Experiment
#
# - Try other speeds in `ewmac(adjusted, fast_span, 4 * fast_span)`: 8, 32, 64. How does
#   the fraction of days long change? How many times a year does the sign flip? (Hint:
#   `(sign != sign.shift()).sum()` counts changes.)
# - Change the zoom window of the first chart to 2020 (the Covid crash). How late was the
#   filter?
# - Apply `trend_filter_position` to `GAS_US` (natural gas). Gas fell a lot over the
#   period; what happens to the fraction of days long?
# - Re-run recipe 5's statistics for each instrument (`result5.stats["sp500"]`,
#   `result5.stats["us10"]`). Which one does the filter help more?

# %% [markdown]
# ## Pitfalls
#
# - **Lag is unavoidable.** Every trend filter reacts after the move has started. A crash
#   that starts from a strong up-trend (October 1987) hits a full position.
# - **Whipsaws cost money.** In sideways markets the averages cross back and forth; every
#   flip is a round trip in costs (notebook 03.2).
# - **Choosing the speed on the same data you test it on** is a form of overfitting
#   (notebook 00.4). Carver fixes 16/64 in advance here; resist tuning it to this history.
# - **Use the adjusted price**, never the current contract's price, or roll jumps create
#   fake trends.
# - **Two instruments prove nothing.** These results describe one 40-year history of two
#   markets that both rose.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - EWMAC 16/64 = EWMA of the adjusted price with span 16 minus the one with span 64;
#   positive means up-trend.
# - Long-only filter: hold the average position when EWMAC ≥ 0, nothing when it is
#   negative (`trend_filter_position(..., long_short=False)`).
# - On this data the filter (recipe 5) earned less than buy and hold but with much lower
#   volatility and drawdown; the Sharpe ratio was similar.
# - It works with lag and suffers whipsaws.
#
# ## Glossary terms
#
# - **Trend**, **trend following**, **momentum**.
# - **Moving average crossover**, **EWMAC**, **bullish / bearish**.
# - **Trend filter (long only)**, **flat**.
# - **Lag**, **whipsaw**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 5 (Strategy 5).
# - Next: notebook 03.2, *Trading costs and why they matter*.
