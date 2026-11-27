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
# # 07.2 Fast mean reversion: solutions
#
# Worked answers to the exercises in `07_2_fast_mean_reversion`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.backtest.event.fills import round_to_tick
from afts3.backtest.event.mean_reversion import mr_orders
from afts3.backtest.event.simulator import Bar
from afts3.forecasts.rules.mean_reversion import limit_price, mr_forecast, optimal_position
from afts3.timeseries import align_to_index, known_next_day

# %% [markdown]
# ### Exercise 1: forecast and limit price by hand

# %%
EX1 = dict(price=2728.0, center=2735.0, vol=20.0, average=8.0, scalar=9.3, tick=0.25)
# forecast = (equilibrium - price) / vol * scalar
forecast = (EX1["center"] - EX1["price"]) / EX1["vol"] * EX1["scalar"]
# P(n) = E - n * 10 * vol / (scalar * average), with n = 1
buy_limit_exact = EX1["center"] - 1 * 10 * EX1["vol"] / (EX1["scalar"] * EX1["average"])
buy_limit_ticked = round(buy_limit_exact / EX1["tick"]) * EX1["tick"]
print(forecast, buy_limit_exact, buy_limit_ticked)

# %%
_f = float(mr_forecast(EX1["price"], EX1["center"], EX1["vol"], EX1["scalar"]))
_exact = limit_price(1, EX1["center"], EX1["vol"], EX1["average"], 1.0, EX1["scalar"])
_checks.check_close(forecast, _f, "forecast")
_checks.check_close(buy_limit_exact, _exact, "buy_limit_exact")
_checks.check_close(buy_limit_ticked, round_to_tick(_exact, EX1["tick"]), "buy_limit_ticked")

# %% [markdown]
# The price is below the equilibrium, so the forecast is positive (a buy signal). The wanted position at that forecast is
# less than one contract, so the price at which the wanted position would be one contract lies **below** today's
# price: the buy limit is a patient order and does not fill at once. Rounding to the tick moves it to the nearest quarter point.

# %% [markdown]
# ### Exercise 2: a position from a price

# %%
EX2 = dict(price=2690.0, center=2735.0, vol=20.0, average=8.0, held=12)
raw_forecast = (EX2["center"] - EX2["price"]) / EX2["vol"] * 9.3  # beyond the cap of 20
capped = min(raw_forecast, 20.0)
wanted_position = round(capped * EX2["average"] / 10)
order_qty = wanted_position - EX2["held"]  # more than one contract away: one market order
print(raw_forecast, capped, wanted_position, order_qty)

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
# The raw forecast is above the cap of 20, so the cap decides the wanted position. Without the cap the wanted position would
# be larger and the order one contract bigger. The strategy is more than one contract away from its wanted position, so
# it posts a single market order for the difference instead of the two limits.

# %% [markdown]
# ### Exercise 3: which alignment looks ahead?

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
# A gives the bars of 3 January the value stamped 3 January, which is a price taken later that day.
looking_ahead = "A"
leaked_value = 110.0  # what A shows at 08:00 on the 3rd; B shows the value of the 2nd, 100.0
bars_affected = 3  # all three bars of the 3rd differ; on the 4th the two also differ, but we count the 3rd only
print(looking_ahead, leaked_value, bars_affected)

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
# Alignment A shows 110 at eight in the morning, a number that belongs to a price taken later that day: that is the look-ahead of BUG-028. Alignment B
# shows the value of the previous day, which was complete by midnight. B is what `known_next_day` gives, and the rule is causal
# whatever the time of day of the daily price. The look-ahead affects every bar of the day before the daily price is taken: here
# all three.
