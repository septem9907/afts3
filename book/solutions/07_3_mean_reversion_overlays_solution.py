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
import sys

sys.path.insert(0, "..")

# %%
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 07.3 Safer mean reversion with overlays: solutions
#
# Worked answers to the exercises in `07_3_mean_reversion_overlays`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.backtest.event.fills import round_to_tick
from afts3.backtest.event.mean_reversion import mr_orders, mr_orders_with_overlays
from afts3.backtest.event.orders import OrderType
from afts3.backtest.event.simulator import Bar
from afts3.forecasts.rules.mean_reversion import limit_price

# %% [markdown]
# ### Exercise 1: which orders survive the trend filter?

# %%
EX1 = dict(price=2735.0, center=2735.0, vol=20.0, average=8.0, trend=1.0, attenuation=1.0, held=(-1, 0, 1))
# Position -1 is against the trend (+1): rule 2 closes it with one market order and nothing else is posted.
# Position 0: the buy limit leads to +1 (with the trend) and survives; the sell limit would lead to -1 (against it) and is dropped.
# Position +1: the buy limit leads to +2 and the sell limit to 0; both survive.
orders_total = 1 + 1 + 2
market_orders = 1
dropped_by_filter = 1
print(orders_total, market_orders, dropped_by_filter)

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
# The filter only ever removes the limit that would take a position **across** the trend: at flat, one of the two. A position already against
# the trend never reaches the filter, because rule 2 closes it first with a market order.

# %% [markdown]
# ### Exercise 2: the attenuated limit price by hand

# %%
EX2 = dict(center=2735.0, vol=20.0, average=8.0, attenuation=0.8, tick=0.25)
# spacing = 10 * vol / (9.3 * attenuation * average)
spacing = 10 * EX2["vol"] / (9.3 * EX2["attenuation"] * EX2["average"])
# P(1) = E - spacing, rounded to the tick
buy_limit_ticked = round((EX2["center"] - spacing) / EX2["tick"]) * EX2["tick"]
# the plain spacing divides by 1 instead of 0.8, so the ratio is 1 / attenuation
spacing_ratio = 1 / EX2["attenuation"]
print(spacing, buy_limit_ticked, spacing_ratio)

# %%
_exact2 = limit_price(1, EX2["center"], EX2["vol"], EX2["average"], EX2["attenuation"])
_plain2 = limit_price(1, EX2["center"], EX2["vol"], EX2["average"])
_checks.check_close(spacing, EX2["center"] - _exact2, "spacing")
_checks.check_close(buy_limit_ticked, round_to_tick(_exact2, EX2["tick"]), "buy_limit_ticked")
_checks.check_close(spacing_ratio, (EX2["center"] - _exact2) / (EX2["center"] - _plain2), "spacing_ratio")

# %% [markdown]
# An attenuation below one **widens** the ladder (the strategy waits for a bigger move before adding a contract); above one it narrows it.

# %% [markdown]
# ### Exercise 3: count the opposing-trend round trips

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

# Flat-to-flat round trips close at fills 2, 4, 6 and 8. Fill 2 is with the trend (+1). Fills 4 and 6 close positions held against -1,
# fill 8 closes a short held against +1: three opposing round trips.
opposing_round_trips = 3
closing_contracts = 1 + 2 + 1
spread_dollars = closing_contracts * EX3["spread"] * EX3["multiplier"]
print(opposing_round_trips, closing_contracts, spread_dollars)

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
# Counting every flat-to-flat round trip gives one more than counting the opposing ones: a round trip is opposing only if the position it holds is
# against the trend in force. Each opposing round trip ends with a market order and pays the whole spread (NOTE-022).
