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
# # 07.1 Hourly data, orders and fills
#
# ## Where this comes from
#
# Every strategy so far looked at one price a day and decided once a day. Chapter 26 of the
# book trades much faster: it looks at an **hourly** price series and, on every hourly price,
# posts orders that may or may not be filled by the next one. A daily backtest never has to ask
# "what exactly happened to my order?"; an hourly one does. This notebook builds the vocabulary
# and the machinery for that question, on small toys you can follow by hand, and then measures
# the data they will run on. Notebook 07.2 uses all of it for the strategy itself.
#
# | | |
# |---|---|
# | AFTS chapter | 26 (fast mean reversion): the simulator part |
# | Original files | `legacy/afts_original/chapter26.py` (`Order`, `OrderType`, `ListOfOrders`, `Trade`, `fill_market_order`, `fill_limit_order`, `fill_order`, `fill_list_of_orders`, `calculate_trades_for_instrument`) |
# | `afts3` modules | `afts3.backtest.event` (`orders`, `fills`, `simulator`, `pnl`), `afts3.timeseries` (`values_before`) |
# | Recipe id | `26` (`afts3.chapters.run_recipe("26")`, used lightly here) |
# | Bug-log entries | [BUG-031](../docs/bug-log.md) (a NaN that fills), [BUG-030](../docs/bug-log.md) (two limits at one price), [NOTE-020](../docs/bug-log.md), [NOTE-022](../docs/bug-log.md), [NOTE-023](../docs/bug-log.md) (what the fill rules leave out), [NOTE-024](../docs/bug-log.md) (sparse hourly data), [NOTE-026](../docs/bug-log.md) (the time of day of a daily price) |
#
# What the original does, read from the code: a loop walks through the hourly stamps one by
# one. At each stamp it takes the **previous** hourly price, tests the orders posted at the
# stamp before against it, updates the position, and then asks a function for the next orders.
# A **market order** is filled at that price plus (buy) or minus (sell) the bid-ask spread; a
# **limit order** is filled at its limit price if the price is at or beyond it. Everything in
# this notebook follows from those two rules.

# %% [markdown]
# ## Why this matters
#
# 1. **A backtest is only as good as its fill rules.** A strategy that trades often lives or dies
#    on what it pays each time it trades. The rules are simple, and every simple rule leaves
#    something out. We list what, and show each omission in a small example, so that you
#    know which way the simulator errs.
# 2. **The data decides what the simulator can see.** Hourly prices are sparse in the early
#    years, and the daily price that the strategy also uses is not taken at the same time of day
#    throughout. Both facts will matter in 07.2, and both are measured here.
# 3. **A loop, not a formula.** The orders at one stamp depend on the position, which depends on
#    which earlier orders were filled. That path-dependence is why this simulator is an event
#    loop, and it is the reason to write the loop out on five prices before trusting it on
#    thousands.
# 4. **Silent errors are the dangerous ones.** The original lets a NaN limit price "fill" and
#    carries on (BUG-031). We reproduce that on a toy and see what it does to a profit and loss
#    total.

# %% [markdown]
# ## Learning objectives
#
# - Describe the hourly data: how many prices there are per day, in which years, and what the
#   gaps between them look like.
# - Measure at which time of day the daily price of an instrument is taken, in each year, and say
#   why that stops you calling it "the close".
# - Define a market order, a limit order, the bid-ask spread and the tick size, and apply the
#   fill rules to a list of orders by hand.
# - Name four things the fill rules leave out (NOTE-020, NOTE-022, NOTE-023) and show one of them
#   on an example.
# - Trace the event loop on a five-bar toy, and explain why a vectorised backtest cannot replace it.
# - Explain BUG-031 and what the library does instead.
#
# ## Prerequisites
#
# - 00.3 (the data files), 03.2 (spread, commission and cost per contract), 06.4 and earlier for
#   the general habit of checking a backtest against a hand calculation.

# %% [markdown]
# ## Intuition first
#
# ### Hourly data and its gaps
#
# The repository holds, for three instruments, a daily price file and an hourly one. The hourly
# file is a list of timestamps with one price each. It is not a regular grid: there is no price
# for hours when nothing was recorded, and (we will see) in the early years there are only a
# few per day. We load the three instruments of chapter 26 (S&P 500 micro future, 10-year and
# 2-year US Treasury note futures) and describe what we have.

# %%
import time

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.returns import price_point_pnl
from afts3.backtest.event.fills import (
    fill_limit_order,
    fill_market_order,
    fill_orders,
    round_to_tick,
)
from afts3.backtest.event.orders import ListOfOrders, Order, OrderType
from afts3.backtest.event.simulator import simulate_trades
from afts3.backtest.event.pnl import trades_frame
from afts3.chapters import MEAN_REVERSION_SETTINGS, run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.timeseries import values_before

repo = ParquetRepository()
CODES = ["SP500_micro", "US10", "US2"]
hourly = {code: repo.hourly_prices(code) for code in CODES}
daily = {code: repo.daily_prices(code) for code in CODES}
pd.DataFrame(
    {
        code: {
            "hourly prices": len(hourly[code]),
            "first hourly stamp": hourly[code].index[0],
            "last hourly stamp": hourly[code].index[-1],
            "daily rows": len(daily[code]),
            "first daily date": daily[code].index[0].date(),
            "last daily date": daily[code].index[-1].date(),
        }
        for code in CODES
    }
).T

# %% [markdown]
# The hourly series start much later than the daily ones (compare the first-stamp columns), so a strategy that
# needs both (07.2 does) can only run on the hourly history. For two of the three instruments
# the daily file also ends earlier than the hourly one: compare the "last daily date" and "last hourly stamp" columns
# (NOTE-024; we measure its effect in 07.2).
#
# How many hourly prices per day are there? The next table takes, for each calendar year, the
# **median** number of hourly prices on the days that have at least one.

# %%
per_day = {code: hourly[code].groupby(hourly[code].index.normalize()).size() for code in CODES}
prices_per_day = pd.DataFrame(
    {code: per_day[code].groupby(per_day[code].index.year).median() for code in CODES}
)
prices_per_day.index.name = "year"
prices_per_day

# %%
fig, ax = plt.subplots()
prices_per_day.plot(kind="bar", ax=ax)
ax.set_ylabel("median hourly prices per day")
ax.set_title("Hourly data is sparse in the first years")
plt.show()

# %% [markdown]
# Read each column from top to bottom. Until a certain year there are only a handful of prices
# per day; then the count jumps. The jump is not in the same year for the three instruments:
# the S&P 500 micro and the 2-year note jump in the same year, the 10-year note in a later one,
# and all three fall back to a lower count afterwards. This matters because a limit order is tested **only
# against the prices that exist**: with a few prices a day, the simulator looks at the market a
# few times a day.
#
# What do the stamps of one day look like in a sparse year and in a dense one? One day of each for
# the S&P 500 micro (the first day with prices in March of the year):

# %%
def stamps_of_first_day(code: str, year: int) -> list[str]:
    """Time of day of every hourly price on the first day of March of ``year``."""
    series = hourly[code].loc[f"{year}-03-01":f"{year}-03-31"]
    first_day = series.index[0].normalize()
    return [t.strftime("%a %Y-%m-%d %H:%M") for t in series.loc[str(first_day.date())].index]


for year in (2016, 2019):
    print(year, stamps_of_first_day("SP500_micro", year))

# %% [markdown]
# Now the gaps between consecutive prices, for the S&P 500 micro, by year: the median gap in
# hours, and the longest gap in days. The longest gaps are weekends and holidays; the median
# says how often the simulator gets to look.

# %%
spx = hourly["SP500_micro"]
gap_hours = spx.index.to_series().diff().dt.total_seconds() / 3600
gaps = pd.DataFrame(
    {
        "median gap (hours)": gap_hours.groupby(gap_hours.index.year).median(),
        "longest gap (days)": gap_hours.groupby(gap_hours.index.year).max() / 24,
    }
)
gaps.index.name = "year"
gaps.round(2)

# %% [markdown]
# ### What is a "daily price"?
#
# The daily file has one row per date, stamped at **midnight** of that date. It is tempting to
# read the row as "the close of that day". The data does not say that, and we can test it,
# because the hourly file holds prices from the same dates. For each year we ask: **at which hour
# of the day is the hourly price closest to the daily price of the same date?** The method, step by step:
#
# 1. For every date and every hour that has an hourly price, take the last hourly price in that
#    hour and its distance (in price points) from the daily price of the date.
# 2. Per year and hour, take the median distance over days. Keep hours with at least thirty
#    days in the year, so that one odd day does not decide.
# 3. The best hour is the one with the smallest median distance. A distance of zero means the
#    daily price **is** an hourly price of that date.
#
# We also report how often the daily price equals the **last** hourly price of the date. The
# hour is the hour stamped in the hourly file; the notebook does not need to know a time zone.

# %%
def daily_price_hour(code: str) -> pd.DataFrame:
    """Best-matching hour of day, its median gap, and share of days equal to the last hourly price."""
    hourly_prices = hourly[code]
    daily_prices = daily[code]["adjusted"]
    frame = pd.DataFrame({"price": hourly_prices})
    frame["date"] = frame.index.normalize()
    frame["hour"] = frame.index.hour
    by_hour = frame.groupby(["date", "hour"])["price"].last().reset_index()
    by_hour["daily"] = by_hour["date"].map(daily_prices)
    by_hour = by_hour.dropna()
    by_hour["gap"] = (by_hour["price"] - by_hour["daily"]).abs()
    by_hour["year"] = by_hour["date"].dt.year
    rows = {}
    for year, group in by_hour.groupby("year"):
        per_hour = group.groupby("hour")["gap"].agg(days="size", gap="median")
        per_hour = per_hour[per_hour["days"] >= 30]
        best = per_hour["gap"].idxmin()
        rows[year] = {"best hour": int(best), "median gap": float(per_hour.loc[best, "gap"])}
    last_of_day = frame.groupby("date")["price"].last()
    last_of_day = last_of_day[last_of_day.index.isin(daily_prices.dropna().index)]  # only dates that have a daily price
    equal = ((last_of_day - daily_prices.reindex(last_of_day.index)).abs() < 1e-9)
    shares = equal.groupby(last_of_day.index.year).mean()
    table = pd.DataFrame(rows).T
    table["best hour"] = table["best hour"].astype(int)
    table["share of days equal to the last hourly price"] = shares
    table.index.name = "year"
    return table


hour_tables = {code: daily_price_hour(code) for code in ["SP500_micro", "US10"]}
pd.concat(hour_tables, axis=1).round(3)

# %% [markdown]
# Read the S&P 500 micro block first. In the first years the best hour is mid-afternoon, but the
# median gap is several index points: no hourly price equals the daily one, so the two files were
# not cut from the same source at the same moment. In a later year the best hour moves to the
# small hours of the morning. In the last two years the gap is zero and the best hour is the same
# every year: the daily price is an hourly price, on most days (see the last column) the last one of the date.
# The 10-year note block tells a different story: a zero gap at a late hour already in earlier
# years, then a gap that is small but not zero for one year.
#
# **What is measured:** the hour that best matches changes over the sample, and differs between
# instruments. **What is a plausible reason** (the bug log, NOTE-026, does not go further): the
# daily and the hourly file come from different sources or sampling times. We cannot read the
# daily price's time of day from a label, only estimate it from a match. So in this book a daily
# row is **a price taken at some time of that date, at a time that changes**; we never call it "the close". 07.2 shows why this matters for look-ahead.

# %% [markdown]
# ### Orders: market and limit
#
# Suppose you want to buy one contract. There are two basic ways to ask.
#
# - A **market order** says "buy now, at whatever the market charges". It is certain to be
#   filled and pays the **bid-ask spread**: you buy at the **ask** (the higher price) and sell at
#   the **bid** (the lower one), so a buy followed at once by a sell loses the spread.
# - A **limit order** says "buy only at this price or better". It costs nothing extra when it
#   fills, but it may never fill if the market does not come to your price. A *buy* limit is
#   below the market, a *sell* limit above it, when you are being patient.
#
# The **tick size** is the smallest step a price can move; a limit price must be a whole
# number of ticks, so we round to the tick (next section). In the data that the strategy of 07.2 uses, these are the
# settings of the chapter's script; the table converts them to dollars.

# %%
rows = {}
for code in CODES:
    s = MEAN_REVERSION_SETTINGS[code]
    rows[code] = {
        "multiplier": s.multiplier,
        "tick size (price)": s.tick_size,
        "spread (price)": s.spread,
        "spread in ticks": s.spread / s.tick_size,
        "one tick, $": s.tick_size * s.multiplier,
        "spread, $ per contract": s.spread * s.multiplier,
        "commission, $ per contract": s.commission,
        "buy then sell one contract at market, $": 2 * s.spread * s.multiplier,
        "... as share of capital": 2 * s.spread * s.multiplier / s.capital,
    }
pd.DataFrame(rows).T

# %% [markdown]
# The last two columns are what one round trip at market costs in spread alone, before any commission, in
# dollars and as a share of the capital of the chapter's script. It looks small; a strategy that
# trades thousands of times does it thousands of times.
#
# In code, an order is an `Order` with a type, a signed quantity (positive buys, negative sells) and,
# for a limit order, a price. The orders posted at one stamp are a `ListOfOrders`.

# %%
buy_market = Order(OrderType.MARKET, 2)
buy_limit = Order(OrderType.LIMIT, 1, 99.5)
sell_limit = Order(OrderType.LIMIT, -1, 101.0)
posted = ListOfOrders([buy_market, buy_limit, sell_limit])
print("posted:", [(o.order_type.value, o.qty, o.limit_price) for o in posted])
print("without the buy limits:", [(o.order_type.value, o.qty) for o in posted.drop_buy_limits()])

# %% [markdown]
# ### The fill rules
#
# Take one hourly price, 100.00, a spread of 0.25 and a tick of 0.25. The rules the original
# uses:
#
# | order | fills when | at |
# |---|---|---|
# | market buy | always | price plus the spread |
# | market sell | always | price minus the spread |
# | buy limit | price is at or below the limit | the **limit** |
# | sell limit | price is at or above the limit | the **limit** |
#
# Six orders against that one price:

# %%
PRICE, SPREAD = 100.0, 0.25
STAMP = pd.Timestamp("2024-01-02 10:00")
cases = {
    "market buy 2": Order(OrderType.MARKET, 2),
    "market sell 2": Order(OrderType.MARKET, -2),
    "buy limit 99.50": Order(OrderType.LIMIT, 1, 99.5),
    "buy limit 100.50": Order(OrderType.LIMIT, 1, 100.5),
    "sell limit 100.50": Order(OrderType.LIMIT, -1, 100.5),
    "sell limit 99.00": Order(OrderType.LIMIT, -1, 99.0),
}
rows = {}
for name, order in cases.items():
    trade = fill_orders(ListOfOrders([order]), PRICE, STAMP, SPREAD)
    rows[name] = {
        "filled": trade.filled,
        "contracts": trade.qty,
        "fill price": trade.price if trade.filled else np.nan,
        "fill price minus price": trade.price - PRICE if trade.filled else np.nan,
    }
pd.DataFrame(rows).T

# %% [markdown]
# Look at the last column: a positive number is a worse price for a buyer and a negative number a
# worse price for a seller, so every row that fills is against you. A market order always pays against you. So does a limit order that was
# *already* beyond the market: the "buy limit 100.50" fills at 100.50 although the price is 100.00, and
# the "sell limit 99.00" fills at 99.00. A real exchange would fill such an order at the market
# price or better. The original fills it at the limit, which is **worse for you**. That is
# NOTE-023, kept on purpose as a conservative choice. The two limits that sit on the patient
# side, "buy limit 99.50" and "sell limit 100.50", do not fill.
#
# Two orders in one list may fill only if they are at different prices. A buy limit and a sell
# limit at the same price would both fill against it, which cannot happen at a single level, and
# the library refuses (this is what BUG-030 hit when a coarse tick made the two limits of 07.2's
# strategy round to the same price):

# %%
try:
    fill_orders(
        ListOfOrders([Order(OrderType.LIMIT, 1, 100.0), Order(OrderType.LIMIT, -1, 100.0)]),
        PRICE,
        STAMP,
        SPREAD,
    )
except ValueError as error:
    print("ValueError:", error)

# %% [markdown]
# ### What the fill rules leave out
#
# Four omissions, each of which moves the simulator's answer in a known direction or a direction
# we cannot tell. Three have a small example here; the fourth is a matter of timing.
#
# **1. The whole spread, not half (NOTE-022).** If the hourly price were the middle of the bid and the ask, a
# real market buy would pay half the spread above it and a sell half below, so a round trip would
# cost one spread. The simulator charges the whole spread each way, so a round trip costs two.
# The data does not say whether an hourly price is a middle price, a last trade or something else; if it is a middle price, the rule is
# conservative. The next cell shows a round trip at one price.

# %%
buy = fill_market_order(Order(OrderType.MARKET, 1), PRICE, STAMP, SPREAD)
sell = fill_market_order(Order(OrderType.MARKET, -1), PRICE, STAMP, SPREAD)
print("buy fills at", buy.price, "| sell fills at", sell.price)
print("round trip loses", buy.price - sell.price, "price points; the spread is", SPREAD)

# %% [markdown]
# **2. A limit that is already beyond the market fills at its limit (NOTE-023).** We saw it in
# the table above. In 07.2 we count how many fills of the real run are of this kind and what they cost.
#
# **3. Limits are tested once per price, so touches between two prices are missed.** Take a
# price path that goes from 100 to 101 over an hour but dips to 99 in between; a buy limit at
# 99.50 would have filled in a real market, and the simulator never knows:

# %%
dip = fill_limit_order(Order(OrderType.LIMIT, 1, 99.5), 101.0, STAMP)
print("buy limit 99.50 tested against the next price, 101:", "filled" if dip.filled else "not filled")

# %% [markdown]
# **4. Orders are decided on one price and tested against the next (NOTE-020).** The loop
# below shows it; there is also no delay, no queue, no partial fill and no effect of your own
# size on the price. All of these are absent from the model, and a real trader would meet them.
# The omissions do not all push the same way: the first two cost you, the third can lose fills
# that a real market would give, and which way the others go we do not measure here.
#
# ### Rounding to the tick
#
# A limit price comes from a formula and is rarely a whole number of ticks. `round_to_tick`
# moves it to the nearest multiple of the tick:

# %%
examples = {
    "S&P micro, tick 0.25": (0.25, [2741.37, 2741.10, 2741.125, 2741.375]),
    "10-year, tick 1/64": (1 / 64, [111.3961, 111.4100]),
}
rows = {}
for name, (tick, prices) in examples.items():
    for price in prices:
        rounded = round_to_tick(price, tick)
        rows[(name, price)] = {
            "ticks": rounded / tick,
            "rounded": rounded,
            "moved by (ticks)": (rounded - price) / tick,
        }
pd.DataFrame(rows).T

# %% [markdown]
# No price moves by more than half a tick. The two prices that are exactly half way between two
# ticks (2741.125 and 2741.375) go to the **even** number of ticks, one down and one up: that is what
# `numpy.round`, which the function uses, does with exact halves. It is a detail, but it means
# "round half up" is not what you get.

# %% [markdown]
# ## The maths, explained
#
# There is little maths here; the rules are comparisons. Write $p$ for the price an order is
# tested against, $s$ for the spread and $L$ for a limit price.
#
# $$ \text{market buy at } p + s,\qquad \text{market sell at } p - s $$
# $$ \text{buy limit } L \text{ fills at } L \text{ if } p \le L,\qquad
#    \text{sell limit } L \text{ fills at } L \text{ if } p \ge L $$
#
# - $s$ is a price difference, so the **cost of a market order in dollars** is $s$ times the
#   contract multiplier times the number of contracts. Dividing by capital gives a share of capital, the unit in which
#   this chapter reports returns.
# - A buy limit fills when the price is **low** enough: $p \le L$. If $p$ is far below $L$ the
#   order still fills at $L$, not at $p$ (the rule of NOTE-023).
# - The difference between a fill price and $p$, times the signed quantity, is what the rule
#   cost you relative to trading at $p$. For a buy limit it is $L-p$ if $p<L$ and zero if $p=L$.
#   It is never negative: the rules never give you a better price than the one tested.
#
# ### The event loop on five prices
#
# The simulator works through the hourly stamps, from the second one on. At each stamp:
#
# 1. take the price of the **previous** row (a price known strictly before this stamp);
# 2. if that price is missing, skip the stamp and keep the pending orders;
# 3. test the pending orders against it; a fill updates the position and is stamped with this bar;
# 4. call the **order function** with the bar (stamp, price, position) to get the orders for the next stamp.
#
# The orders it returns **replace** the pending ones: an order that does not fill at the very
# next price is dropped, not left resting. (The strategy of 07.2 posts new orders at every bar anyway.)
# Because the price used at a stamp is the previous row's, an order decided on a price is
# tested against the *next* one, and the loop never uses the last row. The `Bar` the order
# function receives is `Bar(date, price, position, values)`; `values` holds the daily inputs a
# strategy may need and is empty in the toy.
#
# Our toy strategy has two rules. When flat it posts a buy limit half a point below the price it
# sees. When long it posts a sell limit one point above. It never holds more than one contract.
# Prices come from a five-row hourly series, and the tick and spread are both 0.25.

# %%
TOY_TICK = TOY_SPREAD = 0.25


def toy_orders(bar):
    """Toy strategy: buy half a point below the price when flat, sell a point above when long."""
    if bar.position == 0:
        return ListOfOrders([Order(OrderType.LIMIT, 1, round_to_tick(bar.price - 0.5, TOY_TICK))])
    return ListOfOrders([Order(OrderType.LIMIT, -1, round_to_tick(bar.price + 1.0, TOY_TICK))])


def describe(orders) -> str:
    """Orders as a short text."""
    if not orders:
        return "none"
    parts = []
    for order in orders:
        side = "buy" if order.is_buy else "sell"
        if order.order_type is OrderType.MARKET:
            parts.append(f"{side} {abs(order.qty)} market")
        else:
            parts.append(f"{side} {abs(order.qty)} limit {order.limit_price:g}")
    return "; ".join(parts)


def trace(prices, order_function=toy_orders, spread=TOY_SPREAD):
    """Run ``simulate_trades`` and return (trace table, trades) of the loop."""
    index = pd.date_range("2024-01-02 09:00", periods=len(prices), freq="h")
    series = pd.Series(prices, index=index, dtype=float)
    log = []

    def logged(bar):
        orders = order_function(bar)
        log.append(
            {
                "stamp": bar.date.strftime("%H:%M"),
                "price tested": bar.price,
                "position after fills": bar.position,
                "posted": describe(orders),
            }
        )
        return orders

    trades = simulate_trades(series, {}, logged, spread)
    table = pd.DataFrame(log)
    table.insert(2, "pending (posted at the previous row)", ["none"] + table["posted"].tolist()[:-1])
    fills = {t.fill_date.strftime("%H:%M"): t for t in trades}
    table.insert(
        3,
        "fill",
        [f"{fills[s].qty:+d} at {fills[s].price:g}" if s in fills else "-" for s in table["stamp"]],
    )
    return table, trades


TOY_PRICES = [100.0, 99.0, 100.5, 101.0, 100.0]
print("the five prices:", dict(zip(pd.date_range("2024-01-02 09:00", periods=5, freq="h").strftime("%H:%M"), TOY_PRICES)))
toy_table, toy_trades = trace(TOY_PRICES)
toy_table

# %% [markdown]
# Read it row by row; this is the whole algorithm.
#
# - The first stamp (09:00) is not in the table: the loop starts at the second.
# - At 10:00 the price tested is the first price. Nothing is pending. The toy is flat, so it
#   posts a buy limit half a point below.
# - At 11:00 the price tested is the second one. The pending buy limit is at or above it, so it fills **at its
#   limit**, not at the price (compare the fill with the price tested), and the position becomes one. The
#   toy now posts a sell limit one point above the price it sees.
# - At 12:00 the third price is at or above that sell limit, which fills at its limit. The toy is flat again and posts a buy.
# - At 13:00 the fourth price does not reach the pending buy limit; nothing fills.
# - The fifth price is never tested against anything: the table has four rows for five prices.
#   The last pending order is dropped with the end of the data. This is NOTE-020: an order is decided on one price and tested on the next,
#   so the last price is unused.
#
# Note the plot: a fill is booked on the bar after the price that triggered it (NOTE-020), so each fill point sits one bar to the right of that price.
#
# The fills as the library returns them (the stamp is that of the bar at which the fill happens),
# next to a picture of the five prices and the two fills:

# %%
trades_toy = trades_frame(toy_trades)
print(trades_toy)
fig, ax = plt.subplots()
toy_index = pd.date_range("2024-01-02 09:00", periods=len(TOY_PRICES), freq="h")
ax.step(toy_index, TOY_PRICES, where="post", label="hourly price")
ax.scatter(trades_toy.index, trades_toy["price"], color="C3", zorder=3, label="fills (at the limit, drawn one bar after the price that triggered them)")
ax.set_title("The toy: two fills on five prices")
ax.legend()
plt.show()

# %% [markdown]
# ### Why an event loop, and not a vectorised backtest?
#
# In 01.2 to 06.4 a backtest is a handful of whole-series operations: compute the position
# for every day at once, multiply by the price changes, sum. That works because the position on
# day *t* is a function of data, not of what the strategy did on day *t − 1*. Here it is not.
# The orders posted at a stamp depend on the **position**; the position depends on **which
# earlier orders were filled**; and whether they filled depends on the prices *and on the
# limits*, which in turn depended on the position then. Nothing can be computed for the whole series
# without knowing the earlier steps. To see it, change **only the first price** of the toy
# (all later prices stay the same) and compare the loops:

# %%
other_prices = [98.0] + TOY_PRICES[1:]
other_table, other_trades = trace(other_prices)
print("same later prices, first price changed: fills of the original path vs the new path")
print("original:", [(t.fill_date.strftime("%H:%M"), t.qty, t.price) for t in toy_trades])
print("changed :", [(t.fill_date.strftime("%H:%M"), t.qty, t.price) for t in other_trades])
other_table

# %% [markdown]
# The first price decides the first buy limit. With the lower first price the buy limit sits at a
# lower level, the later prices never get down to it, and the toy posts different orders at every
# stamp and fills nothing, although the later prices are identical.
# Orders depend on the past through the position, so the loop has to run in order.
# The price of this flexibility is speed: a Python loop over every hourly stamp. We time it on the real data below.

# %% [markdown]
# ### BUG-031: a NaN that fills
#
# A limit order has a price, and a price can be missing (NaN). In the original,
# `fill_limit_order` only compares: "buy: if the price is above the limit, do not fill". With a NaN limit
# both comparisons are `False`, so the function falls through to the last line and fills the
# order **at NaN**. The next cell is the original's logic on plain numbers (written here, not
# imported):

# %%
def original_fill_limit(qty: int, limit_price: float, price: float) -> tuple[int, float]:
    """The original's rule: return (filled quantity, fill price)."""
    if qty > 0 and price > limit_price:
        return 0, price
    if qty < 0 and price < limit_price:
        return 0, price
    return qty, limit_price


print("buy limit 99.5 against 101:", original_fill_limit(1, 99.5, 101.0))
print("buy limit NaN  against 101:", original_fill_limit(1, np.nan, 101.0))

# %% [markdown]
# The second line is a filled trade with a NaN price. It raises no error. What does it do to a
# profit and loss total? Four fills: buy one at 100, buy one more at a "price" of NaN, then sell
# one at 102 and one at 103. The same four fills with a real price (101) for the second one
# give the comparison:

# %%
def total_pnl(prices: list[float]) -> tuple[pd.Series, float]:
    """P&L per fill in price points (position marked at fill prices) and its pandas sum."""
    fills = pd.DataFrame({"qty": [1, 1, -1, -1], "price": prices})
    pnl = price_point_pnl(fills["qty"].cumsum(), fills["price"])
    return pnl, float(pnl.sum())


pnl_nan, total_nan = total_pnl([100.0, np.nan, 102.0, 103.0])
pnl_real, total_real = total_pnl([100.0, 101.0, 102.0, 103.0])
print(pd.DataFrame({"NaN fill": pnl_nan, "fill at 101": pnl_real}))
print("sum of P&L with the NaN fill:", total_nan, "| with a real price:", total_real)

# %% [markdown]
# `pandas` skips NaN in a sum, so the total is a clean number that is simply not the profit: the
# two rows that touch the NaN price vanish, and nothing tells you. A second path to the same place is a NaN **forecast**: the original turns the
# forecast into a whole number of contracts with `int(np.round(...))`, which dies with a message that says nothing about
# where the NaN came from:

# %%
try:
    int(np.round(np.nan))
except ValueError as error:
    print("ValueError:", error)

# %% [markdown]
# What the library does instead (the bug log records no effect on the recipes, so this is
# protection, not a changed result):
#
# - an `Order` of limit type **must** carry a finite price, otherwise `ValueError` at construction;
# - a bar whose input is not finite posts **no orders** and the position is held (we see this
#   in 07.2);
# - a NaN **hourly price** makes the loop skip that stamp, keeping the pending orders until a bar with a price.

# %%
try:
    Order(OrderType.LIMIT, 1, float("nan"))
except ValueError as error:
    print("ValueError:", error)

nan_prices = [100.0, 99.0, np.nan, 100.5, 101.0, 100.0]
nan_table, nan_trades = trace(nan_prices)
print("stamps after the first:", len(nan_prices) - 1, "| rows in the trace:", len(nan_table))
nan_table

# %% [markdown]
# The trace has one row fewer than the number of stamps after the first: the stamp whose previous price
# was NaN was skipped (the order function was not called, nothing was tested). The pending order waited, and
# was tested against the next real price.

# %% [markdown]
# ## Build it yourself
#
# Four exercises. Each answer is checked against the library or a hand value.

# %% [markdown]
# ### Exercise 1: fill three lists of orders by hand
#
# The hourly price tested is 2738.75, the spread is 0.25. Three lists of orders are posted:
#
# - list 1: a buy limit for one contract at 2739.50 and a sell limit for one at 2741.00;
# - list 2: a market sell of three contracts;
# - list 3: a buy limit at 2738.00 and a sell limit at 2740.00, one contract each.
#
# Set `fill_prices` to the three fill prices (use `float("nan")` for a list where nothing fills) and
# `worse_than_price` to the number of lists that fill at a price **worse for you** than 2738.75.

# %%
EX_PRICE, EX_SPREAD = 2738.75, 0.25
lists = [
    ListOfOrders([Order(OrderType.LIMIT, 1, 2739.5), Order(OrderType.LIMIT, -1, 2741.0)]),
    ListOfOrders([Order(OrderType.MARKET, -3)]),
    ListOfOrders([Order(OrderType.LIMIT, 1, 2738.0), Order(OrderType.LIMIT, -1, 2740.0)]),
]
fill_prices = None  # TODO: [price of list 1, price of list 2, price of list 3], nan where no fill
worse_than_price = None  # TODO: how many lists fill at a price worse than EX_PRICE

# %%
_trades = [fill_orders(orders, EX_PRICE, STAMP, EX_SPREAD) for orders in lists]
_checks.check_close(fill_prices, [t.price if t.filled else np.nan for t in _trades], "fill_prices")
_checks.check_close(
    worse_than_price,
    sum(t.filled and t.qty * (t.price - EX_PRICE) > 0 for t in _trades),
    "worse_than_price",
)

# %% [markdown]
# ### Exercise 2: round to the tick
#
# For the 10-year note the tick is 1/64 (0.015625). Round the three limit prices to the tick and
# also report the largest distance a price had to move, in ticks.
# Set `rounded` to the three rounded prices and `largest_move_ticks` to the largest distance
# moved, as a positive number of ticks.

# %%
EX_TICK = 1 / 64
limit_prices = [111.40, 111.4375, 111.3251]
rounded = None  # TODO: the three prices rounded to the nearest multiple of EX_TICK
largest_move_ticks = None  # TODO: largest |rounded - price| measured in ticks

# %%
_rounded = [round_to_tick(p, EX_TICK) for p in limit_prices]
_checks.check_close(rounded, _rounded, "rounded")
_checks.check_close(
    largest_move_ticks,
    max(abs(r - p) for r, p in zip(_rounded, limit_prices)) / EX_TICK,
    "largest_move_ticks",
)

# %% [markdown]
# ### Exercise 3: the cost of crossing the spread
#
# You buy four contracts of the 10-year note at market and, at the same hourly price, sell them
# at market. The price is 111.40; the spread is 1/64 of a point, the multiplier 1000 dollars a
# point and the capital 100 000 dollars (the settings of the table above). Ignore commission.
# Set `round_trip_dollars` to what the two market orders cost together, and
# `round_trip_pct_of_capital` to that cost as a **percentage** of capital.

# %%
EX3_PRICE, EX3_SPREAD, EX3_MULT, EX3_CAPITAL = 111.40, 1 / 64, 1000, 100_000
round_trip_dollars = None  # TODO: dollars lost by buying 4 and selling 4 at market at one price
round_trip_pct_of_capital = None  # TODO: the same, as percent of capital

# %%
_buy = fill_market_order(Order(OrderType.MARKET, 4), EX3_PRICE, STAMP, EX3_SPREAD)
_sell = fill_market_order(Order(OrderType.MARKET, -4), EX3_PRICE, STAMP, EX3_SPREAD)
_loss = (_buy.qty * _buy.price + _sell.qty * _sell.price) * EX3_MULT  # paid for the buy minus received for the sell
_checks.check_close(round_trip_dollars, _loss, "round_trip_dollars")
_checks.check_close(round_trip_pct_of_capital, 100 * _loss / EX3_CAPITAL, "round_trip_pct_of_capital")

# %% [markdown]
# ### Exercise 4: trace the toy on new prices
#
# Run the toy strategy of this notebook (the rules above, spread and tick 0.25) by hand on these five
# prices: 101.0, 100.0, 99.0, 99.5, 101.5. Do not run the code first. Set `trade_prices` to the list of
# fill prices in order (an empty list if nothing fills) and `final_position` to the position after the loop.

# %%
EX4_PRICES = [101.0, 100.0, 99.0, 99.5, 101.5]
trade_prices = None  # TODO: fill prices, in order
final_position = None  # TODO: contracts held when the loop ends

# %%
_, _ex4_trades = trace(EX4_PRICES)
_checks.check_true(
    None if trade_prices is None else list(trade_prices) == [t.price for t in _ex4_trades],
    "trade_prices",
    "Which price is tested at each stamp? Compare with the trace table above.",
)
_checks.check_close(final_position, sum(t.qty for t in _ex4_trades), "final_position")

# %% [markdown]
# ## The library way
#
# ### The real loop on real data
#
# `run_recipe("26")` runs the strategy of 07.2 on the S&P 500 micro with this same `simulate_trades` over the full hourly history.
# We use it here for two purposes: to time the loop, and to look at real fills next to the
# prices they were tested against.

# %%
start = time.perf_counter()
recipe = run_recipe("26")
elapsed = time.perf_counter() - start
trade_qty = recipe.outputs["trade_qty__sp500"]
trade_price = recipe.outputs["trade_price__sp500"]
print(f"recipe 26 ran {len(hourly['SP500_micro'])} hourly prices in {elapsed:.2f} s and made {len(trade_qty)} trades")

# %% [markdown]
# That is the cost of the loop: a fraction of a second per instrument, fast enough that
# the flexibility is affordable. The first eight trades, with the price each was tested against
# (the previous hourly price, `values_before`) and the order type (a trade of more than one
# contract can only be a market order in this strategy):

# %%
tested = values_before(hourly["SP500_micro"], trade_qty.index)
first = pd.DataFrame(
    {
        "contracts": trade_qty,
        "fill price": trade_price,
        "price tested": tested,
        "fill minus price tested": trade_price - tested,
        "kind": np.where(trade_qty.abs() > 1, "market", "limit"),
    }
).head(8)
first

# %% [markdown]
# A limit fill's price is the limit, which is rarely the price tested; for a limit buy the fill is at or above the tested price and
# for a limit sell at or below it, as the rules say. A market order's fill differs from the tested price by exactly the spread.
# The check below confirms that on every trade of the whole run:

# %%
spread = MEAN_REVERSION_SETTINGS["SP500_micro"].spread
market = trade_qty.abs() > 1
gap = (trade_price - tested) * np.sign(trade_qty)
print("market trades: fill minus tested price, signed, all equal the spread:", bool(np.allclose(gap[market], spread)))
print("limit trades: never better for you than the tested price:", bool((gap[~market] >= -1e-12).all()))

# %% [markdown]
# ## Experiment
#
# Change the toy in your own copy of the notebook and re-run the trace:
#
# - Make the toy post a *market* order instead of a limit when flat. Which trades change, and what
#   do they cost?
# - Set the spread to zero and the tick to 1.0. Does the trace change?
# - Put a NaN in the middle of `TOY_PRICES`. Which stamp is skipped?
# - For another instrument in `CODES`, repeat the "daily price hour" table and compare the two files for
#   US2.

# %% [markdown]
# ## Pitfalls
#
# - **"The close".** A daily row is a price at some time of that date, and which time changes by
#   year and instrument. Do not describe it as the close, and do not assume it is earlier or later than your
#   hourly bars (07.2 uses this).
# - **Hourly data is not hourly in the early years.** A few prices a day means a few chances to
#   fill; results from those years say less about the strategy than about the data.
# - **A fill is not the price you saw.** Market orders pay the whole spread; limit orders fill at
#   the limit even when the market is already beyond it. Both make the simulator conservative on
#   this point, and neither is a statement about a real broker.
# - **The last price is never tested.** An order decided on one price is tested against the next,
#   and fills carry the stamp of the later bar (NOTE-020).
# - **A missing number must stop the loop or skip the bar, never fill an order** (BUG-031).
# - **Not financial advice.** Learn with simulated money first; paper trade before any real order.

# %% [markdown]
# ## Recap
#
# - Hourly prices are a list of stamps, not a grid; there are few per day before a certain year and
#   many after, and the year differs by instrument.
# - A **daily price** is taken at some time of its date; the time changes over the sample and differs by instrument.
# - A **market order** is filled at the price plus or minus the whole **bid-ask spread**; a **limit order** at its limit
#   when the price is at or beyond it, even if the market is already further away (NOTE-022, NOTE-023).
# - A limit price is rounded to the **tick size**; exact halves go to the even tick.
# - The **event loop** tests the orders posted at the previous stamp against the previous row's price, then
#   asks an **order function** for new ones; it cannot be vectorised because orders depend on the
#   position that earlier fills created.
# - **BUG-031**: a NaN limit price filled at NaN in the original; the library refuses a limit
#   order without a finite price and skips bars it cannot price.
#
# ## Glossary terms
#
# - **Event loop**, **Order function**, **Market order**, **Limit order**, **Fill**,
#   **Marketable limit order**, **Hourly price**, **Daily price (time of day)**.
# - **Bid-ask spread**, **Tick size**, **Look-ahead (bias)** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 26.
# - Previous: [06.4](06_4_portfolio_risk.ipynb), *Portfolio risk with covariances, and Part VI wrap-up*.
# - Next: [07.2](07_2_fast_mean_reversion.ipynb), *Fast mean reversion*.
