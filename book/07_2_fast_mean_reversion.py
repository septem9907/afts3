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
# # 07.2 Fast mean reversion
#
# ## Where this comes from
#
# Trend following (Part III) bets that a price that has been rising will keep rising. Chapter 26
# tries the opposite bet, on a short horizon: a price that has moved away from its recent
# "normal" level will move back. The script computes a **normal level** (the equilibrium) from
# the daily prices, compares each **hourly** price with it, turns the gap into a forecast and a
# position, and works out the exact prices at which it would be happy to buy or sell one more
# contract. Orders at those prices are then filled by the event loop of 07.1.
#
# This notebook builds the strategy piece by piece, runs it on the S&P 500 micro future, and
# reports what happens. **The result is not flattering and we say so plainly: on this data the
# strategy loses money, in every version we run, and by more than the capital it is
# measured against.** The notebook explains how to read such a number, finds the look-ahead
# that made the original look better than it was (BUG-028), and splits the loss into what the
# costs explain and what they do not. It is a lesson in checking, not a strategy to copy.
#
# | | |
# |---|---|
# | AFTS chapter | 26 (fast mean reversion) |
# | Original file | `legacy/afts_original/chapter26.py` (`calculate_equilibrium`, `calculate_sigma_p`, `mr_forecast_unclipped`, `optimal_position_given_unclipped_forecast`, `get_limit_price_given_resulting_position`, `required_orders_for_mr_system`, `calculate_orders_given_forecast_and_positions`, `calculate_perc_returns_from_trade_list`) |
# | `afts3` modules | `afts3.forecasts.rules.mean_reversion` (`equilibrium`, `price_vol`, `mr_forecast`, `optimal_position`, `limit_price`), `afts3.backtest.event` (`mean_reversion`, `simulator`, `pnl`), `afts3.timeseries` (`known_next_day`, `values_before`, `align_to_index`) |
# | Recipe id | `26` (`afts3.chapters.run_recipe("26")`, SP500_micro only, as the original's script) |
# | Bug-log entries | [BUG-028](../docs/bug-log.md) (look-ahead), [BUG-006](../docs/bug-log.md) (open: `ewm(5)`), [BUG-030](../docs/bug-log.md), [BUG-031](../docs/bug-log.md), [NOTE-001](../docs/bug-log.md), [NOTE-020](../docs/bug-log.md) to [NOTE-026](../docs/bug-log.md) |
#
# What the original does, read from the code: the **equilibrium** is
# `adjusted_daily_prices.ewm(5).mean()` (a number that pandas reads as a centre of mass, BUG-006), the
# **forecast** is `(equilibrium - price) / stdev * FORECAST_SCALAR`, and the constant
# `FORECAST_SCALAR = 9.3` sits at the top of the file with no comment. The quantity named
# `hourly_stdev_prices` is the **daily** standard deviation in price terms (the annual figure divided by 16)
# reindexed to the hourly stamps: the name says hourly, the code is daily. We call it the price vol.

# %% [markdown]
# ## Why this matters
#
# 1. **A fast strategy turns small costs into large ones.** It trades thousands of times, so
#    what each trade pays decides a good part of the answer. We separate the commission, the
#    spread and the effect of the fill rules from the rest.
# 2. **Look-ahead is easy to build and hard to see.** The original lines up daily numbers with
#    hourly bars in a way that lets a bar use information from later the same day. The
#    bug is one line; the effect on the result is measurable. This is *the* look-ahead lesson
#    of this book: we run the same simulator both ways and compare.
# 3. **A percentage return needs a base.** The script divides every profit and loss by a fixed capital. A loss of more than
#    all the capital then looks like a number above 100 per cent. We explain what it means, and what a real account
#    would have done instead (NOTE-021).
# 4. **Data limits show up as strategy results.** A few hourly prices a day in the early
#    years, and daily data that ends before the hourly data, are facts about the files that
#    leak into the numbers (NOTE-024).

# %% [markdown]
# ## Learning objectives
#
# - Compute the equilibrium, the forecast, the wanted position and the limit price that would
#   take you to one contract more or less, by hand and with the library.
# - Say what the forecast scalar 9.3 is meant to achieve, measure whether it does, and say what
#   BUG-006 leaves open.
# - Explain the two-limit ladder and when a market order is posted instead.
# - Show the look-ahead of BUG-028 by running the same strategy with daily values unlagged and
#   lagged, measure its size, and say what is measured and what is a plausible reason.
# - Split the profit and loss into gross, commission, the spread paid by market orders and the
#   effect of limits that fill at their limit when already beyond the market (NOTE-022, NOTE-023).
# - Read a loss larger than 100 per cent of a fixed capital (NOTE-021), and name the effects of
#   stale and sparse data (NOTE-024).
#
# ## Prerequisites
#
# - 07.1 (orders, fills, the event loop, the daily price's time of day), 01.4 and 01.5 (volatility
#   and the average position), 03.4 (forecasts, scalar and cap).

# %% [markdown]
# ## Intuition first
#
# ### A normal level, and a bet that prices return to it
#
# Take the daily prices and compute an **exponentially weighted moving average** (the EWMA of
# 03.1, with its recent days counting most). Call it the **equilibrium**: the level the strategy
# treats as normal. When the hourly price is **below** the equilibrium the strategy wants to
# be long (it expects a rise); when it is **above** it wants to be short. The further away, the bigger the
# position. That is all of the idea. Whether prices really behave like that on this horizon is the
# question the backtest asks; on this data, and with the fill rules of 07.1, the strategy loses money.
#
# We load the S&P 500 micro future with the settings of the chapter's script, and draw a few
# weeks of hourly prices with the equilibrium as the strategy sees it (daily values counted as known from the
# next midnight, see BUG-028 below).

# %%
import time
from dataclasses import replace
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import afts3
from afts3.analytics.returns import price_point_pnl
from afts3.analytics.stats import Frequency, calculate_stats
from afts3.backtest.event.fills import round_to_tick
from afts3.backtest.event.mean_reversion import (
    mr_orders,
    prepare_mean_reversion,
    run_mean_reversion,
)
from afts3.backtest.event.orders import OrderType
from afts3.backtest.event.pnl import perc_returns_from_trades, trades_frame
from afts3.backtest.event.simulator import Bar, simulate_trades
from afts3.chapters import MEAN_REVERSION_SETTINGS, run_recipe
from afts3.constants import AVG_ABS_FORECAST
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.mean_reversion import (
    MR_SCALAR,
    equilibrium,
    limit_price,
    mr_forecast,
    optimal_position,
    price_vol,
)
from afts3.timeseries import align_to_index, known_next_day, values_before
from afts3.trading.costs import historic_costs

CODE = "SP500_micro"
settings = MEAN_REVERSION_SETTINGS[CODE]
repo = ParquetRepository()
inputs = prepare_mean_reversion(
    repo.daily_prices(CODE), repo.hourly_prices(CODE), repo.fx_rate("USD"), settings
)
hourly = inputs.hourly_price
index = hourly.index
print("settings:", settings)
print("hourly prices:", len(hourly), "from", index[0], "to", index[-1])

# %%
window = slice("2019-03-04", "2019-03-22")
center_lagged = equilibrium(inputs.adjusted, index)
fig, ax = plt.subplots()
ax.plot(hourly.loc[window], label="hourly price")
ax.step(center_lagged.loc[window].index, center_lagged.loc[window], where="post", label="equilibrium (as known at the time)")
ax.set_ylabel("S&P 500 micro (adjusted price)")
ax.set_title("A normal level and the hourly price around it")
ax.legend()
plt.show()

# %% [markdown]
# The equilibrium moves in steps, once a day, and the price wanders around it. Each time the line
# is far above the price the strategy wants to buy, and the other way round.

# %% [markdown]
# ## The maths, explained
#
# ### The equilibrium
#
# Let $d_t$ be the daily (back-adjusted) price of day $t$. The equilibrium is the exponentially
# weighted average
#
# $$ E_t = \frac{\sum_{k\ge 0} (1-\alpha)^k\, d_{t-k}}{\sum_{k\ge 0} (1-\alpha)^k},\qquad \alpha = \frac{1}{1+c},\ c = 5 $$
#
# - $c$ is pandas' **centre of mass** (the glossary has it), and $\alpha$ is the weight of the newest day; each older
#   day counts $(1-\alpha)$ times as much as the one after it. The original writes `ewm(5)`: pandas reads that as
#   $c=5$, not as a span of five days. A span of five would be $c=2$. Which was meant is BUG-006, still **open**; the port keeps $c=5$
#   and makes it a parameter (`com`) of `equilibrium`.
# - Dividing by the sum of weights makes this an average, so $E_t$ is in price units.
# - For a trader: $E_t$ is where the last few days' prices were centred, weighted towards the most recent.
#
# The weights of the first few days back, for $c=5$ and for a span of five:

# %%
def weights(com: float, days: int = 6) -> list[float]:
    """Weight of today and of each day back, as shares of the total."""
    alpha = 1 / (1 + com)
    raw = np.array([(1 - alpha) ** k for k in range(days)])
    return list((alpha * raw).round(3))


pd.DataFrame({"c = 5 (the original)": weights(5), "c = 2 (a span of five)": weights(2)}, index=[f"{k} days back" for k in range(6)])

# %% [markdown]
# With $c=5$ today's price has a weight a sixth and the weights fade slowly; with $c=2$ the newest
# day counts for a third and the average forgets faster. (The table shows the first six weights; the rest
# of the weight, which is the missing part of the column, is on older days.)
#
# ### The price vol and the forecast
#
# The forecast measures the gap to the equilibrium **in units of normal daily movement**:
#
# $$ F = \frac{E - P}{\sigma}\times 9.3,\qquad F^{\text{cap}} = \operatorname{clip}(F, -20, 20) $$
#
# - $P$ is the hourly price and $\sigma$ the **price vol**: the daily standard deviation of the price in price
#   points, from the blended volatility of 01.4 (annual percentage volatility, divided by $\sqrt{256}$, times the current price).
#   Dividing by it makes a gap of ten points mean something different in a calm market and in a wild one.
# - $E - P$ is positive when the price is below equilibrium: a buy signal. The sign is the **opposite** of a trend forecast.
# - 9.3 is the **forecast scalar**: a constant that rescales the gap so that the forecast has the usual size
#   (03.4: an average absolute value of ten, `AVG_ABS_FORECAST`). We test that next.
# - The cap at $\pm 20$ keeps one extreme gap from producing an enormous position (03.4).
#
# The wanted position is the capped forecast times the **average position** $A$ (the number of contracts held on average for a forecast of
# ten, 01.5), divided by ten:
#
# $$ n^{*} = F^{\text{cap}}\times \frac{A}{10} $$
#
# - $A$ comes from capital, risk target, instrument weight, IDM, multiplier, price and vol (01.5). It is in contracts and changes as
#   volatility and price change.
# - A forecast of ten gives $n^{*}=A$; the cap gives at most $2A$ in either direction.
#
# ### Why 9.3? Measuring the scale
#
# The scalar is meant to make the **mean absolute forecast** about ten. Nothing in the original explains where 9.3 comes from
# (the line is a bare constant). We can measure what it does: the mean of $|F|$ over every hourly bar, with $c=5$ and with $c=2$,
# when the daily values are read **as the original reads them** (on their own date, unlagged) and
# **lagged** as in this book (known from the next midnight). The unlagged series is built the way the original
# builds it, with `align_to_index` and no shift; `equilibrium` and `price_vol` are the lagged versions.

# %%
daily_center = {com: inputs.adjusted.ewm(com=com).mean() for com in (5, 2)}
daily_sigma = inputs.vol.daily_price_terms()
unlagged_sigma = align_to_index(daily_sigma, index)
lagged_sigma = price_vol(inputs.vol, index)
scale = {}
for com in (5, 2):
    unlagged = mr_forecast(hourly, align_to_index(daily_center[com], index), unlagged_sigma)
    lagged = mr_forecast(hourly, equilibrium(inputs.adjusted, index, com=com), lagged_sigma)
    scale[f"c = {com}"] = {
        "daily values on their own date (unlagged)": float(unlagged.abs().mean()),
        "daily values lagged (this book)": float(lagged.abs().mean()),
    }
scale = pd.DataFrame(scale).T
print("target mean |forecast| (AVG_ABS_FORECAST):", AVG_ABS_FORECAST)
print("pre-registered test of BUG-006: every value in [5, 20]:", bool(scale.to_numpy().min() >= 5 and scale.to_numpy().max() <= 20))
scale.round(2)

# %% [markdown]
# Read it against the target above. With $c=5$ and the data read as the original reads them the mean is
# close to the target, which is what 9.3 is a good fit for; a span of five gives a lower mean there. Lag the daily
# values and the $c=5$ mean rises further above the target, while $c=2$ moves close to it. So **the
# scalar does not settle BUG-006**: the data fit 9.3 under one reading with one alignment and under the other
# with the other. The test the bug log fixed in advance (is every value between 5 and 20?) is passed
# by all four numbers, so the change is **not** adopted; BUG-006 stays open and $c=5$ is kept. Later in the
# notebook a short experiment shows that the conclusion about losses does not depend on this choice.
#
# ### Solving for the limit price
#
# Rather than wait for the forecast to say "buy one more contract", the strategy asks: **at what price would the
# wanted position be exactly one contract more than I hold?** and posts a limit order there. Start from
# $n^{*}=F\,A/10$ (leave the cap aside, it only matters far from equilibrium), put $F=(E-P)\,9.3/\sigma$ and solve for $P$:
#
# $$ P(n) = E - n\cdot\frac{10\,\sigma}{9.3\,A} $$
#
# - $n$ is a number of contracts, positive or negative; $P(n)$ is the price at which the unclipped wanted position equals $n$.
# - $10\sigma/(9.3A)$ is the **spacing of the levels**: how many price points the price must move for the wanted position
#   to change by one contract. A bigger $\sigma$ widens it (calmer markets are tighter, wilder ones wider) and a bigger $A$
#   narrows it (more contracts for the same forecast means each one is closer).
# - $P(n)$ is below $E$ for $n>0$: to hold more you must wait for a lower price. The ladder is a set of prices, one per position.
# - The price is then rounded to the tick (07.1).
#
# We look at one bar. `bar_at` builds the `Bar` the simulator would hand to the order function at a stamp, with every daily
# value lagged, and `values` is the dict the real run uses.

# %%
values = {
    "equilibrium": equilibrium(inputs.adjusted, index),
    "price_vol": price_vol(inputs.vol, index),
    "average_position": known_next_day(inputs.average_position.dropna()),
}


def bar_at(stamp: str, position: int = 0) -> Bar:
    """The ``Bar`` the simulator gives the order function at ``stamp`` (everything strictly before it)."""
    when = pd.DatetimeIndex([pd.Timestamp(stamp)])
    seen = {name: float(values_before(series, when).iloc[0]) for name, series in values.items()}
    return Bar(date=when[0], price=float(values_before(hourly, when).iloc[0]), position=position, values=seen)


STAMP = "2019-03-05 10:00"
bar = bar_at(STAMP)
E, SIGMA, A = bar.values["equilibrium"], bar.values["price_vol"], bar.values["average_position"]
spacing = AVG_ABS_FORECAST * SIGMA / (MR_SCALAR * A)
print(f"at {STAMP}: price {bar.price}, equilibrium {E:.2f}, price vol {SIGMA:.2f}, average position {A:.2f} contracts")
print(f"forecast {float(mr_forecast(bar.price, E, SIGMA)):.2f}; spacing of the levels {spacing:.2f} points; tick {settings.tick_size}")
ladder = pd.DataFrame(
    {
        "limit price (unrounded)": {n: limit_price(n, E, SIGMA, A) for n in range(-3, 4)},
        "rounded to the tick": {n: round_to_tick(limit_price(n, E, SIGMA, A), settings.tick_size) for n in range(-3, 4)},
    }
)
ladder.index.name = "position n"
ladder

# %% [markdown]
# Each row is a position and the price at which the strategy would want exactly that many contracts. The rows are
# one spacing apart. The spacing is much larger than the tick here, so rounding moves a price a little against the
# size of one step. (07.3 meets an instrument where it is not, and BUG-030 happens.)

# %%
fig, ax = plt.subplots()
for n in range(-3, 4):
    ax.axhline(limit_price(n, E, SIGMA, A), color="grey", linewidth=0.8)
    ax.text(0.01, limit_price(n, E, SIGMA, A), f" position {n:+d}", va="bottom", fontsize=8, transform=ax.get_yaxis_transform())
ax.axhline(bar.price, color="C3", linewidth=2, label="price tested")
ax.axhline(E, color="C0", linestyle="--", label="equilibrium (position 0)")
ax.set_xticks([])
ax.set_ylabel("price")
ax.set_title("The ladder: one price for every position")
ax.legend(loc="upper right")
plt.show()

# %% [markdown]
# ### The two-limit ladder, and when a market order is used
#
# Holding $n$ contracts, the strategy posts **two limit orders**: a buy for one contract at $P(n+1)$ and a sell for one at
# $P(n-1)$. They sit on the two adjacent rungs of the ladder around its position. Whichever fills moves the position one
# rung. Only one can fill at a time (the two prices differ: BUG-030 is what happens when they do not).
#
# But if the forecast already wants **more than one contract** more or less than you hold, a single
# step is too slow: the strategy posts one **market order** for the whole difference instead (and pays the spread, NOTE-022).
# Two more rules: a forecast below $-20$ drops the sell limit and one above $+20$ the buy limit, and a bar with a missing or
# non-positive input posts nothing at all (BUG-031). The table runs `mr_orders` at the bar above for
# different positions held:

# %%
def show(orders) -> str:
    """Orders as short text."""
    parts = []
    for order in orders:
        side = "buy" if order.is_buy else "sell"
        what = "market" if order.order_type is OrderType.MARKET else f"limit {order.limit_price:g}"
        parts.append(f"{side} {abs(order.qty)} {what}")
    return "; ".join(parts) or "none"


forecast_here = float(mr_forecast(bar.price, E, SIGMA))
wanted = optimal_position(forecast_here, A)
rows = {}
for held in range(-3, 6):
    rows[held] = {
        "wanted position (rounded)": int(np.round(wanted)),
        "wanted minus held": int(np.round(wanted - held)),
        "orders posted": show(mr_orders(bar_at(STAMP, held), settings.tick_size)),
    }
pd.DataFrame(rows).T.rename_axis("contracts held")

# %% [markdown]
# Read down the last column. Far from the wanted position (the rows that want two or more contracts' difference) a single market
# order jumps to it. Within one contract the two limits appear: the buy limit is the price of the rung above the position held and
# the sell limit the price of the rung below, so both prices fall as the position held rises.

# %% [markdown]
# ## Build it yourself
#
# Three exercises on the formulas of this notebook. Use the numbers given; there is no data to load.

# %% [markdown]
# ### Exercise 1: forecast and limit price by hand
#
# A bar sees a price of 2728.0, an equilibrium of 2735.0, a price vol of 20.0 points and an average position of 8 contracts. The
# scalar is 9.3 and the tick 0.25. The strategy holds nothing. Set:
#
# - `forecast` to the uncapped forecast;
# - `buy_limit_exact` to the price at which the unclipped wanted position would be **one contract**;
# - `buy_limit_ticked` to that price rounded to the tick.

# %%
EX1 = dict(price=2728.0, center=2735.0, vol=20.0, average=8.0, scalar=9.3, tick=0.25)
forecast = None  # TODO: uncapped forecast
buy_limit_exact = None  # TODO: price at which the wanted position is one contract
buy_limit_ticked = None  # TODO: the same, rounded to the tick

# %%
_f = float(mr_forecast(EX1["price"], EX1["center"], EX1["vol"], EX1["scalar"]))
_exact = limit_price(1, EX1["center"], EX1["vol"], EX1["average"], 1.0, EX1["scalar"])
_checks.check_close(forecast, _f, "forecast")
_checks.check_close(buy_limit_exact, _exact, "buy_limit_exact")
_checks.check_close(buy_limit_ticked, round_to_tick(_exact, EX1["tick"]), "buy_limit_ticked")

# %% [markdown]
# ### Exercise 2: a position from a price
#
# Same equilibrium (2735.0), price vol (20.0) and average position (8 contracts), but the price has fallen to 2690.0 and the strategy
# holds 12 contracts. Set `wanted_position` to the wanted position, rounded to whole contracts, and `order_qty` to the signed size of
# the single order the strategy posts. Work out the forecast first and check it against the cap.

# %%
EX2 = dict(price=2690.0, center=2735.0, vol=20.0, average=8.0, held=12)
wanted_position = None  # TODO: whole contracts the strategy wants
order_qty = None  # TODO: signed size of the order posted (positive buys)

# %%
_bar2 = Bar(
    date=pd.Timestamp("2024-01-02 10:00"),
    price=EX2["price"],
    position=EX2["held"],
    values={"equilibrium": EX2["center"], "price_vol": EX2["vol"], "average_position": EX2["average"]},
)
_orders2 = mr_orders(_bar2, 0.25)
_checks.check_close(
    wanted_position,
    int(np.round(optimal_position(float(mr_forecast(EX2["price"], EX2["center"], EX2["vol"])), EX2["average"]))),
    "wanted_position",
)
_checks.check_close(order_qty, _orders2[0].qty, "order_qty")

# %% [markdown]
# ### Exercise 3: which alignment looks ahead?
#
# Three daily values, stamped at midnight, and hourly bars on the second and third day. Two ways to give each bar a daily value:
# alignment A puts every daily value on the bars of its **own date**; alignment B first shifts the stamps one calendar day
# later (`known_next_day`). Both are printed. Assume the daily price is taken at some time of its date that is after the bars
# of the morning (as it is in the years where the daily price is the last hourly price of the day).
#
# Set `looking_ahead` to `"A"` or `"B"`; `leaked_value` to the value that alignment shows at
# 08:00 on the second day that **cannot yet exist** at that time; and `bars_affected` to the number
# of bars on the second day for which the two alignments disagree.

# %%
daily_toy = pd.Series([100.0, 110.0, 130.0], index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]))
bars_toy = pd.DatetimeIndex(
    ["2024-01-03 08:00", "2024-01-03 14:00", "2024-01-03 20:00", "2024-01-04 08:00"]
)
alignments = pd.DataFrame(
    {
        "A: own date": align_to_index(daily_toy, bars_toy),
        "B: known next day": align_to_index(known_next_day(daily_toy), bars_toy),
    }
)
alignments

# %%
looking_ahead = None  # TODO: "A" or "B"
leaked_value = None  # TODO: the value at 2024-01-03 08:00 that cannot exist yet
bars_affected = None  # TODO: bars on 2024-01-03 where A and B differ

# %%
_a, _b = alignments["A: own date"], alignments["B: known next day"]
_checks.check_true(
    None if looking_ahead is None else looking_ahead == "A",
    "looking_ahead",
    "Which alignment gives a bar a number belonging to a time after the bar?",
)
_checks.check_close(leaked_value, _a.iloc[0], "leaked_value")
_checks.check_close(bars_affected, int((_a.loc["2024-01-03"] != _b.loc["2024-01-03"]).sum()), "bars_affected")

# %% [markdown]
# ## The library way
#
# ### The strategy through `simulate_trades`
#
# Now the strategy on real data with the event loop of 07.1. We pass `simulate_trades` the hourly prices, the dict
# `values` (the daily values the order function reads, all lagged), the order function and the spread. `mr_orders` takes the
# tick size, so a small `lambda` supplies it. Recipe 26 is exactly this, wrapped; `run_mean_reversion` is the function
# it calls. The next cell runs all three and checks they agree to the last trade.

# %%
start = time.perf_counter()
trades_lagged = trades_frame(
    simulate_trades(hourly, values, lambda b: mr_orders(b, settings.tick_size), settings.spread)
)
seconds = time.perf_counter() - start
recipe = run_recipe("26")
library = run_mean_reversion(inputs)
recipe_qty, recipe_price = recipe.outputs["trade_qty__sp500"], recipe.outputs["trade_price__sp500"]
assert trades_lagged.index.equals(recipe_qty.index)
assert np.array_equal(trades_lagged["qty"].to_numpy(), recipe_qty.to_numpy())
assert np.allclose(trades_lagged["price"].to_numpy(), recipe_price.to_numpy())
assert trades_lagged.equals(library.trades)
print(f"the notebook's run equals recipe 26 and run_mean_reversion: {len(trades_lagged)} trades, loop time {seconds:.2f} s")

# %% [markdown]
# The assertions passed, so from here on we can use the notebook's own `values` and the library's recipe interchangeably.
#
# ### BUG-028: the look-ahead
#
# Everything so far is lagged. The original is not. Its equilibrium is a daily series reindexed to the hourly stamps
# with `method="ffill"`: the daily row stamped at **midnight** of day $t$ gives every hourly bar of day $t$ the
# equilibrium, price vol and average position computed from day $t$'s daily price. But that price was taken later in
# the day (07.1 measured when, and it changes). A bar at ten in the morning thus reads a number that
# includes a price from the afternoon: information from the **future**. The fix, used above, is `known_next_day`: the value of
# day $t$ counts from the next midnight, which is causal whatever the time of day of the daily price (NOTE-026).
#
# To see what the look-ahead does, we build the unlagged inputs in this notebook, the way the original reads them (align each
# daily series to the hourly stamps, no shift), and run the **same** `simulate_trades` and `mr_orders` on both.

# %%
values_unlagged = {
    "equilibrium": align_to_index(daily_center[5], index),
    "price_vol": align_to_index(daily_sigma, index),
    "average_position": inputs.average_position.dropna(),
}


def run_with(values_used: dict[str, pd.Series], prepared=inputs) -> tuple[pd.DataFrame, pd.Series]:
    """Trades and percentage returns of the strategy for a given set of daily values."""
    trades = trades_frame(
        simulate_trades(prepared.hourly_price, values_used, lambda b: mr_orders(b, settings.tick_size), settings.spread)
    )
    perc = perc_returns_from_trades(
        trades, prepared.fx, settings.multiplier, settings.capital, prepared.vol, settings.commission
    )
    return trades, perc


trades_unlagged, perc_unlagged = run_with(values_unlagged)
perc_lagged = library.perc_return
runs = {
    "daily values on their own date (original's reading)": (trades_unlagged, perc_unlagged),
    "daily values known from the next midnight (recipe 26)": (trades_lagged, perc_lagged),
}
comparison = pd.DataFrame(
    {
        name: {
            "trades": len(trades),
            "net return (sum, fixed capital)": float(perc.sum()),
            "monthly Sharpe ratio": calculate_stats(perc, Frequency.MONTH)["sharpe_ratio"],
        }
        for name, (trades, perc) in runs.items()
    }
).T
comparison.round(3)

# %% [markdown]
# Same data, same simulator, same order function, one difference: whether a bar may read the daily value of its own date.
# The look-ahead version looks **better** in net return and Sharpe ratio, and trades more. The lagged
# result is the one that could be known at the time, and it is worse. A quick sanity check that our unlagged build
# is the original's reading: the original script's own output is saved by this project as a golden master
# (`tests/fixtures/golden/26`), and the unlagged trades should equal it exactly.

# %%
GOLDEN = Path(afts3.__file__).resolve().parents[2] / "tests" / "fixtures" / "golden" / "26"
if GOLDEN.exists():
    original_qty = pd.read_parquet(GOLDEN / "trade_qty__sp500.parquet")
    original_price = pd.read_parquet(GOLDEN / "trade_price__sp500.parquet")
    same = (
        len(original_qty) == len(trades_unlagged)
        and bool((original_qty["date"].to_numpy() == trades_unlagged.index.to_numpy()).all())
        and bool((original_qty["value"].to_numpy() == trades_unlagged["qty"].to_numpy()).all())
        and bool(np.allclose(original_price["value"].to_numpy(), trades_unlagged["price"].to_numpy()))
    )
    print("unlagged run equals the original script's trades (golden master, stamps, sizes and prices):", same)
else:
    print("golden master not found in this checkout; skipping the comparison")

# %% [markdown]
# So the "unlagged" column is the original script's result, and the lagged column removes the look-ahead (and some information that was already known, see below). A picture of the
# two cumulative returns on fixed capital (returns exist only on trade dates, NOTE-021, see below):

# %%
fig, ax = plt.subplots()
for name, (_, perc) in runs.items():
    ax.plot(perc.fillna(0).cumsum(), label=name)
ax.axhline(0, color="black", linewidth=0.8)
ax.set_ylabel("cumulative return on fixed capital (1 = all the capital)")
ax.set_title("Same strategy, with and without the look-ahead")
ax.legend()
plt.show()

# %% [markdown]
# **How big is it, and where?** The effect is the difference between the two runs. We take it year by year. Alongside, for each year:
# the hour of day that best matches the daily price (07.1's method, again for the S&P 500 micro), and, as a direct measure of
# how much a bar learns from the lookup, the median of $|E^{\text{unlagged}}-E^{\text{lagged}}|/\sigma\times 9.3$: how far, in forecast units,
# the unlagged equilibrium differs from the lagged one.

# %%
def best_hour_by_year(code: str = CODE) -> pd.Series:
    """Hour of day whose hourly price is closest to the daily price, per year (hours with at least 30 days)."""
    prices = repo.hourly_prices(code)
    daily_prices = repo.daily_prices(code)["adjusted"]
    frame = pd.DataFrame({"price": prices})
    frame["date"] = frame.index.normalize()
    frame["hour"] = frame.index.hour
    by_hour = frame.groupby(["date", "hour"])["price"].last().reset_index()
    by_hour["gap"] = (by_hour["price"] - by_hour["date"].map(daily_prices)).abs()
    by_hour["year"] = by_hour["date"].dt.year
    best = {}
    for year, group in by_hour.dropna().groupby("year"):
        per_hour = group.groupby("hour")["gap"].agg(["size", "median"])
        best[year] = int(per_hour[per_hour["size"] >= 30]["median"].idxmin())
    return pd.Series(best)


def by_year(series: pd.Series) -> pd.Series:
    """Sum of a trade-date return series per calendar year."""
    return series.groupby(series.index.year).sum()


leak = ((values_unlagged["equilibrium"] - values["equilibrium"]).abs() / values_unlagged["price_vol"] * MR_SCALAR)
per_year = pd.DataFrame(
    {
        "net, unlagged": by_year(perc_unlagged),
        "net, lagged": by_year(perc_lagged),
        "trades, unlagged": trades_unlagged.groupby(trades_unlagged.index.year).size(),
        "trades, lagged": trades_lagged.groupby(trades_lagged.index.year).size(),
        "best hour of the daily price": best_hour_by_year(),
        "median equilibrium shift (forecast units)": leak.groupby(leak.index.year).median(),
    }
)
per_year["look-ahead gain (net unlagged minus lagged)"] = per_year["net, unlagged"] - per_year["net, lagged"]
per_year.index.name = "year"
gain = per_year["look-ahead gain (net unlagged minus lagged)"]
print("years where the unlagged run is better:", int((gain > 0).sum()), "of", len(gain), "| largest gain in", gain.idxmax(), "| smallest in", gain.idxmin())
shift = per_year["median equilibrium shift (forecast units)"]
print("median equilibrium shift: smallest", round(float(shift.min()), 2), "in", shift.idxmin(), "| largest", round(float(shift.max()), 2), "in", shift.idxmax(), "| ratio largest/smallest", round(float(shift.max() / shift.min()), 2))
per_year.round(3)

# %% [markdown]
# **What is measured.** Read the gain column against the line printed above it. The unlagged run does better in the
# years counted there, and the gain is largest in the year named. The "median equilibrium shift" column is the size of the
# lookup's effect on the forecast: its smallest and largest entries and their ratio are printed above. The shift is of the same order in
# every year but not constant, so a year's gain is not simply proportional to it.
#
# **What the gain is.** The unlagged run reads the daily value on its own date; the lagged run reads it one calendar day later. So the gap
# is the look-ahead **plus** extra staleness of the lagged run: where the daily price is an early-morning price, the lagged run does not
# use that day's later hours until the next day, although they were already known (the bug log's remark on BUG-028: the fix is more
# conservative than necessary there). The gap is therefore an upper bound on the look-ahead, not a measurement of it.
#
# **What NOTE-026 would lead us to expect, and what we see.** The look-ahead should be the largest when the daily price is the last hourly
# price of its date, because then a bar early in the day reads a price from late the same day. In the years where the best-matching hour is early
# in the morning the daily price is **not** later than most of the bars of its day, so those bars cannot be learning the future from it,
# and the gain should be smaller. The gain column does not show that clean pattern: of the two late-hour years (2021 and 2022) one has
# one of the smallest gains and the other one of the largest, and of the two early-morning years (2019 and 2020) one has a large gain
# and the other a middling one.
#
# **One plausible reason, not tested here.** The gain of a year is the difference of two sums over the trades of the trade columns,
# each trade a small loss or gain, so a year's number is noisy; the years with the most trades (see the trade columns, which follow the
# hourly price counts of 07.1) have the most room for a difference. The best hour is also only an estimate from a match
# (a gap that is zero in the last years and not in the early ones). The honest summary: the unlagged run is better in
# every year of the table (the gap is an upper bound on the look-ahead, see above), by a margin that varies, and this table cannot say why it varies.

# %% [markdown]
# ## Results and costs
#
# ### Where does the loss come from?
#
# Take the lagged run (recipe 26). The simulator pays costs in three places, and we measure each:
#
# - **commission**, a fixed amount per contract (here deflated through history by the vol, NOTE-001);
# - the **spread** paid by market orders (NOTE-022, the whole spread);
# - the **marketable limits** (NOTE-023): a limit order whose price was already beyond the price it was decided on when it was posted. It fills at its limit,
#   worse for you than that price, instead of at the price.
#
# To measure them we need the price each trade was **tested** against (`values_before`, as in 07.1) and, for the limit orders, the price
# the order was **decided** on, one row earlier. In this strategy only a market order is more than one contract, so
# `|qty| > 1` marks a market fill; the cell checks that against a count of market orders posted.

# %%
trades = trades_lagged
tested = values_before(hourly, trades.index)
row = index.get_indexer(trades.index)
assert (row >= 2).all() and not hourly.isna().any()
decided = hourly.iloc[row - 2].to_numpy()  # the price the order was decided on
qty, fill = trades["qty"].to_numpy(), trades["price"].to_numpy()
is_market = np.abs(qty) > 1

posted_market = 0


def counting(bar: Bar):
    """The strategy's order function, counting the bars that post a market order."""
    global posted_market
    orders = mr_orders(bar, settings.tick_size)
    posted_market += any(o.order_type is OrderType.MARKET for o in orders)
    return orders


simulate_trades(hourly, values, counting, settings.spread)
print("market orders posted:", posted_market, "| fills of more than one contract:", int(is_market.sum()))

# %% [markdown]
# The two counts are equal: every market order posted was filled (a market order always fills at the next price, 07.1). Now the three costs, in dollars and as a share of
# capital (the contract multiplier turns price points into dollars; the future is in dollars so no currency conversion is needed).

# %%
position = trades["qty"].cumsum()
mult, capital = settings.multiplier, settings.capital
gross_points = price_point_pnl(position, trades["price"])
gross = float((gross_points * mult * align_to_index(inputs.fx, gross_points.index)).sum() / capital)
commission = float(align_to_index(historic_costs(position, inputs.vol, settings.commission), position.index).sum() / capital)
net = float(perc_lagged.sum())
assert np.isclose(gross - commission, net)

excess = qty * (fill - tested.to_numpy()) * mult / capital  # what each fill paid beyond the price it was tested against
spread_paid = float(excess[is_market].sum())
beyond_at_posting = ~is_market & (((qty > 0) & (fill >= decided)) | ((qty < 0) & (fill <= decided)))
marketable = float(excess[beyond_at_posting].sum())

# the same two effects by recomputation: fill those orders at the tested price and see what the gross P&L does
def gross_with(prices: np.ndarray) -> float:
    """Gross P&L (share of capital) if the trades had these prices."""
    pnl = price_point_pnl(position, pd.Series(prices, index=trades.index)) * mult
    return float((pnl * align_to_index(inputs.fx, pnl.index)).sum() / capital)


at_tested_if_market = np.where(is_market, tested.to_numpy(), fill)
at_tested_if_marketable = np.where(beyond_at_posting, tested.to_numpy(), fill)
assert np.isclose(gross_with(at_tested_if_market) - gross, spread_paid, atol=0.01)
assert np.isclose(gross_with(at_tested_if_marketable) - gross, marketable, atol=0.01)

split = pd.DataFrame(
    {
        "share of capital": {
            "net return (recipe 26)": net,
            "plus commission": commission,
            "gross, at trade prices": gross,
            "plus spread paid by market orders": spread_paid,
            "plus marketable limits": marketable,
            "what is left: gross if neither cost existed": gross + spread_paid + marketable,
        },
        "fills": {
            "net return (recipe 26)": len(trades),
            "plus commission": len(trades),
            "gross, at trade prices": len(trades),
            "plus spread paid by market orders": int(is_market.sum()),
            "plus marketable limits": int(beyond_at_posting.sum()),
            "what is left: gross if neither cost existed": len(trades),
        },
    }
)
split["dollars"] = split["share of capital"] * capital
costs_total = commission + spread_paid + marketable
print("the three costs together:", round(costs_total, 4), "of capital, which is", round(costs_total / -net, 3), "of the net loss")
split.round(4)

# %% [markdown]
# Read the table from the top. The net return is gross minus commission (the first three rows add up: the cell asserts it).
# Going down, the spread and the marketable-limit effect were paid **inside** the gross number (they are in the trade prices), so we
# add them back to see what the trades would have made if they had been tested prices. The last row is what remains
# once all three costs are removed.
#
# **What is measured:** each of the three costs is only part of the loss; compare the last row with the net return. Even
# if these three costs did not exist, the trades of this strategy on this data would not have made money.
# So these three costs are a minority of the loss; the rest is in the trades themselves, under the simulator's fill prices.
#
# The marketable limits are those whose limit was already beyond the price they were decided on (a buy limit at or above it, a
# sell limit at or below it). There are far more limit fills than these: most limit orders fill because the price moved **through**
# the limit between two hourly prices, and the simulator fills them at the limit, not at the (further) price tested. We do not count that as a cost:
# the simulator fills at the limit rather than at the further price, which is what a price that crossed your limit would give you in a continuous market, so the choice
# may be close to a plausible real fill; whether it is, we cannot tell from hourly data, and it is an open question that moves the result. (The hourly rule of 07.1 omissions applies: we cannot see touches between hours.)
#
# The bug log (NOTE-023) gives other figures for this effect because they are for the original's **unlagged** run. The next cell
# applies the same measurement to the trades of the unlagged run and prints them.

# %%
def marketable_effect(trades_used: pd.DataFrame) -> tuple[int, float]:
    """Count and cost (share of capital) of limit fills beyond the decision price, against the price tested."""
    rows_ = index.get_indexer(trades_used.index)
    q_, f_ = trades_used["qty"].to_numpy(), trades_used["price"].to_numpy()
    tested_ = hourly.iloc[rows_ - 1].to_numpy()
    decided_ = hourly.iloc[rows_ - 2].to_numpy()
    beyond_ = (np.abs(q_) == 1) & (((q_ > 0) & (f_ >= decided_)) | ((q_ < 0) & (f_ <= decided_)))
    return int(beyond_.sum()), float((q_ * (f_ - tested_) * mult / capital)[beyond_].sum())


print("unlagged run (the original's reading): fills, cost =", marketable_effect(trades_unlagged), "| lagged run:", marketable_effect(trades_lagged))

# %% [markdown]
# Is it a Sharpe ratio effect too? The monthly Sharpe ratio of the lagged run, and if the marketable limits had filled at the price tested instead:

# %%
what_if = trades.copy()
what_if["price"] = at_tested_if_marketable
perc_what_if = perc_returns_from_trades(
    what_if, inputs.fx, mult, capital, inputs.vol, settings.commission
)
pd.Series(
    {
        "monthly Sharpe, recipe 26": calculate_stats(perc_lagged, Frequency.MONTH)["sharpe_ratio"],
        "monthly Sharpe, marketable limits filled at the price tested": calculate_stats(perc_what_if, Frequency.MONTH)["sharpe_ratio"],
        "net return, recipe 26": net,
        "net return, marketable limits filled at the price tested": float(perc_what_if.sum()),
    }
).round(3)

# %% [markdown]
# The what-if run is better and still negative: the conservative fill rule costs something, and does not explain the loss.
# What does? We can at least measure what happens after a fill. For every fill, the move of the **next hourly price** after the price tested, in
# price points per contract in the direction that favours the position just taken (positive: the price moved our way):

# %%
nxt = hourly.iloc[row].to_numpy()  # the hourly price that follows the price tested
move = np.sign(qty) * (nxt - fill)  # per contract
after_fill = pd.Series(
    {
        "limit fills (mean points per contract)": float(move[~is_market].mean()),
        "market fills (mean points per contract)": float(move[is_market].mean()),
        "for scale: spread paid by one market contract (points)": settings.spread,
        "for scale: commission of one contract (points)": settings.commission / mult,
    }
)
after_fill.round(3)

# %% [markdown]
# The price after the fill is the hourly price at the stamp the fill is booked on, one row after the price tested (so a stamp the
# loop has not yet looked at when it fills). **Measured:** on average the hourly price after a limit fill is further against the position than
# the fill price (a negative number), by an amount that is many times the spread and the commission of one contract. **One plausible reason, not tested:** a limit order fills when
# the price moves through it, so a fill is a sign that a move is under way, and at this horizon the moves in this sample
# tend to continue more than to reverse; buying a fall and selling a rise then loses. The selection (we only look at prices after
# a fill) also makes the number look worse than a fixed rule would. Treat it as a description of this sample.

# %% [markdown]
# ### P&L on trade dates, and losses beyond 100% of capital (NOTE-021)
#
# The script's profit and loss is built from the **trades**, not from every hour: it marks the position at the trade price on each trade date and
# divides the dollar P&L by the fixed capital. Three consequences:
#
# - the first trade has no previous position, so its commission is never charged (a NaN);
# - the position after the last trade is never marked to a price;
# - a return exists only on trade dates, so the Sharpe ratio is computed on **monthly** sums
#   (`Frequency.MONTH`): treating trade dates as business days (the natural frequency) would be wrong.
#
# We count and measure each.

# %%
last_price = float(hourly.iloc[-1])
final_position = int(position.iloc[-1])
unmarked = final_position * (last_price - float(trades["price"].iloc[-1])) * mult / capital
monthly = calculate_stats(perc_lagged, Frequency.MONTH)
natural = calculate_stats(perc_lagged)
print("trade-date returns:", len(perc_lagged), "| NaN rows:", int(perc_lagged.isna().sum()), "(the first trade's)")
print("contracts held after the last trade:", final_position, "| P&L of that position to the last hourly price, never counted:", round(unmarked, 4), "of capital")
print("Sharpe ratio, monthly sums:", round(monthly["sharpe_ratio"], 3), "| treating trade dates as business days:", round(natural["sharpe_ratio"], 3))

# %% [markdown]
# The unmarked position is worth little next to the loss, so that omission does not matter much in this run. The two Sharpe ratios
# differ by a lot because the second treats trade dates (several a day, then days with none) as if they
# were 256 evenly spaced periods a year. Only the first is meaningful here.
#
# **Fixed capital.** Every return is a dollar P&L divided by the **same** capital, whatever has happened to the account. Adding
# the returns up gives "the share of the starting capital won or lost". If the sum reaches minus one, all the capital
# is gone; the script goes on trading anyway and the sum goes beyond. Where does our run cross that line?

# %%
cumulative = perc_lagged.fillna(0).cumsum()
crossed = cumulative[cumulative < -1]
dollars = cumulative * capital
print("net return on fixed capital:", round(net, 3), "| in dollars:", round(net * capital))
print("first trade date at which the cumulative return is below -1:", crossed.index[0] if len(crossed) else "never")
print("lowest cumulative return:", round(float(cumulative.min()), 3), "on", cumulative.idxmin())
fig, ax = plt.subplots()
ax.plot(dollars)
ax.axhline(-capital, color="C3", linestyle="--", label="all the starting capital")
ax.set_ylabel("cumulative P&L, dollars")
ax.set_title("A fixed-capital loss beyond the capital")
ax.legend()
plt.show()

# %% [markdown]
# The dashed line is the whole starting capital. The curve crosses it on the date printed and ends below it. **A real account would not have
# survived that:** the broker would have asked for more margin or closed the positions, or you would have stopped, long before. The backtest
# keeps trading with money that, in the account, would no longer be there, and keeps measuring everything against the starting
# capital. That is why a loss above 100 per cent appears: it is not a leveraged return, it is the sum of dollar losses
# larger than the dollars the account started with. It is also a reminder that a fixed-capital number is a way of summarising a
# series of trades, not the history of one account.

# %% [markdown]
# ### Stale daily data (NOTE-024)
#
# The strategy needs daily data for the equilibrium and the vol. For the S&P 500 micro the daily file ends **before** the hourly one.
# The equilibrium is then frozen at its last value while hourly bars go on. We measure it: the daily end, the hourly end, the
# bars and trades after, and the same run cut at the daily end (`replace` swaps the hourly series in the inputs).

# %%
daily_end = inputs.adjusted.index[-1]
after = index > daily_end + pd.Timedelta(days=1)
late_trades = int((trades.index > daily_end + pd.Timedelta(days=1)).sum())
frozen = center_lagged.loc[daily_end + pd.Timedelta(days=1):].nunique()
cut_inputs = replace(inputs, hourly_price=hourly.loc[: daily_end + pd.Timedelta(days=1)])
cut = run_mean_reversion(cut_inputs)
print("daily data end:", daily_end.date(), "| hourly data end:", index[-1].date())
print("hourly bars after the day following the daily end:", int(after.sum()), "| trades on them:", late_trades, "| distinct equilibrium values from then on:", int(frozen))
print("net return, full sample:", round(net, 3), "| cut at the daily end:", round(float(cut.perc_return.sum()), 3))

# %% [markdown]
# The equilibrium stays at one value after the daily file ends, and the strategy goes on trading against a stale reference. The
# cut run's net return is close to the full one, so the stale month is not what drives the result; it does show a limit of this
# data. The **sparse** hourly years are the other limit: fills are tested only a few times a day, so a year with few prices tests few
# limits. The next table puts the median number of hourly prices per day beside each year's trades and net return (lagged run):

# %%
prices_per_day = hourly.groupby(hourly.index.normalize()).size()
sparse = pd.DataFrame(
    {
        "median hourly prices per day": prices_per_day.groupby(prices_per_day.index.year).median(),
        "trades": per_year["trades, lagged"],
        "net return": per_year["net, lagged"],
        "net per trade (basis points of capital)": per_year["net, lagged"] / per_year["trades, lagged"] * 1e4,
    }
)
sparse.index.name = "year"
print("share of the total net return earned from 2018 on:", round(float(per_year.loc[2018:, "net, lagged"].sum() / per_year["net, lagged"].sum()), 3))
sparse.round(2)

# %% [markdown]
# The years with few prices a day have few trades. The loss per trade is not clearly different between the sparse years and the
# dense ones, so the table does not show that sparse data is *why* the strategy loses; it shows that the first years carry little
# weight in the total (few trades). The printed share says how much of the total comes from 2018 on.

# %% [markdown]
# ## Experiment: does the loss depend on the open choice of `com`?
#
# BUG-006 is open: $c=5$ (kept) or a span of five ($c=2$)? We rerun the strategy, lagged, with other values of `com`. This is **not a search for a better
# setting**: it only checks whether the finding of losses depends on that one choice. The equilibrium is built with
# `equilibrium(..., com=...)` and the other daily values stay as in the recipe.

# %%
rows = {}
for com in (2, 5, 10, 20):
    values_com = dict(values, equilibrium=equilibrium(inputs.adjusted, index, com=com))
    trades_c, perc_c = run_with(values_com)
    rows[f"com = {com}"] = {
        "trades": len(trades_c),
        "net return (fixed capital)": float(perc_c.sum()),
        "monthly Sharpe ratio": calculate_stats(perc_c, Frequency.MONTH)["sharpe_ratio"],
        "mean |forecast|": float(mr_forecast(hourly, values_com["equilibrium"], values["price_vol"]).abs().mean()),
    }
pd.DataFrame(rows).T.round(3)

# %% [markdown]
# Every row loses. The size of the loss varies with `com`, none is close to zero, and a longer memory trades less (fewer
# trades, a smaller loss) while its mean forecast drifts further from the target of ten. Fewer trades and a smaller loss is what one would
# expect of a strategy that loses on average on each trade: trading less loses less. This is a reading
# of four runs of one instrument and one history. Do not read the table as a ranking of `com`: the last row has the best Sharpe
# ratio of the four and still loses, and nothing here says that setting is better.
#
# More to try, in your own copy:
#
# - Change the tick size in `settings` for a run (`replace(settings, tick_size=...)`) and see how the trade count moves.
# - Run `run_mean_reversion` on `"US10"` and `"US2"` (build the inputs with `MEAN_REVERSION_SETTINGS`) and compare the three instruments' nets.
# - Set the spread to zero in a run: how much of the loss does it remove? Compare with the split above.

# %% [markdown]
# ## Pitfalls
#
# - **Never read a daily value on its own date in an hourly backtest** (BUG-028): the row is stamped at midnight and the price is from later,
#   at a time that varies by instrument and year (NOTE-026). Count it as known from the next midnight.
# - **A return above 100 per cent of fixed capital is a sign that the account would have been closed**, not a leveraged success (NOTE-021).
#   Compute the number in dollars and compare it with the capital.
# - **Do not compare Sharpe ratios of trade-date series at the natural frequency**: use monthly sums.
# - **The unnamed constants.** The scalar 9.3 and the `com` of 5 come with no explanation in the code; this notebook measures what they do and
#   leaves BUG-006 open.
# - **Costs are not the whole story.** Here they explain a minority of the loss. Removing these three costs would still leave a loss in this sample.
# - **One instrument, one history.** A Sharpe ratio from one instrument and a few years of dense data is noisy.
# - **Not financial advice.** Nothing here suggests the strategy works; paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The **equilibrium** is an exponentially weighted average of daily prices; the **forecast** is the gap to it in units of the **price vol**,
#   times 9.3, capped at $\pm 20$; the wanted position is the forecast times the **average position** over ten.
# - The **forecast scalar** 9.3 is meant to give a mean absolute forecast of ten; the measurement is close under the original's own reading and
#   further off once the look-ahead is removed, so BUG-006 stays open.
# - The strategy solves for the **limit price** at which the wanted position is one contract more or less and posts the **two-limit ladder**; a
#   **market order** is used when the wanted position is more than one contract away.
# - **Look-ahead (BUG-028):** reading a daily value on its own date lets a bar use a later price; the same simulator, run both ways, shows
#   the unlagged run is better in every year of the table (an upper bound on the look-ahead), by a margin we cannot explain from the daily price's time of day.
# - On this data the strategy **loses** in every version, and by more than the capital. Commission, spread and the marketable-limit rule explain
#   a minority of the loss.
# - **Fixed capital (NOTE-021):** returns are on the starting capital, so a loss above 100 per cent is possible; a real account would have been closed.
# - **Stale daily data (NOTE-024):** the equilibrium freezes when the daily file ends; the early hourly years are sparse.
#
# ## Glossary terms
#
# - **Equilibrium**, **Price vol**, **Mean-reversion forecast**, **Limit-price ladder**, **Fixed capital**,
#   **Known from the next midnight**.
# - **Forecast scalar**, **Centre of mass** (`com`), **Average position**, **Look-ahead (bias)**, **Market order**, **Limit order**,
#   **Marketable limit order**, **Event loop** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 26.
# - Previous: [07.1](07_1_hourly_data_orders_fills.ipynb), *Hourly data, orders and fills*.
# - Next: [07.3](07_3_mean_reversion_overlays.ipynb), *Safer mean reversion with overlays*.
