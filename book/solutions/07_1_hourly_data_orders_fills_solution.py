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
# # 07.1 Hourly data, orders and fills: solutions
#
# Worked answers to the exercises in `07_1_hourly_data_orders_fills`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.backtest.event.fills import fill_market_order, fill_orders, round_to_tick
from afts3.backtest.event.orders import ListOfOrders, Order, OrderType
from afts3.backtest.event.simulator import simulate_trades

STAMP = pd.Timestamp("2024-01-02 10:00")
TOY_TICK = TOY_SPREAD = 0.25


def toy_orders(bar):
    """Toy strategy: buy half a point below the price when flat, sell a point above when long."""
    if bar.position == 0:
        return ListOfOrders([Order(OrderType.LIMIT, 1, round_to_tick(bar.price - 0.5, TOY_TICK))])
    return ListOfOrders([Order(OrderType.LIMIT, -1, round_to_tick(bar.price + 1.0, TOY_TICK))])


def trace(prices):
    """Fills of the toy strategy on a short hourly price list (the notebook's version also logs the loop)."""
    index = pd.date_range("2024-01-02 09:00", periods=len(prices), freq="h")
    return None, simulate_trades(pd.Series(prices, index=index, dtype=float), {}, toy_orders, TOY_SPREAD)


# %% [markdown]
# ### Exercise 1: fill three lists of orders by hand

# %%
EX_PRICE, EX_SPREAD = 2738.75, 0.25
lists = [
    ListOfOrders([Order(OrderType.LIMIT, 1, 2739.5), Order(OrderType.LIMIT, -1, 2741.0)]),
    ListOfOrders([Order(OrderType.MARKET, -3)]),
    ListOfOrders([Order(OrderType.LIMIT, 1, 2738.0), Order(OrderType.LIMIT, -1, 2740.0)]),
]
# list 1: the buy limit 2739.50 is at or above the price, so it fills at its limit; the sell limit
#         2741.00 is above the price, so it does not. Fill price 2739.50.
# list 2: a market sell fills at the price minus the spread: 2738.75 - 0.25.
# list 3: the buy limit 2738.00 is below the price and the sell limit 2740.00 is above it: nothing fills.
fill_prices = [2739.5, EX_PRICE - EX_SPREAD, float("nan")]
# lists 1 and 2 fill at a price worse than 2738.75 (a buy above it, a sell below it)
worse_than_price = 2
print(fill_prices, worse_than_price)

# %%
_trades = [fill_orders(orders, EX_PRICE, STAMP, EX_SPREAD) for orders in lists]
_checks.check_close(fill_prices, [t.price if t.filled else np.nan for t in _trades], "fill_prices")
_checks.check_close(
    worse_than_price,
    sum(t.filled and t.qty * (t.price - EX_PRICE) > 0 for t in _trades),
    "worse_than_price",
)

# %% [markdown]
# A buy limit fills when the price is at or below it, and a sell limit when the price is at or
# above it, in both cases at the limit. Only the limits on the "wrong" side of the price fill, and they fill
# at the limit rather than at the better market price. The market order always fills, one spread
# away from the price on the side that hurts.

# %% [markdown]
# ### Exercise 2: round to the tick

# %%
EX_TICK = 1 / 64
limit_prices = [111.40, 111.4375, 111.3251]
# price / tick = 7129.6, 7132.0, 7124.8; nearest whole ticks 7130, 7132, 7125
rounded = [7130 * EX_TICK, 7132 * EX_TICK, 7125 * EX_TICK]
# distances in ticks: 0.4, 0.0, 0.1936 (the largest is the first)
largest_move_ticks = max(abs(r - p) for r, p in zip(rounded, limit_prices)) / EX_TICK
print(rounded, largest_move_ticks)

# %%
_rounded = [round_to_tick(p, EX_TICK) for p in limit_prices]
_checks.check_close(rounded, _rounded, "rounded")
_checks.check_close(
    largest_move_ticks,
    max(abs(r - p) for r, p in zip(_rounded, limit_prices)) / EX_TICK,
    "largest_move_ticks",
)

# %% [markdown]
# Divide by the tick, round to a whole number of ticks, multiply back. The second price is already
# a whole number of ticks (a multiple of 1/64), so it does not move; no price can move by more than half a tick.

# %% [markdown]
# ### Exercise 3: the cost of crossing the spread

# %%
EX3_PRICE, EX3_SPREAD, EX3_MULT, EX3_CAPITAL = 111.40, 1 / 64, 1000, 100_000
# the buy fills at price + spread, the sell at price - spread: the round trip loses two spreads
# per contract, 4 contracts, times the multiplier
round_trip_dollars = 2 * EX3_SPREAD * 4 * EX3_MULT
round_trip_pct_of_capital = 100 * round_trip_dollars / EX3_CAPITAL
print(round_trip_dollars, round_trip_pct_of_capital)

# %%
_buy = fill_market_order(Order(OrderType.MARKET, 4), EX3_PRICE, STAMP, EX3_SPREAD)
_sell = fill_market_order(Order(OrderType.MARKET, -4), EX3_PRICE, STAMP, EX3_SPREAD)
_loss = (_buy.qty * _buy.price + _sell.qty * _sell.price) * EX3_MULT  # paid for the buy minus received for the sell
_checks.check_close(round_trip_dollars, _loss, "round_trip_dollars")
_checks.check_close(round_trip_pct_of_capital, 100 * _loss / EX3_CAPITAL, "round_trip_pct_of_capital")

# %% [markdown]
# Both orders pay the whole spread (NOTE-022), so the round trip is two spreads per contract. The
# percentage is the dollars over capital times one hundred.

# %% [markdown]
# ### Exercise 4: trace the toy on new prices

# %%
EX4_PRICES = [101.0, 100.0, 99.0, 99.5, 101.5]
# 10:00 sees 101.0, flat: buy limit 100.5.            11:00 sees 100.0 <= 100.5: fills at 100.5, long;
#       posts a sell limit at 101.0.
# 12:00 sees 99.0 < 101.0: no fill; posts a sell limit at 100.0.
# 13:00 sees 99.5 < 100.0: no fill; posts a sell limit at 100.5. The last price, 101.5, is never tested.
trade_prices = [100.5]
final_position = 1
print(trade_prices, final_position)

# %%
_, _ex4_trades = trace(EX4_PRICES)
_checks.check_true(
    None if trade_prices is None else list(trade_prices) == [t.price for t in _ex4_trades],
    "trade_prices",
    "Which price is tested at each stamp? Compare with the trace table above.",
)
_checks.check_close(final_position, sum(t.qty for t in _ex4_trades), "final_position")

# %% [markdown]
# The buy limit fills at its limit (not at the lower price tested). After that the price never
# comes back up to the sell limit before the data ends, and each new sell limit is posted one point
# above a price that keeps being lower, so the toy ends long one contract: the trade is open and the
# profit and loss of an open position is not counted by the loop (NOTE-021 will come back to this in 07.2).
