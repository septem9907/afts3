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
# # 07.3 Safer mean reversion with overlays
#
# ## Where this comes from
#
# Chapter 26's strategy (07.2) bets against recent moves, and on this data it loses. Chapter 27 asks whether the bet can be
# made **safer** by adding two **overlays**, two extra rules that sit on top of the same strategy:
#
# 1. a **trend filter**: only take mean-reversion positions in the direction of the slow trend (the EWMAC of Part III, with
#    spans 16 and 64), and close any position that is against it;
# 2. a **volatility attenuation**: shrink the forecast when volatility is high compared with its own history (05.2), which also
#    spreads the ladder of limit prices further apart.
#
# The overlays change what the order function does; the event loop, the fills and the costs are those of 07.1 and 07.2. This
# notebook builds the overlay order function **in the notebook**, checks that it reproduces recipe 27 trade for trade, and then
# does three things the original script does not: it shows what the original does when the forecast is zero (BUG-029, an
# order function with the trend filter removed from new orders, run through the same simulator), what happens when the tick is
# coarse against the ladder (BUG-030, the US 2-year note), and which of the two overlays does what.
# **The result is the same as in 07.2: on this data every version loses money.** The overlays change how much, not the sign, and
# one instrument and one history cannot tell whether even that change is more than luck. This is a lesson in reading a
# backtest, not a strategy to copy.
#
# | | |
# |---|---|
# | AFTS chapter | 27 (mean reversion with overlays) |
# | Original file | `legacy/afts_original/chapter27.py` (`required_orders_for_mr_system_with_overlays`, `calculate_orders_given_forecast_and_positions_and_overlay`, `build_ewmac_storage_dict`, `build_vol_attenuation_dict`, `get_limit_price_given_resulting_position_with_overlay`) |
# | `afts3` modules | `afts3.backtest.event.mean_reversion` (`mr_orders_with_overlays`, `run_mean_reversion`, `prepare_mean_reversion`), `afts3.forecasts.rules` (`mean_reversion.apply_overlays`, `mean_reversion.limit_price`, `regime.vol_attenuation`, `trend.ewmac_forecast`), `afts3.timeseries` (`known_next_day`, `values_before`, `align_to_index`) |
# | Recipe id | `27` (`afts3.chapters.run_recipe("27")`, SP500_micro only, as the original's script) |
# | Bug-log entries | [BUG-029](../docs/bug-log.md) (limits against the trend), [BUG-030](../docs/bug-log.md) (coinciding limits), [BUG-028](../docs/bug-log.md) (look-ahead, see 07.2), [BUG-031](../docs/bug-log.md), [BUG-003](../docs/bug-log.md), [NOTE-021](../docs/bug-log.md) to [NOTE-026](../docs/bug-log.md) |
#
# What the original does, read from the code: the trend sign is `np.sign` of `calculate_forecast_for_ewmac(..., fast_span=16)` of
# the daily series, the attenuation is `get_attenuation` of the daily vol (chapter 13), and `required_orders_for_mr_system_with_overlays`
# first sets the mean-reversion forecast to zero when its sign differs from the trend sign, then multiplies it by the attenuation.
# The overlay file has no comments that explain these choices.

# %% [markdown]
# ## Why this matters
#
# 1. **An "obviously safer" idea can contain a bug that does the opposite.** The overlay zeroes a forecast that disagrees with the trend,
#    but the original still posts limit orders when the forecast is zero. Positions open against the trend and are closed by a market
#    order one bar later. We measure the size of that churn and its cost (BUG-029).
# 2. **Rounding can break an invariant.** When the tick is coarse against the spacing of the ladder, two limits round to the same price
#    and the original script stops with an error. A strategy that runs on one instrument can crash on the next (BUG-030).
# 3. **Two changes at once hide which one matters.** We run each overlay alone, in the notebook's own copy, and compare on the same sample.
# 4. **A backtest of two or three instruments is noisy.** A difference between two losing versions can be smaller than the noise of the
#    sample. We measure how noisy and say so.
# 5. **Honest wrap-up.** Part VII ends with a table of every version we ran and a list of what the tables do and do not show.

# %% [markdown]
# ## Learning objectives
#
# - Explain the trend sign and the volatility attenuation (recap of 05.2), and what each does to the forecast and to the ladder.
# - Compute the attenuated limit price by hand and with the library.
# - Write the overlay order function yourself and check it against recipe 27.
# - Show BUG-029 by running a version without the trend filter on new orders, count the opposing-trend round trips it creates and say
#   what they cost, separating what is measured from a plausible reason.
# - Show a bar where two rounded limits coincide (BUG-030) and say why the original would stop.
# - Compare recipe 26 and 27 on the same sample, split costs, and say how noisy one instrument is.
# - Read the Part VII table honestly: every version loses, a loss above 100 per cent of fixed capital is not a real account (NOTE-021).
#
# ## Prerequisites
#
# - 07.1 and 07.2 (orders, fills, the event loop, the strategy, BUG-028, fixed capital), 03.4 (forecasts), 05.2 (volatility regimes).

# %% [markdown]
# ## Intuition first
#
# ### Trend and mean reversion usually disagree
#
# The mean-reversion forecast says "the price is above its normal level, sell". A trend follower looking at the same market, over a
# slower horizon, often says "the price has been rising, buy". The overlay of chapter 27 lets mean reversion act only when the two
# agree: **sell the rallies of a downtrend, buy the dips of an uptrend**. When they disagree the mean-reversion forecast is set
# to zero, and a position that is on the wrong side of the trend is closed.
#
# How often do they disagree? We load the S&P 500 micro future with the settings of the chapter's script, build every daily value the
# order function reads (all known from the next midnight, BUG-028) and measure the share of hourly bars where the signs differ.
# The **trend sign** is the sign of the capped EWMAC forecast with spans 16 and 64, computed on the daily series.

# %%
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import afts3
from afts3.analytics.returns import price_point_pnl
from afts3.analytics.stats import Frequency, calculate_stats, sum_at_frequency
from afts3.backtest.event.fills import round_to_tick
from afts3.backtest.event.mean_reversion import (
    mr_orders,
    mr_orders_with_overlays,
    prepare_mean_reversion,
    run_mean_reversion,
)
from afts3.backtest.event.orders import ListOfOrders, Order, OrderType
from afts3.backtest.event.pnl import perc_returns_from_trades, trades_frame
from afts3.backtest.event.simulator import Bar, simulate_trades
from afts3.chapters import MEAN_REVERSION_SETTINGS, run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.mean_reversion import (
    MR_SCALAR,
    apply_overlays,
    equilibrium,
    limit_price,
    mr_forecast,
    optimal_position,
    price_vol,
)
from afts3.forecasts.rules.regime import vol_attenuation
from afts3.forecasts.rules.trend import ewmac_forecast
from afts3.timeseries import align_to_index, known_next_day, values_before
from afts3.trading.costs import historic_costs

repo = ParquetRepository()


def prepare(code: str):
    """Settings and prepared inputs of one instrument, as the chapter's script reads them."""
    settings = MEAN_REVERSION_SETTINGS[code]
    prepared = prepare_mean_reversion(
        repo.daily_prices(code), repo.hourly_prices(code), repo.fx_rate("USD"), settings
    )
    return settings, prepared


def overlay_values(prepared) -> dict[str, pd.Series]:
    """Every daily value the overlay order function reads, built here from the pieces.

    The trend sign and the attenuation are computed on the whole daily series and
    the NaN rows are dropped first, as the package does, so a bar that meets a NaN day
    carries the last known value instead of seeing a NaN.
    """
    index = prepared.hourly_price.index
    trend_forecast = ewmac_forecast(
        RuleInputs(
            adjusted_price=prepared.adjusted,
            current_price=prepared.current,
            vol=prepared.vol,
        ),
        fast_span=16,
    )
    return {
        "equilibrium": equilibrium(prepared.adjusted, index),
        "price_vol": price_vol(prepared.vol, index),
        "average_position": known_next_day(prepared.average_position.dropna()),
        "trend_sign": known_next_day(np.sign(trend_forecast).dropna()),
        "attenuation": known_next_day(vol_attenuation(prepared.vol.values).dropna()),
    }


CODE = "SP500_micro"
settings, inputs = prepare(CODE)
hourly = inputs.hourly_price
index = hourly.index
values = overlay_values(inputs)
print("settings:", settings)
print("hourly prices:", len(hourly), "from", index[0], "to", index[-1])

# %%
# the trend sign: what NaN rows do (a toy), then the real series
toy_days = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"])
toy_sign = pd.Series([1.0, np.nan, -1.0, 1.0], index=toy_days)
toy_bars = pd.DatetimeIndex(
    ["2024-01-03 10:00", "2024-01-04 10:00", "2024-01-05 10:00", "2024-01-06 10:00"]
)
print("a toy daily sign with one NaN day, and what each bar's lookup returns:")
print(
    pd.DataFrame(
        {
            "NaN row kept": values_before(known_next_day(toy_sign), toy_bars),
            "NaN row dropped first (the package)": values_before(known_next_day(toy_sign.dropna()), toy_bars),
        }
    )
)
raw_sign = np.sign(
    ewmac_forecast(
        RuleInputs(adjusted_price=inputs.adjusted, current_price=inputs.current, vol=inputs.vol), fast_span=16
    )
)
hourly_sign = align_to_index(values["trend_sign"], index)
hourly_forecast = mr_forecast(hourly, values["equilibrium"], values["price_vol"])
print("\ndaily rows of the trend sign:", len(raw_sign), "| NaN rows (dropped), dates:", [d.date().isoformat() for d in raw_sign.index[raw_sign.isna()]], "| first daily row:", raw_sign.index[0].date())
print("hourly bars before the first known sign (no order is posted there):", int(hourly_sign.isna().sum()))
shares = hourly_sign.value_counts(normalize=True).round(3).to_dict()
print("share of hourly bars with trend sign +1, -1, 0:", shares.get(1.0, 0.0), shares.get(-1.0, 0.0), shares.get(0.0, 0.0))
disagree = float((np.sign(hourly_forecast) != hourly_sign)[hourly_sign.notna()].mean())
print("share of hourly bars where the mean-reversion forecast has the opposite sign to the trend:", round(disagree, 3))

# %% [markdown]
# With the NaN row kept, the bar of 4 January meets a missing value and an order function that checks its inputs posts nothing; with the
# row dropped first, it carries the last known sign. The package drops, and the notebook does the same, so a missing day in the daily
# data never switches the strategy off. (The dates of the NaN rows of the real series are printed above, next to the first daily row.)
#
# The last two printed numbers are the point of the overlay: in the bars the trend sign exists, the mean-reversion forecast
# has the **opposite** sign to the trend in more than half of them, so the overlay zeroes the forecast in most of the sample. That is
# not necessarily an accident. One reading, which we did not test: in an uptrend the price is more often above its recent average than below it,
# and the mean-reversion rule then says "sell", against the trend sign; this sample is mostly rising (see the share of $+1$ above). What the overlay keeps are the
# bars where the two agree: in an uptrend, those where the price has dipped **below** its equilibrium.

# %%
window = slice("2019-03-04", "2019-03-22")
fig, axes = plt.subplots(2, 1, sharex=True, figsize=(9, 6), gridspec_kw={"height_ratios": [3, 1]})
axes[0].plot(hourly.loc[window], label="hourly price")
axes[0].step(values["equilibrium"].loc[window].index, values["equilibrium"].loc[window], where="post", label="equilibrium")
axes[0].set_ylabel("adjusted price")
axes[0].legend()
axes[0].set_title("Price, equilibrium and the two overlay values")
sign_window = hourly_sign.loc[window]
axes[1].step(sign_window.index, sign_window, where="post", label="trend sign", color="C2")
axes[1].step(sign_window.index, align_to_index(values["attenuation"], index).loc[window] - 1, where="post", label="attenuation minus one", color="C3")
axes[1].axhline(0, color="black", linewidth=0.6)
axes[1].legend(loc="upper right")
plt.show()

# %% [markdown]
# ### The two overlays in words
#
# - **Trend filter.** Let $s_t\in\{-1,0,+1\}$ be the trend sign known at the bar. A position with a sign different from $s_t$
#   (any position when $s_t=0$) is closed at once with a market order. New positions are only built on the side of $s_t$.
# - **Volatility attenuation** (recap of 05.2). Take the volatility, divide it by its own ten-year mean (the normalised vol),
#   ask what share $q$ of earlier days had a lower normalised vol, turn it into the multiplier $2-1.5q$ and smooth it with an EWMA of
#   span 10. The result $a$ is large when volatility is **low** compared with its history and small when it is high. The forecast is
#   multiplied by it, so the strategy takes more risk in calm markets and less in wild ones. The mean of the multiplier is above one
#   (05.2); the printout below shows it for this instrument.

# %%
attenuation_daily = vol_attenuation(inputs.vol.values)
print("attenuation: mean", round(float(attenuation_daily.mean()), 3), "| lowest", round(float(attenuation_daily.min()), 3), "| highest", round(float(attenuation_daily.max()), 3))

# %% [markdown]
# ## The maths, explained
#
# ### The overlay forecast and the attenuated ladder
#
# Let $F$ be the mean-reversion forecast of 07.2 and $a$ the attenuation. The overlay forecast is
#
# $$ F^{\text{ov}} = \begin{cases} a\,F & \text{if } \operatorname{sign}(F)=s \\ 0 & \text{otherwise}\end{cases},\qquad n^{*} = \operatorname{clip}(F^{\text{ov}},-20,20)\times\frac{A}{10} $$
#
# - $s$ is the trend sign, $A$ the average position (01.5). A zero or missing sign never equals $\operatorname{sign}(F)$, so the forecast is zero.
# - The cap at $\pm 20$ comes **after** the attenuation, so an attenuation above one lets the capped forecast be reached sooner.
# - For a trader: the trend decides *whether* mean reversion may act, the attenuation decides *how much*.
#
# The limit price solves for the price at which the wanted position equals $n$ contracts, exactly as in 07.2, but with the attenuation
# inside the forecast. Start from $n=F\,a\,A/10$, put $F=(E-P)\,9.3/\sigma$ and solve for $P$:
#
# $$ P_a(n) = E - n\cdot\frac{10\,\sigma}{9.3\,a\,A} $$
#
# - $E$ is the equilibrium, $\sigma$ the price vol, $n$ the number of contracts.
# - The **spacing** of the ladder, $10\sigma/(9.3\,a\,A)$, is divided by $a$: when volatility is high and $a$ is below one, the rungs move **further
#   apart** (the strategy waits for a bigger move before adding a contract); when volatility is low and $a$ is above one, the rungs move closer.
# - The rungs are rounded to the tick (07.1). When the spacing is small against the tick, neighbouring rungs can round to the same price.
#   That is BUG-030, below.
#
# We look at one bar with the notebook's `bar_at`, which builds the `Bar` the simulator would hand to the order function, and compare the
# ladder without and with the attenuation.

# %%
def bar_at(stamp: str, position: int = 0, trend: float | None = None) -> Bar:
    """The ``Bar`` the simulator gives the order function at ``stamp``; ``trend`` overrides the sign for a what-if."""
    when = pd.DatetimeIndex([pd.Timestamp(stamp)])
    seen = {name: float(values_before(series, when).iloc[0]) for name, series in values.items()}
    if trend is not None:
        seen["trend_sign"] = trend
    return Bar(date=when[0], price=float(values_before(hourly, when).iloc[0]), position=position, values=seen)


STAMP = "2019-03-05 10:00"
bar = bar_at(STAMP)
E, SIGMA, A, ATT = (bar.values[k] for k in ("equilibrium", "price_vol", "average_position", "attenuation"))
tick = settings.tick_size
print(f"at {STAMP}: price {bar.price}, equilibrium {E:.2f}, price vol {SIGMA:.2f}, average position {A:.2f}, attenuation {ATT:.3f}, trend sign {bar.values['trend_sign']:+.0f}")
print(f"forecast {float(mr_forecast(bar.price, E, SIGMA)):.2f}; spacing without attenuation {10 * SIGMA / (MR_SCALAR * A):.2f} points, with {10 * SIGMA / (MR_SCALAR * ATT * A):.2f}; tick {tick}")
ladder = pd.DataFrame(
    {
        "exact, a = 1": {n: limit_price(n, E, SIGMA, A) for n in range(-3, 4)},
        "exact, attenuated": {n: limit_price(n, E, SIGMA, A, ATT) for n in range(-3, 4)},
        "rounded, attenuated": {n: round_to_tick(limit_price(n, E, SIGMA, A, ATT), tick) for n in range(-3, 4)},
    }
)
ladder.index.name = "position n"
ladder.round(2)

# %% [markdown]
# At this bar the attenuation is above one, so the attenuated rungs are **closer** together than the plain ones. In a stormy period the
# attenuation falls below one and the rungs spread out.

# %% [markdown]
# ### The order rules, in order
#
# `mr_orders_with_overlays` decides in this order (the original's `calculate_orders_given_forecast_and_positions_and_overlay` has rule 2 and the market-or-limits part of rule 4;
# rules 1 and 3, and the last two filters of rule 4, are the package's):
#
# 1. A missing or non-finite input, or a non-positive vol, average position or attenuation: no order (BUG-031, 07.1).
# 2. A position that is not of the trend's sign (any position when the sign is zero): **one market order that closes it**.
# 3. A flat position and a zero sign: no order.
# 4. Otherwise: the forecast is zeroed if it disagrees with the trend, multiplied by $a$, and sized as in 07.2 (a market order when the
#    wanted position is more than one contract away, else the two limits). **Then the package drops every order whose resulting position
#    would be against the trend** (a resulting position of zero is allowed), and then drops a pair of limits that coincide after rounding.
#
# The original has no input check (BUG-031), so with a zero sign and a flat position it goes on to post limits (rule 3 is the package's), and it posts both limits whatever
# they would lead to (BUG-029) or round to (BUG-030).
# Below, the notebook's own function has a switch for the first of them.

# %% [markdown]
# ## Build it yourself
#
# Three exercises. Use the numbers given; there is no data to load.

# %% [markdown]
# ### Exercise 1: which orders survive the trend filter?
#
# A bar has a price equal to the equilibrium (so the mean-reversion forecast is zero), a trend sign of $+1$, an attenuation of one,
# and the strategy may hold $-1$, $0$ or $+1$ contracts. For each of the three positions, the function posts what rules 2 to 4
# above allow. Set:
#
# - `orders_total`: the number of orders posted over the three positions together;
# - `market_orders`: how many of them are market orders;
# - `dropped_by_filter`: how many of the two-limit pairs' orders (over the positions where limits are posted at all) the filter on new
#   orders removes. Count against the limits the plain strategy of 07.2 would post at the same positions.

# %%
EX1 = dict(price=2735.0, center=2735.0, vol=20.0, average=8.0, trend=1.0, attenuation=1.0, held=(-1, 0, 1))
orders_total = None  # TODO: orders posted over the three positions
market_orders = None  # TODO: how many are market orders
dropped_by_filter = None  # TODO: limits removed by the filter on new orders

# %%
def _bar1(held: int) -> Bar:
    return Bar(
        date=pd.Timestamp("2024-01-02 10:00"),
        price=EX1["price"],
        position=held,
        values={
            "equilibrium": EX1["center"],
            "price_vol": EX1["vol"],
            "average_position": EX1["average"],
            "trend_sign": EX1["trend"],
            "attenuation": EX1["attenuation"],
        },
    )


_posted = [mr_orders_with_overlays(_bar1(h), 0.25) for h in EX1["held"]]
_plain = [mr_orders(_bar1(h), 0.25) for h in EX1["held"]]
_checks.check_close(orders_total, sum(len(o) for o in _posted), "orders_total")
_checks.check_close(
    market_orders, sum(o.order_type is OrderType.MARKET for orders in _posted for o in orders), "market_orders"
)
_checks.check_close(
    dropped_by_filter,
    sum(sum(o.order_type is OrderType.LIMIT for o in plain) - sum(o.order_type is OrderType.LIMIT for o in kept) for plain, kept in zip(_plain, _posted) if kept and kept[0].order_type is OrderType.LIMIT),
    "dropped_by_filter",
)

# %% [markdown]
# ### Exercise 2: the attenuated limit price by hand
#
# A bar has an equilibrium of 2735.0, a price vol of 20.0 points, an average position of 8 contracts, an attenuation of 0.8 and a
# tick of 0.25. The strategy holds nothing. Set:
#
# - `spacing`: the distance in points between two neighbouring rungs of the attenuated ladder;
# - `buy_limit_ticked`: the price of the buy limit for one contract, rounded to the tick;
# - `spacing_ratio`: the spacing divided by the spacing the same bar would have without the attenuation.

# %%
EX2 = dict(center=2735.0, vol=20.0, average=8.0, attenuation=0.8, tick=0.25)
spacing = None  # TODO: points between rungs, attenuated
buy_limit_ticked = None  # TODO: buy limit for one contract, rounded to the tick
spacing_ratio = None  # TODO: attenuated spacing over plain spacing

# %%
_exact2 = limit_price(1, EX2["center"], EX2["vol"], EX2["average"], EX2["attenuation"])
_plain2 = limit_price(1, EX2["center"], EX2["vol"], EX2["average"])
_checks.check_close(spacing, EX2["center"] - _exact2, "spacing")
_checks.check_close(buy_limit_ticked, round_to_tick(_exact2, EX2["tick"]), "buy_limit_ticked")
_checks.check_close(spacing_ratio, (EX2["center"] - _exact2) / (EX2["center"] - _plain2), "spacing_ratio")

# %% [markdown]
# ### Exercise 3: count the opposing-trend round trips
#
# A toy list of fills. The column `trend in force` is the trend sign the order function saw when it decided the order. A **round trip**
# is a stretch from flat to flat. Call it **opposing** if the position it holds is against the trend in force. All the closing fills
# that end an opposing round trip are market orders; a market order pays the whole spread (NOTE-022). The multiplier is 5 dollars per
# point and the spread 0.25 points. Set:
#
# - `opposing_round_trips`: the number of opposing round trips in the table;
# - `closing_contracts`: the total number of contracts of the fills that close them;
# - `spread_dollars`: the spread those closing fills paid, in dollars.

# %%
toy_fills = pd.DataFrame(
    {
        "qty": [1, -1, 1, -1, 2, -2, -1, 1, 1],
        "trend in force": [1, 1, -1, -1, -1, -1, 1, 1, 1],
    },
    index=pd.to_datetime(
        [
            "2024-01-02 10:00",
            "2024-01-02 15:00",
            "2024-01-03 10:00",
            "2024-01-03 11:00",
            "2024-01-03 14:00",
            "2024-01-03 15:00",
            "2024-01-04 10:00",
            "2024-01-04 12:00",
            "2024-01-04 14:00",
        ]
    ),
)
toy_fills["position after"] = toy_fills["qty"].cumsum()
EX3 = dict(multiplier=5.0, spread=0.25)
toy_fills

# %%
opposing_round_trips = None  # TODO
closing_contracts = None  # TODO
spread_dollars = None  # TODO

# %%
def _count_opposing(fills: pd.DataFrame) -> tuple[int, int]:
    before, trips, contracts = 0, 0, 0
    for qty, trend in zip(fills["qty"], fills["trend in force"]):
        if before != 0 and np.sign(before) != trend and before + qty == 0:
            trips += 1
            contracts += abs(qty)
        before += qty
    return trips, contracts


_trips, _contracts = _count_opposing(toy_fills)
_checks.check_close(opposing_round_trips, _trips, "opposing_round_trips")
_checks.check_close(closing_contracts, _contracts, "closing_contracts")
_checks.check_close(spread_dollars, _contracts * EX3["spread"] * EX3["multiplier"], "spread_dollars")

# %% [markdown]
# ## The library way
#
# ### The overlay order function, written here
#
# We write the overlay order function in the notebook with four switches: `trend` (the trend filter and the trend-based close),
# `atten` (the attenuation), `filter_new` (BUG-029's filter on new orders) and `drop_coinciding` (BUG-030's check). With every switch on it should be recipe 27; with
# `trend` and `atten` off it should be recipe 26. The same ladder, market-order and coinciding-limit rules are used in every
# variant, so the variants differ only in the switches. The check is made against the library's own result, trade for trade.

# %%
def overlay_orders(
    bar: Bar,
    tick_size: float,
    trend: bool = True,
    atten: bool = True,
    filter_new: bool = True,
    drop_coinciding: bool = True,
) -> ListOfOrders:
    """The overlay order function, in the notebook's own copy, with a switch for each overlay."""
    seen = bar.values
    center, vol, average = seen["equilibrium"], seen["price_vol"], seen["average_position"]
    sign = seen["trend_sign"] if trend else 1.0
    att = seen["attenuation"] if atten else 1.0
    inputs_ok = all(np.isfinite(x) for x in (bar.price, center, vol, average, sign, att))
    if not inputs_ok or vol <= 0 or average <= 0 or att <= 0:
        return ListOfOrders([])
    held = bar.position
    if trend:
        if held != 0 and np.sign(held) != sign:
            return ListOfOrders([Order(OrderType.MARKET, -held)])  # rule 2: close
        if sign == 0:
            return ListOfOrders([])  # rule 3
    forecast = float(mr_forecast(bar.price, center, vol))
    forecast = apply_overlays(forecast, sign, att) if trend else forecast * att
    wanted = int(np.round(optimal_position(forecast, average) - held))
    if abs(wanted) > 1:
        return ListOfOrders([Order(OrderType.MARKET, wanted)])
    buy = round_to_tick(limit_price(held + 1, center, vol, average, att), tick_size)
    sell = round_to_tick(limit_price(held - 1, center, vol, average, att), tick_size)
    orders = [Order(OrderType.LIMIT, 1, buy), Order(OrderType.LIMIT, -1, sell)]
    if forecast < -20:
        orders = orders[:1]  # a forecast below the cap drops the sell limit
    elif forecast > 20:
        orders = orders[1:]
    if trend and filter_new:  # BUG-029: no order that leaves a position against the trend
        orders = [o for o in orders if held + o.qty == 0 or np.sign(held + o.qty) == sign]
    buys = [o.limit_price for o in orders if o.qty > 0]
    sells = [o.limit_price for o in orders if o.qty < 0]
    if drop_coinciding and buys and sells and max(buys) >= min(sells):  # BUG-030: coinciding limits are not posted
        orders = []
    return ListOfOrders(orders)


class Run:
    """Trades, percentage returns and which fills were market orders, for one variant."""

    def __init__(self, trades: pd.DataFrame, perc: pd.Series, is_market: np.ndarray):
        self.trades, self.perc, self.is_market = trades, perc, is_market


def run_variant(prepared, values_used: dict[str, pd.Series], **switches) -> Run:
    """Simulate one variant of the overlay order function and compute its returns.

    Market fills are found by recording the bars that post a market order: a market order always fills at
    the next bar, so its fill is stamped with the next hourly stamp.
    """
    config = prepared.settings
    stamps = prepared.hourly_price.index
    market_bars = []

    def recording(bar: Bar) -> ListOfOrders:
        orders = overlay_orders(bar, config.tick_size, **switches)
        if any(o.order_type is OrderType.MARKET for o in orders):
            market_bars.append(bar.date)
        return orders

    trades = trades_frame(simulate_trades(prepared.hourly_price, values_used, recording, config.spread))
    perc = perc_returns_from_trades(trades, prepared.fx, config.multiplier, config.capital, prepared.vol, config.commission)
    rows = stamps.get_indexer(pd.DatetimeIndex(market_bars)) + 1
    fill_stamps = stamps[rows[rows < len(stamps)]]
    return Run(trades, perc, np.asarray(trades.index.isin(fill_stamps)))


start = time.perf_counter()
variants = {
    "26: no overlay": dict(trend=False, atten=False),
    "vol overlay only": dict(trend=False, atten=True),
    "trend overlay only": dict(trend=True, atten=False),
    "27: both overlays": dict(),
    "both, no filter on new orders (BUG-029)": dict(filter_new=False),
}
runs = {name: run_variant(inputs, values, **switches) for name, switches in variants.items()}
seconds = time.perf_counter() - start
recipe26, recipe27 = run_recipe("26"), run_recipe("27")
for name, recipe in (("26: no overlay", recipe26), ("27: both overlays", recipe27)):
    mine = runs[name].trades
    assert mine.index.equals(recipe.outputs["trade_qty__sp500"].index)
    assert np.array_equal(mine["qty"].to_numpy(), recipe.outputs["trade_qty__sp500"].to_numpy())
    assert np.allclose(mine["price"].to_numpy(), recipe.outputs["trade_price__sp500"].to_numpy())
library27 = run_mean_reversion(inputs, overlays=True)
assert library27.trades.equals(runs["27: both overlays"].trades)
print(f"the notebook's copy equals recipe 26 and recipe 27 trade for trade; five runs took {seconds:.1f} s")

# %% [markdown]
# The assertions passed: with the switches on, the notebook's function **is** the package's strategy. From here on the variants are
# our own copies, which is what lets us switch one overlay off, or one rule.
#
# Before the overlays are compared, one bar again, to see the rules at work. The table shows what the notebook's function posts at the bar
# above for different positions held, with the trend sign set to $+1$ and to $-1$ (a what-if: the real sign at that bar is printed above),
# with and without the filter on new orders. Rows where the two columns differ are bars where the original would post an order that
# leaves a position against the trend.

# %%
def show(orders) -> str:
    """Orders as short text."""
    parts = []
    for order in orders:
        side = "buy" if order.is_buy else "sell"
        what = "market" if order.order_type is OrderType.MARKET else f"limit {order.limit_price:g}"
        parts.append(f"{side} {abs(order.qty)} {what}")
    return "; ".join(parts) or "none"


rows = {}
for sign in (1.0, -1.0):
    for held in range(-2, 4):
        b = bar_at("2019-03-06 11:00", held, sign)
        rows[(f"trend {sign:+.0f}", held)] = {
            "with the filter (package)": show(overlay_orders(b, tick)),
            "without the filter (original)": show(overlay_orders(b, tick, filter_new=False)),
        }
decisions = pd.DataFrame(rows).T
decisions.index.names = ["trend sign", "contracts held"]
decisions

# %% [markdown]
# A position against the trend is closed by a market order, whatever the forecast. A flat position is where the difference shows: the
# original posts both limits, so one of them leads to a position **against** the trend (for a trend of $+1$, the sell limit leads to a short
# position; for $-1$, the buy limit to a long one). The package posts only the limit that goes with the trend.

# %% [markdown]
# ### BUG-029: what the original does when the forecast is zero
#
# When the forecast and the trend disagree the forecast is set to zero, which means the strategy wants to be **flat**. The original then
# posts two limits one contract either side of its position anyway. If the one against the trend fills, the strategy is holding a position
# the overlay forbids, and on the next bar rule 2 closes it with a **market order**. We run the notebook's function without the filter on new orders
# (`filter_new=False`, otherwise identical) through the same `simulate_trades` with the same lagged inputs. The original script's
# output, saved by this project as a golden master of the original with only BUG-028 fixed, is the reference.

# %%
no_filter = runs["both, no filter on new orders (BUG-029)"]
GOLDEN = Path(afts3.__file__).resolve().parents[2] / "tests" / "fixtures" / "golden" / "27@BUG-028"
if GOLDEN.exists():
    original_qty = pd.read_parquet(GOLDEN / "trade_qty__sp500.parquet")
    original_price = pd.read_parquet(GOLDEN / "trade_price__sp500.parquet")
    same = (
        len(original_qty) == len(no_filter.trades)
        and bool((original_qty["date"].to_numpy() == no_filter.trades.index.to_numpy()).all())
        and bool((original_qty["value"].to_numpy() == no_filter.trades["qty"].to_numpy()).all())
        and bool(np.allclose(original_price["value"].to_numpy(), no_filter.trades["price"].to_numpy()))
    )
    print("the run without the filter equals the original with BUG-028 fixed (golden master, stamps, sizes, prices):", same)
    assert same
else:
    print("golden master not found in this checkout; skipping the comparison")
print("trades without the filter:", len(no_filter.trades), "| with it (recipe 27):", len(runs["27: both overlays"].trades))

# %% [markdown]
# Now measure what the churn is. A fill **closes an opposing position** when the position before the fill is not flat, its sign differs
# from the trend sign known at the fill, and the fill takes it to zero. The cell counts those fills, checks the count against the number of
# bars where the order function posted such a closing order (the one left pending after the last bar is never filled, 07.1), and prices them:
# the spread the closing market orders paid, the commission of the closing fills and of the fills that opened the positions, and the gross
# profit and loss earned while an opposing position was held (price changes between two fills times the position held, marked at trade prices as
# in NOTE-021).

# %%
def opposing_analysis(prepared, run: Run, values_used: dict[str, pd.Series]) -> dict[str, float]:
    """Count and price the positions held against the trend (positions marked at trade prices)."""
    config = prepared.settings
    trades = run.trades
    position = trades["qty"].cumsum()
    before = position.shift(1).fillna(0)
    trend = values_before(values_used["trend_sign"], trades.index)
    against = (before != 0) & (np.sign(before) != trend)
    closing = against & (trades["qty"] == -before)
    unit = historic_costs(position, prepared.vol, config.commission).fillna(0.0)
    commission = align_to_index(unit, trades.index)
    fx = align_to_index(prepared.fx, trades.index)
    gross_by_fill = price_point_pnl(position, trades["price"]) * config.multiplier * fx / config.capital
    tested = values_before(prepared.hourly_price, trades.index)
    paid = trades["qty"] * (trades["price"] - tested) * config.multiplier * fx / config.capital
    opening = closing.shift(-1, fill_value=False)  # the fill just before a closing fill
    spread_closing = float(paid[closing].sum())
    return {
        "closing fills (opposing round trips)": int(closing.sum()),
        "contracts closed": int(trades["qty"].abs()[closing].sum()),
        "share of all fills": float(closing.mean()),
        "spread paid by those closing market orders (share of capital)": spread_closing,
        "commission of the closing fills (share of capital)": float(commission[closing].sum() / config.capital),
        "commission of the closing fills and of the fill just before each (share of capital)": float(
            commission[closing | opening].sum() / config.capital
        ),
        "gross P&L of the intervals in which an opposing position was held (share of capital)": float(gross_by_fill[against].sum()),
        "gross P&L of all other intervals (share of capital)": float(gross_by_fill[~against].sum()),
        "opening fills (the fill just before each closing fill; approximate where a position was built in several fills): paid beyond the price tested (share of capital)": float(paid[opening].sum()),
        "opening fills (same approximation): median points per contract paid beyond the price tested": float(
            (np.sign(trades["qty"]) * (trades["price"] - tested))[opening].median()
        ),
    }


posted_closing = 0


def counting(bar: Bar) -> ListOfOrders:
    """The unfiltered order function, counting the bars that post the closing order of rule 2."""
    global posted_closing
    orders = overlay_orders(bar, settings.tick_size, filter_new=False)
    sign = bar.values["trend_sign"]
    posted_closing += int(np.isfinite(sign) and bar.position != 0 and np.sign(bar.position) != sign and len(orders) == 1)
    return orders


simulate_trades(hourly, values, counting, settings.spread)
analysis = pd.DataFrame(
    {
        "without the filter (BUG-029)": opposing_analysis(inputs, no_filter, values),
        "with the filter (recipe 27)": opposing_analysis(inputs, runs["27: both overlays"], values),
    }
)
closing_count = int(analysis.iloc[0, 0])
print("bars that posted a closing order:", posted_closing, "| closing fills counted from the trades:", closing_count)
assert posted_closing - closing_count in (0, 1)
analysis.round(4)

# %% [markdown]
# **What is measured.** Without the filter the first row is the number of opposing-trend round trips, and the share row says what part of all
# fills they are. Each ends with a market order that pays the whole spread (NOTE-022), and the table gives what that spread and the
# commission came to. With the filter the count is far lower but not zero: the trend sign can change overnight under a position that was on
# the right side the day before, and rule 2 then closes it, as it should.
#
# Compare the cost rows with the gross rows. The spread and the commission of these round trips are small next to the gross loss of the intervals in which an
# opposing position was held: **the churn is not mainly a cost problem**. The last two rows say where the loss comes from. The fill that opens an
# opposing position paid, on average, a large number of points per contract **beyond the price it was tested against**, and those payments, added up, are about
# as large as the whole unfiltered loss. These are the marketable limits of 07.2 (NOTE-023): the order is a limit at a rung of the ladder, the market has
# already moved far past that rung, and the simulator fills it at the limit, not at the market. The next bar closes the position by a market order at
# the market price, and the difference is booked as a loss.
#
# **One plausible reason, not tested here.** The forecast and the trend disagree when the price has run **away** from the equilibrium in the direction of the trend
# (a price far above its normal level in an uptrend). The rungs of the ladder are built around the equilibrium, so they are far from the market in exactly those bars,
# and the extra limit is a long way from the market. The rule that fills it at its own price, which 07.2 called conservative, then turns a
# limit that a real market would probably have filled at the better market price into a large booked loss. The what-if in the next section re-runs every variant with
# those fills at the price tested, to show how much of each number is this rule.
#
# The effect on the whole result is in the next cell: the same data, the same simulator, the same order function but for the filter.

# %%
def cumulative(run: Run) -> pd.Series:
    """Cumulative return on fixed capital over the trade dates."""
    return run.perc.fillna(0).cumsum()


fig, ax = plt.subplots()
ax.plot(cumulative(no_filter), label="without the filter on new orders (original, BUG-028 fixed)")
ax.plot(cumulative(runs["27: both overlays"]), label="with the filter (recipe 27)")
ax.plot(cumulative(runs["26: no overlay"]), label="no overlay (recipe 26)")
ax.axhline(-1, color="C3", linestyle="--", linewidth=0.8, label="all the starting capital")
ax.set_ylabel("cumulative return on fixed capital (1 = all the capital)")
ax.set_title("What the filter on new orders changes")
ax.legend()
plt.show()

# %% [markdown]
# As the original runs it, the overlay version loses far more than the version without overlays, the opposite of what an overlay called "safer" is meant
# to do. With the filter on new orders it loses much less than recipe 26, but it still loses (the table in the next section has the
# numbers). The cumulative line of the unfiltered version goes far beyond the dashed line: as in 07.2, a fixed-capital number beyond
# the capital is a sum of dollar losses, not an account (NOTE-021). How much of that loss is the fill rule and how much is the churn itself
# is answered by the what-if columns below.

# %% [markdown]
# ### BUG-030: a tick coarser than the ladder (US 2-year note)
#
# The US 2-year note has a very small tick (each instrument's is in `MEAN_REVERSION_SETTINGS`), but the spacing of the ladder can be smaller still: the position
# levels are close together for a low price vol and a large average position, and closer again when the attenuation is above one. Then
# two neighbouring rungs, the buy limit at $P_a(n+1)$ and the sell limit at $P_a(n-1)$ (two spacings apart), **round to the same price**.
# The original's fill rule fills a buy limit when the price is at or below it and a sell limit when the price is at or above it, so a
# price exactly at that level fills **both**, and `fill_list_of_orders` raises "Impossible for multiple trades to be filled at a given
# level!" (`chapter26.py:536`). The package does not post a pair that coincides, and the run completes. We do not run the original here.
#
# First how the spacing compares with the tick for the three instruments of the chapter's settings, over all hourly bars:

# %%
def spacing_in_ticks(code: str) -> pd.Series:
    """Spacing of the attenuated ladder over the tick size, on every hourly bar of an instrument."""
    config, prepared = prepare(code)
    vals = overlay_values(prepared)
    stamps = prepared.hourly_price.index
    average = align_to_index(vals["average_position"], stamps)
    att = align_to_index(vals["attenuation"], stamps)
    return (10 * vals["price_vol"] / (MR_SCALAR * att * average) / config.tick_size).dropna()


ticks = {code: spacing_in_ticks(code) for code in MEAN_REVERSION_SETTINGS}
pd.DataFrame(
    {
        code: {
            "median spacing, in ticks": float(s.median()),
            "lowest spacing, in ticks": float(s.min()),
            "share of bars with two spacings under one tick": float((2 * s < 1).mean()),
        }
        for code, s in ticks.items()
    }
).round(3)

# %% [markdown]
# The S&P 500 micro future never has two spacings under a tick, so its recipes were never affected; the US 2-year note does on a share of
# bars. Now the bars themselves. We run the **package's** strategy on the 2-year note (so its coinciding pairs are not posted and the run completes) and, at every
# bar, ask a second question of the notebook's copy with the original's rules (`filter_new=False`, `drop_coinciding=False`): would it post a buy and a sell limit that coincide
# or cross after rounding? Only those bars are kept. The path through the data is the package's, not the original's, so the positions differ from what the original would hold.

# %%
us2_settings, us2 = prepare("US2")
us2_values = overlay_values(us2)
us2_index = us2.hourly_price.index
coinciding = []


def watching(bar: Bar) -> ListOfOrders:
    """The package's order function, recording the bars where the original's rules would post a coinciding pair."""
    original = overlay_orders(bar, us2_settings.tick_size, filter_new=False, drop_coinciding=False)
    buys = [o.limit_price for o in original if o.order_type is OrderType.LIMIT and o.qty > 0]
    sells = [o.limit_price for o in original if o.order_type is OrderType.LIMIT and o.qty < 0]
    if buys and sells and buys[0] >= sells[0]:
        seen = bar.values
        center, vol, average, att = (seen[k] for k in ("equilibrium", "price_vol", "average_position", "attenuation"))
        coinciding.append(
            dict(
                date=bar.date,
                held=bar.position,
                price=bar.price,
                attenuation=att,
                buy_exact=limit_price(bar.position + 1, center, vol, average, att),
                sell_exact=limit_price(bar.position - 1, center, vol, average, att),
                buy_limit=buys[0],
                sell_limit=sells[0],
            )
        )
    return mr_orders_with_overlays(bar, us2_settings.tick_size)


us2_trades = trades_frame(simulate_trades(us2.hourly_price, us2_values, watching, us2_settings.spread))
bars = pd.DataFrame(coinciding)
position_of = us2_index.get_indexer(bars["date"]) + 1
bars["price at the next bar"] = [us2.hourly_price.iloc[i] if i < len(us2_index) else np.nan for i in position_of]
both_fill = bars[(bars["price at the next bar"] <= bars["buy_limit"]) & (bars["price at the next bar"] >= bars["sell_limit"])]
print("US2 with the package completes:", len(us2_trades), "trades")
print("bars where the original's rules post a buy and a sell limit that coincide or cross after rounding:", len(bars), "| of them equal:", int((bars["buy_limit"] == bars["sell_limit"]).sum()))
print("of those, bars where the next price fills both limits (the original raises there):", len(both_fill))
assert len(both_fill) > 0
both_fill.head(1).T

# %% [markdown]
# Read the first bar of the last table: the two **exact** prices differ (look at `buy_exact` and `sell_exact`), but rounded to the tick they are
# the same number, and the price at the next bar sits exactly on that level, so the original's fill rule would fill both. The original
# would stop at the first such bar it reached; its own path through the data is not ours (its positions differ), so the stamp is not the
# bug log's, but the mechanism is the same. The fix, which the package applies, is to post nothing when the limits coincide, and the
# strategy then runs to the end of the data, as the first line above shows. It does not say anything about whether the 2-year note result is good: it only lets the run finish.

# %% [markdown]
# ## Experiment: which overlay does what?
#
# Five runs of the notebook's function on the same data. We compare them on the same sample (NOTE-017): the overlays that use the trend
# make no trade in the first months of the data, so the columns marked "common months" use only the full months after the **last**
# of the runs has its first return. Costs are split as in 07.2: commission, the spread paid by market orders (NOTE-022) and gross profit and
# loss (price changes of the position, marked at trade prices, NOTE-021); commission and gross add up to the net return, which the cell asserts.
# The last columns repeat the what-if of 07.2 for every variant: the **marketable limits** (NOTE-023, limits already beyond the price they
# were decided on, filled at their limit) filled at the price tested instead.

# %%
def account(prepared, run: Run) -> dict[str, float]:
    """Counts, costs and profit and loss of a run, as shares of the fixed capital."""
    config = prepared.settings
    trades = run.trades
    position = trades["qty"].cumsum()
    fx = align_to_index(prepared.fx, trades.index)
    gross_points = price_point_pnl(position, trades["price"])
    gross = float((gross_points * config.multiplier * align_to_index(prepared.fx, gross_points.index)).sum() / config.capital)
    commission = float(align_to_index(historic_costs(position, prepared.vol, config.commission), position.index).sum() / config.capital)
    tested = values_before(prepared.hourly_price, trades.index).to_numpy()
    paid = trades["qty"].to_numpy() * (trades["price"].to_numpy() - tested) * config.multiplier * fx.to_numpy() / config.capital
    net = float(run.perc.sum())
    assert np.isclose(gross - commission, net)
    return {
        "trades": len(trades),
        "contracts": int(trades["qty"].abs().sum()),
        "market-order fills": int(run.is_market.sum()),
        "spread paid by market orders": float(paid[run.is_market].sum()),
        "commission": commission,
        "gross": gross,
        "net": net,
    }


def marketable_what_if(prepared, run: Run) -> tuple[int, float, pd.Series]:
    """Count, cost and returns if the marketable limit fills had been filled at the price tested (as in 07.2)."""
    config = prepared.settings
    trades = run.trades
    stamps = prepared.hourly_price.index
    row = stamps.get_indexer(trades.index)
    assert (row >= 2).all()
    decided = prepared.hourly_price.iloc[row - 2].to_numpy()  # the price the order was decided on
    tested = values_before(prepared.hourly_price, trades.index).to_numpy()
    qty, fill = trades["qty"].to_numpy(), trades["price"].to_numpy()
    beyond = ~run.is_market & (((qty > 0) & (fill >= decided)) | ((qty < 0) & (fill <= decided)))
    repriced = trades.copy()
    repriced["price"] = np.where(beyond, tested, fill)
    perc = perc_returns_from_trades(repriced, prepared.fx, config.multiplier, config.capital, prepared.vol, config.commission)
    paid = float((qty * (fill - tested) * config.multiplier * align_to_index(prepared.fx, trades.index).to_numpy() / config.capital)[beyond].sum())
    return int(beyond.sum()), paid, perc


table = pd.DataFrame({name: account(inputs, run) for name, run in runs.items()}).T
what_if = {name: marketable_what_if(inputs, run) for name, run in runs.items()}
table["marketable limit fills"] = [w[0] for w in what_if.values()]
table["paid beyond the price tested by those"] = [w[1] for w in what_if.values()]
table["net if they filled at the price tested"] = [float(w[2].sum()) for w in what_if.values()]
first_return = max(run.perc.dropna().index[0] for run in runs.values())
common_start = (first_return + pd.offsets.MonthBegin(1)).normalize()
months = {name: sum_at_frequency(run.perc.loc[common_start:], Frequency.MONTH) for name, run in runs.items()}
table["net, common months"] = [float(m.sum()) for m in months.values()]
table["monthly SR, common months"] = [calculate_stats(run.perc.loc[common_start:], Frequency.MONTH)["sharpe_ratio"] for run in runs.values()]
table["monthly SR if marketable limits filled at the price tested, common months"] = [calculate_stats(w[2].loc[common_start:], Frequency.MONTH)["sharpe_ratio"] for w in what_if.values()]
table["net per trade (basis points of capital)"] = table["net"] / table["trades"] * 1e4
print("common sample starts", common_start.date(), "| months in it:", len(months["27: both overlays"]))
assert (table["net"] < 0).all() and (table["gross"] < 0).all() and (table["net if they filled at the price tested"] < 0).all()
assert table.loc["trend overlay only", "trades"] < 0.5 * table.loc["26: no overlay", "trades"]
assert table.loc["vol overlay only", "trades"] < table.loc["26: no overlay", "trades"]
assert table.loc["vol overlay only", "contracts"] > table.loc["26: no overlay", "contracts"]
whatif_net = table["net if they filled at the price tested"]
assert whatif_net["26: no overlay"] < whatif_net["both, no filter on new orders (BUG-029)"] < whatif_net["27: both overlays"]
table.T.round(3)

# %% [markdown]
# Every version has a negative gross, a negative net and a negative what-if net: **no version makes money on this data, before costs, after costs, or with the
# conservative fill rule relaxed**; the assertions above would have stopped the notebook otherwise. Read down the table (the paragraphs refer to it, not to numbers here).
#
# - **The trend overlay** takes more than half of the trades away (asserted above), and the loss falls with them. The cost rows fall too, but the gross row falls
#   by much more: most of the difference is in trades that are no longer made, not in cheaper trading.
# - **The vol overlay on its own** makes **fewer** fills but trades **more contracts** (both asserted): its ladder is closer in calm markets, so each fill is
#   worth more. Its net is a little better than recipe 26's; the next section puts that difference against the noise.
# - **Both overlays** do better than either alone on net in this sample.
# - **The version without the filter on new orders** is the BUG-029 version. Its gross and net losses are far larger than any other
#   row's. The row "paid beyond the price tested" is where most of it sits, and the what-if net next to it shows the size of the rest: with the marketable
#   limits filled at the price tested, this version is no longer catastrophic (asserted below: its what-if net is better than recipe 26's what-if net and worse than recipe 27's).
#   In this sample, then, most of the loss BUG-029 caused **as the original runs it** goes away under the relaxed fill rule of NOTE-023; the churn itself
#   is a smaller loss, and the filter still improves on it. The what-if reprices every marketable-limit fill of a run, not only the extra ones, so it is not a clean split of the loss into "fill rule" and "churn".
#
# **One plausible reason, not tested:** the trend filter removes the trades in which mean reversion fights a trend, and in this sample (07.2 measured
# the move after a fill) those are trades that lose. The experiment does not isolate that; it compares two runs.

# %% [markdown]
# ### How noisy is one instrument?
#
# The differences between the rows are smaller than they look. Two measures, on the common months. First, the approximate standard error of an
# annualised Sharpe ratio estimated from $y$ years of independent monthly returns, $\sqrt{(1+\tfrac12 \mathrm{SR}^2)/y}$ (it assumes returns that are
# independent and not too skewed, which these are not: it **understates** the noise). Second, a resampling of whole months (with replacement, fixed seed) of
# the **difference** in total net return between recipe 27 and recipe 26, the question of whether the overlays beat the plain strategy.

# %%
common = pd.DataFrame({name: m for name, m in months.items()})
n_months = len(common)
years = n_months / 12
noise = pd.DataFrame(
    {
        name: {
            "monthly SR": calculate_stats(runs[name].perc.loc[common_start:], Frequency.MONTH)["sharpe_ratio"],
            "approximate standard error": float(np.sqrt((1 + 0.5 * calculate_stats(runs[name].perc.loc[common_start:], Frequency.MONTH)["sharpe_ratio"] ** 2) / years)),
        }
        for name in runs
    }
).T
rng = np.random.default_rng(0)
draws = rng.integers(0, n_months, size=(5000, n_months))
gap = common["27: both overlays"].to_numpy() - common["26: no overlay"].to_numpy()
resampled = gap[draws].sum(axis=1)
low, high = np.quantile(resampled, [0.05, 0.95])
print(f"months: {n_months} ({years:.1f} years) | resamples drawn: {len(draws)}")
print(f"total net difference, recipe 27 minus recipe 26: {gap.sum():.3f}; resampled 5%-95% range: {low:.3f} to {high:.3f}")
print("share of resamples in which recipe 27 beats recipe 26:", round(float((resampled > 0).mean()), 3))
by_year = pd.DataFrame({name: run.perc.groupby(run.perc.index.year).sum() for name, run in runs.items() if name in ("26: no overlay", "27: both overlays")})
by_year["27 minus 26"] = by_year["27: both overlays"] - by_year["26: no overlay"]
print("calendar years in which recipe 27 beats recipe 26:", int((by_year["27 minus 26"] > 0).sum()), "of", len(by_year))
noise.round(3)

# %% [markdown]
# Read the printout. The approximate standard error of each Sharpe ratio is as large as, or larger than, the gap between neighbouring variants' ratios
# (for example between recipe 26 and the vol overlay alone), and that formula is the optimistic one: those gaps cannot be told from noise.
# The gap between recipe 27 and recipe 26 is larger. In this sample it is positive in every resample drawn (their number is printed; the printed share is the fraction in which 27 beats 26) and in most calendar years (the years table follows; it uses each run's whole sample, so 2013 and 2022 are partial years, and it does not use the common months), so within these
# data the improvement is not a few lucky months. Two cautions stop it from being a finding. First, resampling months can only show that the gap is steady **inside this one
# history**: it says nothing about another history or another instrument. Second, a version that trades much less loses less when it loses on every trade
# (07.2's lesson on `com`): the net per trade column is the fairer one to read, and every entry in it is negative. Treat the comparison as a description of one instrument and one
# history, not as evidence that the overlay would help on the next sample.

# %%
by_year.round(3)

# %% [markdown]
# ## Part VII wrap-up
#
# ### Every version, on the instruments of the chapter's settings
#
# The chapter's script runs the S&P 500 micro future only; its settings dictionary also holds the 10-year and 2-year notes. The table runs every
# version we have met in Part VII on all three, on **the same** lagged inputs (BUG-028 fixed), and, for the S&P 500 micro, adds the
# original's own outputs read from the golden masters (the daily values on their own date, and in the last rows BUG-028 and BUG-029 fixed one by one).
# Net return is the sum of returns on fixed capital over the instrument's whole sample (its "months" column); the "common months" columns use only the months after the last of that instrument's rows has a first return, so the rows of one instrument are compared on the same sample (NOTE-017); "lowest cumulative" is the lowest the cumulative return reached, so a number below minus one is a loss
# of more than the starting capital (NOTE-021).

# %%
def summary(prepared, trades: pd.DataFrame, perc: pd.Series) -> dict[str, float]:
    """One row of the wrap-up table."""
    cum = perc.fillna(0).cumsum()
    return {
        "trades": len(trades),
        "contracts": int(trades["qty"].abs().sum()),
        "net return": float(perc.sum()),
        "monthly SR": calculate_stats(perc, Frequency.MONTH)["sharpe_ratio"],
        "lowest cumulative": float(cum.min()),
        "months": len(sum_at_frequency(perc, Frequency.MONTH)),
    }


def golden_series(name: str) -> tuple[pd.DataFrame, pd.Series] | None:
    """Trades and returns from a golden master of the original script (SP500_micro), or None if the fixture is missing."""
    folder = Path(afts3.__file__).resolve().parents[2] / "tests" / "fixtures" / "golden" / name
    if not folder.exists():
        return None
    qty = pd.read_parquet(folder / "trade_qty__sp500.parquet")
    perc = pd.read_parquet(folder / "perc_return__sp500.parquet").set_index("date")["value"]
    return pd.DataFrame({"qty": qty["value"].to_numpy()}), perc


# every row first as (instrument, version, trades, returns); the common months of an instrument start after the last of its rows has a first return (NOTE-017)
series = []
for name, label in (("26", "26 as the original runs it"), ("27", "27 as the original runs it"), ("27@BUG-028", "27, BUG-028 fixed only")):
    golden = golden_series(name)
    if golden is not None:
        series.append((CODE, label, *golden))
for code in MEAN_REVERSION_SETTINGS:
    cfg, prepared = (settings, inputs) if code == CODE else prepare(code)
    vals = values if code == CODE else overlay_values(prepared)
    plain = run_mean_reversion(prepared)
    over = run_mean_reversion(prepared, overlays=True)
    notebook_copy = run_variant(prepared, vals, filter_new=False)
    series.append((code, "26 (BUG-028 fixed)", plain.trades, plain.perc_return))
    series.append((code, "27 without the filter on new orders (BUG-029)", notebook_copy.trades, notebook_copy.perc))
    series.append((code, "27 (package, BUG-028 and BUG-029 fixed)", over.trades, over.perc_return))
starts = {}
for code in MEAN_REVERSION_SETTINGS:
    first = max(perc.dropna().index[0] for c, _, _, perc in series if c == code)
    starts[code] = (first + pd.offsets.MonthBegin(1)).normalize()
rows = {}
for code, label, trades, perc in series:
    row = summary(None, trades, perc)
    common = perc.loc[starts[code]:]
    row["net, common months"] = float(common.sum())
    row["monthly SR, common months"] = calculate_stats(common, Frequency.MONTH)["sharpe_ratio"]
    rows[(code, label)] = row
print("common months start:", {code: day.date() for code, day in starts.items()})
golden_unfiltered = golden_series("27@BUG-028")
if golden_unfiltered is not None:
    assert np.isclose(float(golden_unfiltered[1].sum()), rows[(CODE, "27 without the filter on new orders (BUG-029)")]["net return"])
wrap = pd.DataFrame(rows).T
wrap.index.names = ["instrument", "version"]
assert (wrap["net return"] < 0).all()
if (CODE, "26 as the original runs it") in wrap.index:
    # the look-ahead flatters the original, on the whole sample and on the common months
    for column in ("net return", "net, common months"):
        assert wrap.loc[(CODE, "26 as the original runs it"), column] > wrap.loc[(CODE, "26 (BUG-028 fixed)"), column]
        assert wrap.loc[(CODE, "27 as the original runs it"), column] > wrap.loc[(CODE, "27, BUG-028 fixed only"), column]
print("every row loses money:", bool((wrap["net return"] < 0).all()), "| rows with a cumulative return below minus one:", int((wrap["lowest cumulative"] < -1).sum()), "of", len(wrap))
wrap.round(3)

# %% [markdown]
# ### What this table shows, and what it does not
#
# **Measured, in this notebook and the two before it.**
#
# - Every row of the table has a negative net return. The assertion above would stop the notebook otherwise. No version, with or without the fixes
#   and the overlays, makes money on this data, for any of the three instruments.
# - The original's results are flattered by the look-ahead of BUG-028 (07.2): the rows "as the original runs it" lose less than the same strategy
#   with the daily values counted from the next midnight.
# - The overlay as the original runs it loses far more than no overlay at all (BUG-029); with the missing filter added it loses much less than recipe
#   26 on all three instruments. That is a statement about this sample: the noise section showed the gap is steady inside one history, which does not make it a
#   result for another. For the S&P 500 micro the golden row "27, BUG-028 fixed only" and the notebook's own unfiltered run agree.
# - In this sample, and by the what-if of the experiment table (which reprices **all** the marketable-limit fills of a run, not only the extra limits, so it is not a clean split between the fill rule and the churn), most of the unfiltered overlay's loss goes away when those fills are made at the price tested: the fill rule of NOTE-023 matters a great deal here.
# - Where the line "lowest cumulative" is below minus one, the backtest lost more than the starting capital and went on trading
#   with money an account would not have had (NOTE-021): the table counts those rows in its printed line.
#
# **Plausible reasons, not tested here.**
#
# - Fills are only tested against the hourly price, and a limit fills when the price moves through it. That is a conservative rule (NOTE-023) and
#   it also means the strategy buys into moves that are still under way. The price after a fill moved against the position on average in 07.2.
# - In the early years the hourly data has only a few prices a day (07.1, NOTE-024), so those years test few orders.
#
# **Not shown by any table here.** Nothing here estimates what the strategy would do on other instruments, other years or with real fills; the three
# instruments share one set of settings and the same period; one instrument's Sharpe ratio is noisy; and no table is evidence that a version
# **would** make money. The honest lesson of Part VII is about method:
#
# 1. A daily value stamped at midnight can hold a price from later that day, and a backtest that reads it early will flatter itself (BUG-028).
# 2. An overlay called "safer" can contain a bug that makes it worse; run the switch off and on in your own copy and count what changed (BUG-029).
# 3. Check the invariants of a simulator on every instrument you run: a crash on the next instrument is a bug, not bad luck (BUG-030).
# 4. A return above one hundred per cent of a fixed capital is a sum of dollar losses, not an account (NOTE-021).
# 5. Compare versions on the same sample and say how noisy the comparison is.
# 6. A conservative fill rule can dominate a result: re-run with it relaxed (the what-if) before blaming the strategy, or the fix.
# 7. Paper trade anything you build before risking money; none of this is a recommendation.

# %% [markdown]
# ## Pitfalls
#
# - **A zero forecast is not "no orders".** The original still posts limits around the position when the forecast is zeroed, so positions open against
#   the trend and are closed by a market order (BUG-029); in this sample the loss is largely limits filled at their own price when the market was far away (NOTE-023); the what-if of the experiment table reprices all marketable-limit fills, so the split is not clean.
# - **A pair of limits can coincide after rounding** when the tick is coarse against the spacing of the ladder; the original stops with an error when the next price sits on that level
#   (BUG-030). Check that the prices of an order list differ before filling it.
# - **A daily sign with a NaN row** is a missing value to a bar that looks it up unless the NaN rows are dropped first: dropped, the bar carries the last known value.
# - **An overlay changes two things at once**: whether to trade and how much. Run each alone before saying which one helped.
# - **Compare on the same sample.** The trend overlay starts trading later than the plain strategy; compare months both have.
# - **A loss beyond 100 per cent** of fixed capital means the account would have been closed (NOTE-021).
# - **Not financial advice.** Nothing here suggests that any version works.

# %% [markdown]
# ## Recap
#
# - The **overlay** of chapter 27 adds two rules to the strategy of 07.2: the **trend sign** (the sign of the EWMAC with spans 16 and 64) and the **vol attenuation (regime multiplier)**.
# - The trend sign zeroes a mean-reversion forecast that disagrees with it and closes a position against it with a market order; the attenuation multiplies the forecast and
#   widens or narrows the **limit-price ladder** by dividing its spacing by the attenuation.
# - **BUG-029:** the original still posts both limits when the forecast is zeroed, creating **opposing-trend round trips**; the notebook's copy without the filter reproduces
#   the original (BUG-028 fixed) and measures their count and cost. In this sample, by the what-if (which reprices all marketable-limit fills, so not a clean split), most of the loss is limits filled at their own price when the market was far away (NOTE-023); a filter on
#   new orders removes the round trips.
# - **BUG-030:** with a coarse tick, **coinciding limits** round to one price and the original raises when the next price sits on that level; the package does not post them.
# - Of the overlays, the trend filter takes most of the trades and most of the loss away; the vol overlay on its own moves the result less, by an amount we cannot clearly distinguish from noise. Every version still loses money,
#   and the comparison of any two versions is a comparison inside one instrument and one history.
# - Losses above 100 per cent of **fixed capital** (NOTE-021) mean the account would have been closed. Data from the next midnight (**known from the next midnight**) is what keeps the daily inputs causal.
#
# ## Glossary terms
#
# - **Overlay**, **Trend sign**, **Opposing-trend round trip**, **Coinciding limits** (new terms).
# - **Vol attenuation (regime multiplier)**, **Limit-price ladder**, **Known from the next midnight**, **Fixed capital**, **Look-ahead (bias)**,
#   **Market order**, **Limit order**, **Mean-reversion forecast**, **Equilibrium**, **Price vol** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 27.
# - Previous: [07.2](07_2_fast_mean_reversion.ipynb), *Fast mean reversion*.
# - Next: [08.1](08_1_cross_instrument_spreads.ipynb), *Cross-instrument spreads* (Part VIII).
