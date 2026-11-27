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
# # 00.2 Futures 101
#
# ## Where this comes from
#
# The background you need before Chapter 1 of AFTS: what a futures contract is and how the
# price data in this repository is built.
#
# | | |
# |---|---|
# | AFTS chapter | — (background for Chapter 1) |
# | Original file | the price CSVs used by `legacy/afts_original/chapter1.py` onwards (full originals are in the tag `originals`, e.g. `git show originals:sp500.csv`; `tests/fixtures/csv/` holds 30-row excerpts for tests) |
# | `afts3` modules | `afts3.data.parquet`, `afts3.instruments` |
# | Recipe id | — |

# %% [markdown]
# ## Why this matters
#
# One small futures contract can move your account by hundreds of dollars in a day; you
# must know how big a position really is, and which price series gives the true profit,
# before you trade or test anything.

# %% [markdown]
# ## Learning objectives
#
# - Explain what a futures contract, its multiplier and its notional value are.
# - Tell the difference between the margin you deposit and the exposure you carry.
# - Explain expiry and rolling, and why we keep two price series: back-adjusted and
#   current.
# - Compute a contract's notional value and the profit or loss of holding it, using the
#   right series.
#
# ## Prerequisites
#
# - Notebook 00.1 (the pandas refresher: `Series`, `.iloc`, `.loc`, `diff`).

# %% [markdown]
# ## Intuition first
#
# ### A futures contract
#
# A **futures contract** is a standardised agreement, traded on an exchange, to buy or sell
# something (the **underlying**: a stock index, a government bond, natural gas...) on a
# fixed future date, the **expiry**, at a price agreed today. You rarely hold it until
# expiry. In practice you trade futures to profit from price moves:
#
# - Buy one contract (go **long**) and you gain when the price rises, lose when it falls.
# - Sell one (go **short**) and it is the other way round.
#
# ### The multiplier and the notional value
#
# A futures price is quoted in **points** (for the S&P 500 index future, index points).
# The **multiplier** (also called point value) says how many dollars one point is worth
# for one contract. The *Micro E-mini S&P 500* future, code `SP500_micro` in this book, has
# a multiplier of 5: each point the index moves is \$5 per contract.
#
# The **notional value** is the total value of what one contract controls:
# price × multiplier. With the S&P 500 at 4,000, one micro contract controls
# 4,000 × 5 = \$20,000 of stocks. Your gains and losses behave as if you owned \$20,000 of
# the index.
#
# ### Margin is not exposure
#
# To open a position you do **not** pay the notional value. You deposit **margin**: a
# good-faith deposit held by your broker, typically a small fraction of the notional
# (a common pattern is somewhere around 5–15%; it varies by contract and broker and changes over time).
# Every day the exchange **marks to market**: your account is credited with gains or
# debited with losses in cash. If losses eat into the margin, your broker asks for more
# money (a **margin call**) or closes your position.
#
# This is **leverage**: controlling a large exposure with a small deposit. With \$2,000
# margin on a \$20,000 contract, a 10% fall in the index (\$2,000) wipes out the whole
# deposit. Margin tells you the *minimum* cash needed to open a trade, not how much risk
# you are taking. Notebook 00.4 returns to this.
#
# ### Expiry and rolling
#
# Each contract expires. The S&P 500 future has one contract per quarter (March, June,
# September, December). To keep a position for longer than a few months you **roll**:
# shortly before expiry you sell the expiring contract and buy the next one. Different
# contracts trade at slightly different prices, so the price you see jumps at every roll
# even though nothing happened to your profit.
#
# ### Two price series: back-adjusted and current
#
# For each instrument the data has two columns:
#
# - **`current`**: the actual price of the contract we would be holding on that day. It is
#   the price to use for "how big is my position today?". It jumps at each roll.
# - **`adjusted`** (back-adjusted): a stitched series with the roll jumps removed. At each
#   roll the *whole history before it* is shifted up or down by the price gap between the
#   old and new contract. Day-to-day changes in `adjusted` are therefore real changes you
#   could have earned, but its *level* in the past is not a price anyone ever traded.
#
# (In Carver's original code `current` was called `underlying`; `afts3` renamed it.)
#
# Let's look at real data. The `ParquetRepository` reads the data files in the `data/`
# folder of this repository.

# %%
import matplotlib.pyplot as plt

from afts3.data.parquet import ParquetRepository

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro")
prices.tail()

# %% [markdown]
# On the last day the two columns agree: the most recent contract is the reference point,
# and back-adjustment only shifts the *past*. Go back to the start and they are far apart.

# %%
prices.head()

# %%
ax = prices.plot(title="SP500_micro: back-adjusted vs current price")
ax.set_ylabel("index points")
plt.show()

# %% [markdown]
# The gap between the two lines changes only on roll days. Let's find those days: they
# are where `adjusted - current` changes.

# %%
gap = prices["adjusted"] - prices["current"]
roll_days = gap.index[gap.diff().abs() > 1e-9]
gap.loc[roll_days].tail(5)

# %% [markdown]
# The **carry** table (used properly in Part IV) also records *which* contract `current`
# refers to, in `price_contract`, written as YYYYMMDD (`20220900` = the September 2022
# contract). Around the September 2022 roll you can see it switch to December:

# %%
carry = repo.carry("SP500_micro")
carry.loc["2022-08-30":"2022-09-07", ["price", "price_contract"]]

# %% [markdown]
# (The empty row on 5 September is the US Labor Day holiday: no trading.)

# %% [markdown]
# ## The maths, explained
#
# **Notional value** of a position:
#
# $$N_t = n \times p_t \times M$$
#
# - $N_t$: notional value on day $t$, in the instrument's currency (US dollars for
#   `SP500_micro`).
# - $n$: number of contracts (1 here; negative if short).
# - $p_t$: the **current** price on day $t$ (the price of the contract you actually hold).
# - $M$: the multiplier, dollars per point per contract.
#
# **Profit and loss (P&L)** of holding $n$ contracts from day $s$ (start) to day $e$ (end):
#
# $$\text{P\&L} = n \times (a_e - a_s) \times M$$
#
# where $a_t$ is the **back-adjusted** price on day $t$. Why adjusted? Because P&L is the
# sum of the daily changes, and the daily changes of the adjusted series are the real
# ones. On a roll day the current series includes a jump that is just the price gap
# between two different contracts, not a gain or loss.
#
# **Percentage return** on day $t$ (used from Part I on):
#
# $$r_t = \frac{a_t - a_{t-1}}{p_{t-1}}$$
#
# The *change* comes from the adjusted series (real P&L), but we divide by yesterday's
# **current** price $p_{t-1}$, because that is the actual size of the position. Dividing by
# the adjusted price would be wrong: its level is artificial and, for some instruments,
# can even be negative.

# %% [markdown]
# ## Build it yourself
#
# The multiplier lives in the **instrument catalogue**, a table of facts about each
# instrument:

# %%
catalogue = repo.catalogue()
sp500 = catalogue.get("SP500_micro")
multiplier = sp500.multiplier
print("multiplier:", multiplier, sp500.currency, "per point")

# %% [markdown]
# ### Exercise 1: notional value
#
# What is the notional value (in USD) of **one** `SP500_micro` contract on the **last**
# date in `prices`? Use the `current` column and `multiplier`.

# %%
notional_last = None  # TODO: last current price times the multiplier

# %%
_last_date = prices.index.max()
_checks.check_close(
    notional_last, prices.at[_last_date, "current"] * sp500.multiplier, "notional_last"
)

# %% [markdown]
# ### Exercise 2: P&L of holding one contract for a month
#
# You buy one `SP500_micro` contract at the close on **31 August 2022** and sell it at
# the close on **30 September 2022**. Using the **`adjusted`** column, what is your P&L in
# USD? (A loss is a negative number.) Hint: `prices.loc["2022-09-30", "adjusted"]`.

# %%
pnl_adjusted = None  # TODO: (adjusted at end - adjusted at start) * multiplier

# %%
# Reference: add up the real day-by-day changes over September.
daily_pnl = prices["adjusted"].diff() * multiplier
_checks.check_close(
    pnl_adjusted, daily_pnl.loc["2022-09-01":"2022-09-30"].sum(), "pnl_adjusted"
)

# %% [markdown]
# ### Exercise 3: the same thing with the wrong series
#
# Now compute the same month's "P&L" using the **`current`** column instead.

# %%
pnl_current = None  # TODO: (current at end - current at start) * multiplier

# %%
_checks.check_close(
    pnl_current,
    (prices["current"].iloc[-1] - prices.loc["2022-08-31", "current"]) * multiplier,
    "pnl_current",
)

# %% [markdown]
# The two answers differ. The contract was rolled from September to December on
# 2 September 2022, inside your holding period. On that day `current` switched from the
# September contract's price to the December contract's, which happened to be
# **15.75 points** higher. That jump is not money you made or lost: when you roll you sell
# one contract and buy the other at their own market prices. Using `current` therefore
# mixes a fake price jump into your P&L; using `adjusted` does not. The difference between
# your two answers is exactly that gap times the multiplier:

# %%
roll_gap_points = gap.loc["2022-08-31"] - gap.loc["2022-09-30"]
print("roll gap:", roll_gap_points, "points =", roll_gap_points * multiplier, "USD")

# %% [markdown]
# ## The library way
#
# `afts3` gives you the pieces directly: `repo.daily_prices(code)` for both series and
# `repo.catalogue().get(code)` for the multiplier, currency, tick size (the smallest price
# step) and an estimate of trading cost per contract. Whole-series calculations are one
# line each:

# %%
notional = prices["current"] * multiplier  # notional value of one contract, every day
returns = prices["adjusted"].diff() / prices["current"].shift(1)  # percentage returns
_helpers.show_stats(
    {
        "notional today (USD)": notional.iloc[-1],
        "notional 10 years earlier (USD)": notional.iloc[-2560],
        "worst daily return": returns.min(),
        "tick size (points)": sp500.tick_size,
        "cost per contract (USD)": sp500.cost_per_contract,
    }
).T

# %% [markdown]
# Later parts of the book wrap these steps into functions (for example to turn prices
# into returns), but they are always built from the same two series and the catalogue.

# %% [markdown]
# ## Experiment
#
# - Change the holding period in Exercise 2, for example June 2022
#   (`"2022-05-31"` to `"2022-06-30"`, which includes the June roll) and July 2022 (no
#   roll). When do `adjusted` and `current` give the same P&L?
# - Look up another instrument: `catalogue.get("US10")` or `catalogue.get("GAS_US")`, load
#   its prices and compute the notional value of one contract. Which contract is the
#   biggest?
# - Suppose your broker asks for \$1,500 margin on one micro S&P contract (a made-up
#   round number; check real figures with your broker). Divide the notional by it: that is
#   your leverage. What percentage fall in the index wipes out the margin?
# - Find the worst day in `returns` with `returns.idxmin()`. What happened on that date?

# %% [markdown]
# ## Pitfalls
#
# - **Using `adjusted` for position size.** Its level is artificial. Notional value and
#   the denominator of percentage returns use `current`.
# - **Using `current` for P&L across a roll.** It contains fake jumps. Use changes in
#   `adjusted`.
# - **Treating margin as your risk.** Margin is a deposit, not a loss limit. Losses can be
#   much larger than the margin.
# - **Ignoring currency.** The multiplier is in the instrument's own currency: for
#   `EUROSTX` it is euros per point, not dollars. Notebook 00.3 shows how to convert.
# - **Forgetting that you must roll.** Holding futures for a long time costs a little at
#   every roll (trading costs on two contracts). Part III counts these costs.

# %% [markdown]
# ## Recap
#
# - A future is an exchange-traded agreement to trade an underlying at a set price on an
#   expiry date; you trade it to profit from price moves, long or short.
# - Notional value = current price × multiplier (× contracts): that is your real exposure.
# - Margin is a small deposit; the gap between margin and notional is leverage.
# - Contracts expire, so long positions are rolled; the `current` price jumps at rolls.
# - Back-adjusted prices remove roll jumps: use their *changes* for P&L, and the
#   `current` price for sizes and percentage returns.
#
# ## Glossary terms
#
# - **Futures contract, underlying, expiry**.
# - **Long / short**: positions that profit from rising / falling prices.
# - **Multiplier (point value)**: currency value of one price point for one contract.
# - **Notional value**: price × multiplier; the exposure one contract carries.
# - **Margin, mark to market, margin call**.
# - **Leverage**: exposure larger than the cash deposited.
# - **Roll**: closing an expiring contract and opening the next one.
# - **Back-adjusted price** (`adjusted`) and **current price** (`current`).
# - **P&L**: profit and loss.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Introduction and Chapter 1.
# - The exchange's contract specification page for any future you consider trading
#   (multiplier, tick size, trading hours, expiry dates).
# - Next: notebook 00.3, *A tour of the AFTS3 data*.
