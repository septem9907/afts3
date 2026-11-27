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
# # 01.2 Buy and hold a single contract
#
# ## Where this comes from
#
# Strategy 1 of AFTS, the simplest strategy in the book: buy one S&P 500 future and keep
# it forever, rolling to the next contract before each one expires. Carver's
# `chapter1.py` computes its returns and prints its monthly statistics; in `afts3` that is
# **recipe 1**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 1 (Strategy 1: buy and hold) |
# | Original file | `legacy/afts_original/chapter1.py` (`calculate_perc_returns` and the `__main__` block) |
# | `afts3` modules | `afts3.analytics.returns.perc_returns`, `afts3.analytics.stats`, `afts3.chapters` |
# | Recipe id | `1` |

# %% [markdown]
# ## Why this matters
#
# Buy and hold is the benchmark every other strategy has to beat; and working out "the
# return of one contract" forces you to answer a surprisingly tricky question: a return
# on *what* capital?

# %% [markdown]
# ## Learning objectives
#
# - Explain **notional capital** and why it gives an unleveraged return.
# - Compute the daily returns of holding a position with `perc_returns`, and explain why
#   it uses *yesterday's* position.
# - Reproduce recipe 1 and its monthly statistics.
# - Explain why Carver reports this strategy with monthly statistics.
# - Spot how a small choice (which day's price goes in the denominator) changes the
#   results.
#
# ## Prerequisites
#
# - Notebook 01.1 (returns, annualising, Sharpe ratio, skew, drawdown).

# %% [markdown]
# ## Intuition first
#
# ### Holding one contract
#
# You buy one `SP500_micro` contract. Every day its price moves, and your account gains
# or loses (price change) × (multiplier) dollars. When the contract nears expiry you
# **roll**: sell it and buy the next one. Using the **adjusted** price for the daily
# changes takes care of the rolls for us (notebook 00.2).
#
# ### A return on what?
#
# Dollar profits are easy. But to compare with other investments, or with the same
# contract in 1985 when the index was ten times smaller, we need a *percentage* return,
# and that needs a denominator: how much capital did this position use?
#
# You only post a small margin to hold a future, so "the money in the account" is not a
# good answer: hold one contract on \$2,000 of margin and your returns are wildly
# leveraged (notebook 00.4). Carver's choice for Strategy 1 is the **notional capital**:
# enough cash to cover the full notional value of the contract,
#
# $$C_t = M \times p_t,$$
#
# the multiplier times the current price. With that much cash in the account there is no
# leverage at all, and the percentage return is simply the return of the S&P 500 index
# itself (excluding interest on the cash). As the index rises, the notional capital rises
# with it.

# %%
import matplotlib.pyplot as plt
import pandas as pd

from afts3.analytics.returns import perc_returns
from afts3.analytics.stats import Frequency, calculate_stats
from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.risk.volatility import percentage_returns

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro").dropna()
adjusted, current = prices["adjusted"], prices["current"]
multiplier = repo.catalogue().get("SP500_micro").multiplier
fx = pd.Series(1.0, index=prices.index)  # US dollars per US dollar: always 1

notional_capital = multiplier * current
ax = notional_capital.plot(logy=True, title="Notional value of one SP500_micro contract")
ax.set_ylabel("US dollars (log scale)")
plt.show()

# %% [markdown]
# One contract was worth about \$600 in 1982 and about \$18,000 in 2022. (The micro
# contract itself only started trading in 2019. Before that the prices come from the
# larger S&P 500 futures, which are quoted in the same index points; we simply apply the
# micro's multiplier of 5.)
#
# ### Why monthly statistics?
#
# Carver's original code prints Strategy 1's statistics using **monthly** returns. Daily
# statistics are fine for averages, but the *shape* statistics (skew and tails) can be
# dominated by a handful of days. Look at the daily returns of the S&P 500 with and
# without one single day, 19 October 1987:

# %%
daily = percentage_returns(adjusted, current)
_helpers.show_stats(
    {
        "all days": {"skew": daily.skew()},
        "without 1987-10-19": {"skew": daily.drop(pd.Timestamp("1987-10-19")).skew()},
    }
)

# %% [markdown]
# One day out of about 10,000 flips the daily skew from strongly negative to slightly
# positive. Monthly returns blend each crash with the days around it, so monthly
# statistics describe what it *felt like* to hold the position over weeks, the time scale
# on which most people judge an investment. There is no single correct frequency; the
# important habit is to always say which one you used, and to compare like with like.

# %% [markdown]
# ## The maths, explained
#
# The percentage return of holding $n$ contracts, as computed by `perc_returns`:
#
# $$R_t = \frac{(a_t - a_{t-1}) \times n_{t-1} \times M \times x_t}{C_t}$$
#
# - $R_t$: the return on day $t$, as a fraction of capital.
# - $a_t - a_{t-1}$: the change in the adjusted price (price points).
# - $n_{t-1}$: the number of contracts held **at the end of yesterday**. Today's price
#   move happens to the position you held going into today; you cannot profit from a
#   position you only open at today's close.
# - $M$: the multiplier, which turns price points into the instrument's currency.
# - $x_t$: the FX rate, which turns the instrument's currency into US dollars (1 here).
# - $C_t$: the capital, in US dollars.
#
# For Strategy 1, $n = 1$ every day and $C_t = M \times p_t$, so the multiplier cancels:
#
# $$R_t = \frac{a_t - a_{t-1}}{p_t}$$
#
# ### Look closer: today's price or yesterday's?
#
# Compare this with the percentage return of notebook 01.1,
# $r_t = (a_t - a_{t-1}) / p_{t-1}$. Carver's code (and so recipe 1, which reproduces it
# faithfully) divides by **today's** current price $p_t$, not yesterday's. The capital
# you actually had committed during the day was set by yesterday's price, so dividing by
# $p_{t-1}$ is the more natural choice. Does it matter? Write $p_t \approx p_{t-1}(1 + r_t)$
# (today's price is yesterday's grown by the day's return). Then
#
# $$R_t = \frac{a_t - a_{t-1}}{p_t} \approx \frac{r_t}{1 + r_t} \approx r_t - r_t^2$$
#
# (the last step uses $1/(1+r) \approx 1 - r$ for small $r$). Every day loses a little,
# $r_t^2$, which is always positive. On average $r_t^2$ is about the daily variance, so the
# yearly return is lowered by roughly the yearly variance, $\sigma^2 \approx 0.19^2 \approx
# 0.036$: **about 3.6 percentage points a year**. Losses are also exaggerated: on Black
# Monday, $-0.286$ becomes $-0.286/0.714 \approx -0.40$. You will measure the difference in
# Exercise 4. This quirk is logged as BUG-011 in `docs/bug-log.md` (status `open`: the
# behaviour is kept to match the original); for now, remember that recipe 1 understates
# the buy-and-hold return.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the notional capital on the last day
#
# What was the notional value of one `SP500_micro` contract on the last day of the data?
# Use `multiplier` and `current`.

# %%
last_notional = None  # TODO: multiplier times the last current price

# %%
_checks.check_close(
    last_notional,
    repo.catalogue().get("SP500_micro").multiplier * current.iloc[-1],
    "last_notional",
)

# %% [markdown]
# ### Exercise 2: recipe 1's daily returns
#
# Build the daily returns of Strategy 1 with
# `perc_returns(position, adjusted_price, fx, multiplier, capital)`. You need:
#
# - `position`: one contract every day, `pd.Series(1, index=prices.index)`;
# - `capital`: the notional capital series `notional_capital` from above.
#
# The check compares your whole series with recipe 1's output, day by day.

# %%
strategy1_returns = None  # TODO: perc_returns(...) for one contract and notional capital

# %%
_checks.check_close(
    strategy1_returns, run_recipe("1").outputs["perc_return"], "strategy1_returns"
)

# %% [markdown]
# ### Exercise 3: recipe 1's monthly Sharpe ratio
#
# Use `calculate_stats` with `Frequency.MONTH` on your `strategy1_returns` and take the
# `"sharpe_ratio"` entry.

# %%
strategy1_sharpe = None  # TODO: monthly Sharpe ratio of strategy1_returns

# %%
_checks.check_close(
    strategy1_sharpe, run_recipe("1").stats["monthly"]["sharpe_ratio"],
    "strategy1_sharpe",
)

# %% [markdown]
# ### Exercise 4: the same, dividing by yesterday's notional
#
# Repeat Exercises 2 and 3, but with the capital measured at the start of each day:
# `capital = notional_capital.shift(1)`. What is the monthly Sharpe ratio now? (Compare
# it with the answer to Exercise 2 of notebook 01.1.)

# %%
sharpe_yesterday = None  # TODO: monthly Sharpe with capital = notional_capital.shift(1)

# %%
_checks.check_close(
    sharpe_yesterday,
    calculate_stats(percentage_returns(adjusted, current), Frequency.MONTH)[
        "sharpe_ratio"
    ],
    "sharpe_yesterday",
)

# %% [markdown]
# The Sharpe ratio jumps from about 0.31 to about 0.58, just from moving the denominator
# by one day. The numbers you see in any backtest depend on small definitions like this;
# when two results disagree, check the definitions before anything else.

# %% [markdown]
# ## The library way
#
# `run_recipe("1")` runs the whole of Strategy 1 and returns a `ChapterResult` with two
# dictionaries: `outputs` (the time series, here just `perc_return`) and `stats` (here
# the `monthly` statistics, exactly as Carver's script prints them).

# %%
result = run_recipe("1")
print("outputs:", list(result.outputs))
_helpers.show_stats(result.stats)

# %% [markdown]
# From a terminal, `uv run afts3 chapter 1` prints the same statistics.
#
# Plotting the running total of the daily returns shows the history of buy and hold: the
# 1987 crash, the long rise of the 1990s, two falls of more than half (2000–2002 and
# 2007–2009), and the recovery since.

# %%
ax = result.outputs["perc_return"].cumsum().plot(
    title="Recipe 1: running total of daily returns (one SP500_micro contract)"
)
ax.set_ylabel("summed returns")
plt.show()

# %% [markdown]
# ## Experiment
#
# - Compare `calculate_stats(result.outputs["perc_return"])` (daily) with the monthly
#   statistics. Which statistics change the most?
# - Repeat Strategy 1 for `US10` (multiplier 1000). Remember to load its own `adjusted`
#   and `current` prices. Is a bond future a smoother ride than a stock index future?
# - Hold **two** contracts but keep the capital at one contract's notional value. What
#   happens to the mean, the volatility and the Sharpe ratio? (This is leverage 2.)
# - Start in 2010: `result.outputs["perc_return"].loc["2010-01-01":]`. How flattering is
#   that period compared with the full history?

# %% [markdown]
# ## Pitfalls
#
# - **Using today's position for today's return.** That is look-ahead: you would be
#   trading on a price move that has already happened. Always shift the position by one
#   day, as `perc_returns` does.
# - **Margin is not capital.** Measuring returns against the margin you posted turns a
#   quiet strategy into a wildly leveraged one on paper.
# - **The denominator matters.** Today's vs yesterday's notional changes the mean return
#   by several percentage points a year here.
# - **Survivorship.** The S&P 500 is the most successful stock index of the last forty
#   years, which is partly why it is the example everyone uses. Other markets did worse.
# - **Not financial advice.** Buy and hold one contract is a teaching example, not a
#   recommendation; paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Strategy 1 holds one contract forever; profits come from changes in the adjusted
#   price times the multiplier.
# - Notional capital (multiplier × current price) gives an unleveraged percentage return.
# - `perc_returns` multiplies the price change by **yesterday's** position, the
#   multiplier and FX, and divides by capital.
# - Carver reports Strategy 1 with monthly statistics; daily skew is dominated by a few
#   days.
# - Recipe 1 divides by the same day's notional, as the original code does; dividing by
#   the previous day's notional gives a noticeably higher return.
#
# ## Glossary terms
#
# - **Buy and hold**: hold a long position all the time.
# - **Notional capital**: cash equal to the notional value of the position (no leverage).
# - **Recipe**: one of the book's strategies, runnable with `afts3.chapters.run_recipe`.
# - **Look-ahead (bias)**: using information you would not have had at the time.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 1 (Strategy 1).
# - `docs/chapter-map.md`, section `chapter1.py`: where each original function lives now.
# - Next: notebook 01.3, *Risk targeting with a fixed volatility*.
