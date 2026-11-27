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
# # 04.1 Futures curves and carry
#
# ## Where this comes from
#
# Strategy 10 of AFTS: instead of following price trends, bet on the **shape of the
# futures curve**. Hold contracts that would earn money if prices stayed where they are
# (positive **carry**) and short those that would lose. Carver's `chapter10.py` measures
# carry from two neighbouring contracts, annualises it, divides it by volatility, smooths
# it and turns it into a forecast. In `afts3` these steps are the functions of
# `afts3.forecasts.rules.carry`, and the strategy is **recipe 10**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 10 (Strategy 10: basic carry) |
# | Original file | `legacy/afts_original/chapter10.py` (`calculate_annualised_carry`, `_total_year_frac_from_contract_series`, `calculate_vol_adjusted_carry`, `calculate_smoothed_carry`, `calculate_forecast_for_carry`, `calculate_combined_carry_forecast`) |
# | `afts3` modules | `afts3.forecasts.rules.carry` (`contract_year_fraction`, `annualised_carry`, `vol_adjusted_carry`, `smoothed_carry`, `carry_forecast`), `afts3.forecasts.scaling` (`CARRY_SCALAR`, `get_fdm`) |
# | Recipe id | `10` |

# %% [markdown]
# ## Why this matters
#
# Carry is the second big idea of the book after trend. It uses information trend cannot
# see (the prices of *other* delivery months), so it tends to make and lose money at
# different times. That difference is what makes combining the two worthwhile (04.2).

# %% [markdown]
# ## Learning objectives
#
# - Explain the **futures curve**, **contango** and **backwardation** in plain words.
# - Tell the **price contract** from the **carry contract** in the carry table.
# - Derive the **year fraction** of a contract id and compute **annualised carry** by hand,
#   with the right sign.
# - Divide carry by volatility and smooth it into a **carry forecast**.
# - Explain what `span` and `com` mean in an EWMA, and why a missing keyword in the
#   original code (BUG-004) changed the smoothing.
# - Run recipe 10 and read its results honestly.
#
# ## Prerequisites
#
# - Notebook 00.2 (futures, contracts, rolling) and 00.3 (the carry table).
# - Notebook 01.4 (`blended_vol`, EWMA and span).
# - Notebooks 03.4 (forecasts, scalars, capping) and 03.6 (combining speeds, FDM).

# %% [markdown]
# ## Intuition first
#
# ### The futures curve
#
# On any day, natural gas futures trade for many delivery months at once: October,
# November, December and so on. Each has its own price. Plot those prices against the
# delivery month and you get the **futures curve** (also called the term structure).
#
# - **Contango**: the curve slopes **up**; later months cost more than nearer ones.
# - **Backwardation**: the curve slopes **down**; later months are cheaper.
#
# The picture below uses made-up numbers, just to fix the idea.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.combine import combine_forecasts
from afts3.forecasts.registry import RuleInputs, register, rule_names
from afts3.forecasts.rules.carry import (
    annualised_carry,
    carry_forecast,
    contract_year_fraction,
    smoothed_carry,
    vol_adjusted_carry,
)
from afts3.forecasts.scaling import CARRY_SCALAR, cap, get_fdm
from afts3.risk.volatility import blended_vol

months = ["Oct", "Nov", "Dec", "Jan", "Feb", "Mar"]
fig, ax = plt.subplots()
ax.plot(months, [8.0, 8.1, 8.2, 8.3, 8.4, 8.5], marker="o", label="contango (up)")
ax.plot(months, [8.5, 8.4, 8.3, 8.2, 8.1, 8.0], marker="o", label="backwardation (down)")
ax.set_title("Two made-up futures curves on the same day")
ax.set_xlabel("delivery month")
ax.set_ylabel("futures price")
ax.legend()
plt.show()

# %% [markdown]
# ### Rolling down the curve
#
# Suppose the curve is in contango and you hold the December contract at 8.2, while
# November trades at 8.1. A month from now, December will have as long left to run as
# November has today. If the **shape of the curve does not change**, December will then
# be priced like November is today: 8.1. You lose 0.1 even though "the market" did not
# move. In backwardation the same slide works in your favour.
#
# That gain or loss from sliding along an unchanged curve is **carry**. A long position
# earns positive carry in backwardation and negative carry in contango; a short position
# the opposite. The carry strategy goes long when carry is positive and short when it is
# negative.
#
# Carry is *not* a guaranteed return: the whole curve moves every day, usually by much
# more than the slide. Carry is a tilt, not a sure thing; whether it pays on average is a
# question for the backtest at the end of this notebook.
#
# ### The carry table: price contract and carry contract
#
# We do not have the whole curve, just two points on it per day (notebook 00.3):
#
# - `price` is the price of the **price contract**, the one the strategy holds (its price
#   is the `current` price in the daily table);
# - `carry` is the price of the **carry contract**, a neighbouring delivery month used to
#   measure the slope;
# - `price_contract` and `carry_contract` say which months they are, as numbers like
#   `20221200` (December 2022; the last two digits are always `00`).
#
# Look at the last day of both instruments:

# %%
repo = ParquetRepository()
gas_carry = repo.carry("GAS_US")
sp_carry = repo.carry("SP500_micro")
pd.concat({"GAS_US": gas_carry.iloc[-1], "SP500_micro": sp_carry.iloc[-1]}, axis=1)

# %% [markdown]
# For `GAS_US` the strategy holds December 2022 at 8.206 and the carry contract is the
# **nearer** November contract at 8.065. December is dearer: contango, so a long position
# would roll down from 8.206 towards 8.065, negative carry.
#
# For `SP500_micro` the carry contract is the **further** March 2023 contract, at 4,115
# against 4,085 for December. Again the later month is dearer: contango, negative carry.
# (For equity indices, futures are dearer than the index when interest rates are higher
# than dividend yields.)
#
# So the carry contract can sit on either side of the price contract. The formula below
# handles both cases automatically; you only have to remember the rule:
#
# > **Carry is positive when the later contract is cheaper (backwardation).**
#
# ### Carry over time
#
# Natural gas has a strong season: winter contracts are expensive because demand peaks in
# winter. Let us compute the annualised carry (defined below) and average it by calendar
# month.

# %%
gas_prices = repo.daily_prices("GAS_US")
gas_vol = blended_vol(gas_prices["adjusted"], gas_prices["current"])
gas_ann_carry = annualised_carry(gas_carry)
gas_vol_adj = vol_adjusted_carry(gas_carry, gas_vol)

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
gas_vol_adj.loc["2015":"2022"].plot(ax=ax1, title="GAS_US vol-adjusted carry, 2015-2022")
ax1.axhline(0, color="black", linewidth=0.8)
by_month = gas_vol_adj.groupby(gas_vol_adj.index.month).mean()
by_month.plot.bar(ax=ax2, title="Average by calendar month, 1990-2022")
ax2.set_xlabel("month")
plt.show()
print(f"share of days with positive gas carry: {(gas_ann_carry.dropna() > 0).mean():.0%}")

# %% [markdown]
# Gas carry is negative most of the time (contango). It is deeply negative in September
# and October, when the strategy holds a winter contract (usually December or January)
# and the nearer contract is cheaper. It is positive on average only from December to
# February (strongly in December and January, about 1.0 and 0.8; barely in February, about
# 0.1), when the held spring contract is cheaper than the nearer winter one. Keep this
# seasonal swing in mind when we come to smoothing.

# %% [markdown]
# ## The maths, explained
#
# ### Step 1: a contract id as a year fraction
#
# A contract id is $x = 10000 \times \text{YYYY} + 100 \times \text{MM}$, for example
# $x = 20221200$ for December 2022. Two integer operations take it apart:
#
# - $\lfloor x / 10000 \rfloor = \text{YYYY}$ (whole division drops the month), e.g.
#   $2022$;
# - $(x \bmod 10000) / 100 = \text{MM}$ (the remainder holds the month), e.g. $12$.
#
# The **year fraction** puts the contract on a time line measured in years:
#
# $$y(x) = \text{YYYY} + \frac{\text{MM}}{12}$$
#
# December 2022 gives $2022 + 12/12 = 2023.0$; November 2022 gives $2022.9167$. (January
# counts as $1/12$ rather than $0$; that offset does not matter because we only ever use
# *differences* of year fractions.) This is `contract_year_fraction`.
#
# ### Step 2: annualised carry
#
# Write $P$ for the price of the price contract and $C$ for the price of the carry
# contract, with year fractions $y_P$ and $y_C$. Then
#
# $$\text{annualised carry} = \frac{P - C}{y_C - y_P}$$
#
# - The numerator is the price gap between the two contracts.
# - The denominator is how far apart they are in years ($1/12$ for neighbouring months,
#   $1/4$ for neighbouring quarters). Dividing by it turns "gap per $1/12$ of a year" into
#   "gap per year", so instruments with monthly and quarterly contracts are comparable.
#
# Check the sign in both cases:
#
# - **Carry contract later** (SP500): $y_C - y_P > 0$. Carry is positive when $P > C$,
#   that is when the later contract is cheaper. Backwardation, positive carry.
# - **Carry contract nearer** (GAS_US): $y_C - y_P < 0$. Carry is positive when $P < C$,
#   that is when the held (later) contract is cheaper. Again backwardation, positive.
#
# The flipping sign of the denominator does the bookkeeping for you. For the last gas row:
# $(8.206 - 8.065) / (2022.9167 - 2023.0) = 0.141 / (-1/12) = -1.692$ dollars per
# year: the roll-down loss per year if the curve kept its shape.
#
# ### Step 3: adjust for risk
#
# Carry in price points is not comparable across instruments (gas trades around 2 to 9,
# the S&P 500 in the thousands) or over time. As with the EWMAC in 03.4 we divide by
# volatility, here the **annual** volatility in price points, $\sigma_t \times p_t$
# (`vol.annual_price_terms()`; $\sigma_t$ is the yearly percentage volatility of notebook
# 01.4 and $p_t$ the current price):
#
# $$\text{vol-adjusted carry}_t = \frac{\text{annualised carry}_t}{\sigma_t\, p_t}$$
#
# It reads like a Sharpe ratio: the yearly return you would get from carry alone, if
# prices did not move, per unit of yearly risk. A value of $0.5$ means "carry pays half a
# standard deviation a year".
#
# ### Step 4: smooth it
#
# Raw carry jumps around: on roll days the pair of contracts changes, and gas carry swings
# with the season. We smooth it with an EWMA (notebook 01.4). Carver uses four spans,
# $s = 5, 20, 60$ and $120$ business days.
#
# pandas lets you set how fast an EWMA forgets in several equivalent ways. Each sets the
# weight $\alpha$ given to the newest value (older values get $1 - \alpha$ of the previous
# average):
#
# - **span** $s$: $\alpha = 2 / (s + 1)$, written `ewm(span=s)`;
# - **centre of mass** $c$: $\alpha = 1 / (1 + c)$, written `ewm(com=c)` **or `ewm(c)`**,
#   because `com` is the *first positional* argument of `ewm`.
#
# Setting the two $\alpha$ equal, $2/(s+1) = 1/(1+c)$, gives
#
# $$c = \frac{s - 1}{2} \qquad\text{or equivalently}\qquad s = 2c + 1 .$$
#
# **BUG-004.** Carver's code writes `risk_adj_carry.ewm(span).mean()`. The variable is
# called `span`, but without the keyword pandas reads it as a centre of mass. So "span 20"
# really meant $c = 20$, an effective span of $2 \times 20 + 1 = 41$: a smoother about
# twice as slow as intended. `afts3` writes `ewm(span=span)`
# (`smoothed_carry`), as the variable name says. The bug log records it as BUG-004.
#
# ### Step 5: scale, cap and combine
#
# As for trend, multiply by a forecast scalar to put it on the forecast scale (average
# absolute value 10) and cap at ±20. Carver's carry scalar is 30 for every span
# (`CARRY_SCALAR`):
#
# $$F^{(s)}_t = \max\big(-20,\; \min(20,\; 30 \times \text{smoothed carry}^{(s)}_t)\big)$$
#
# Recipe 10 averages the four spans with equal weights and multiplies by the carry FDM
# from Carver's table, $1.04$ for four carry rules, then caps again (the steps of 03.6).
# The FDM is small because the four smoothed versions of the *same* signal are highly
# correlated.

# %%
print("CARRY_SCALAR:", CARRY_SCALAR, "| carry FDM for 4 spans:", get_fdm(4, "carry"))

# %% [markdown]
# Here is BUG-004 in a picture: the gas vol-adjusted carry with the intended span 20 and
# with what the original code computed (centre of mass 20, effective span 41).

# %%
window = slice("2018-01-01", "2020-12-31")
fig, ax = plt.subplots()
gas_vol_adj.loc[window].plot(ax=ax, color="lightgray", label="raw vol-adjusted carry")
gas_vol_adj.ewm(span=20).mean().loc[window].plot(ax=ax, label="ewm(span=20): afts3")
gas_vol_adj.ewm(com=20).mean().loc[window].plot(
    ax=ax, label="ewm(20) = ewm(com=20): original"
)
ax.axhline(0, color="black", linewidth=0.8)
ax.set_title("GAS_US carry smoothing: span 20 versus centre of mass 20")
ax.legend()
plt.show()

# %% [markdown]
# The `afts3` line (span 20) follows the raw carry more closely; the original (centre of
# mass 20) lags further behind and smooths away more of the seasonal swing.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: a year fraction
#
# What is the year fraction of contract `20221100` (November 2022)? Use the formula
# $\text{YYYY} + \text{MM}/12$, by hand or with `//` and `%`.

# %%
year_fraction_nov22 = None  # TODO: 2022 + 11 / 12

# %%
_checks.check_close(
    year_fraction_nov22,
    contract_year_fraction(pd.Series([20221100])).iloc[0],
    "year_fraction_nov22",
)

# %% [markdown]
# ### Exercise 2: annualised carry for gas, by hand
#
# Here is the gas carry row for 3 January 2022:

# %%
DATE = "2022-01-03"
gas_carry.loc[DATE]

# %% [markdown]
# Compute the annualised carry on that day with
# $(P - C) / (y_C - y_P)$, reading $P$, $C$ and the two contracts from the row above.
# Is the result positive or negative, and is the market in contango or backwardation?

# %%
gas_ann_carry_jan22 = None  # TODO: (price - carry) / (year_frac(carry) - year_frac(price))

# %%
_checks.check_close(gas_ann_carry_jan22, gas_ann_carry.loc[DATE], "gas_ann_carry_jan22")

# %% [markdown]
# ### Exercise 3: vol-adjusted carry
#
# Divide your answer by the annual volatility in price points on the same day,
# `gas_vol.annual_price_terms().loc[DATE]`.

# %%
gas_vol_adj_jan22 = None  # TODO: gas_ann_carry_jan22 / gas_vol.annual_price_terms() on DATE

# %%
_checks.check_close(gas_vol_adj_jan22, gas_vol_adj.loc[DATE], "gas_vol_adj_jan22")

# %% [markdown]
# ### Exercise 4: what span does `ewm(20)` really use?
#
# The original wrote `ewm(20)`, which pandas reads as centre of mass $c = 20$. Which
# **span** gives the same $\alpha$? Solve $2/(s+1) = 1/(1+c)$ for $s$.

# %%
equivalent_span = None  # TODO: the span s with the same alpha as com=20

# %%
_alpha_com20 = 1 / (1 + 20)
_checks.check_close(equivalent_span, 2 / _alpha_com20 - 1, "equivalent_span")

# %% [markdown]
# ### Exercise 5: the span-20 carry forecast
#
# Build the whole span-20 carry forecast series for gas: smooth `gas_vol_adj` with
# `ewm(span=20)`, multiply by 30 and cap at ±20 (`.clip(-20, 20)`).

# %%
my_carry_forecast = None  # TODO: (gas_vol_adj.ewm(span=20).mean() * 30).clip(-20, 20)

# %%
gas_inputs = RuleInputs(
    gas_prices["adjusted"], gas_prices["current"], gas_vol, carry=gas_carry
)
_checks.check_close(
    my_carry_forecast, carry_forecast(gas_inputs, 20), "my_carry_forecast"
)

# %% [markdown]
# ## The library way
#
# `carry_forecast(inputs, span)` does steps 1 to 5 for one span; it needs a `RuleInputs`
# with the carry table. Combining the four spans with `combine_forecasts` and the carry
# FDM reproduces recipe 10's gas forecast:

# %%
SPANS = [5, 20, 60, 120]
gas_forecasts = pd.DataFrame({s: carry_forecast(gas_inputs, s) for s in SPANS})
gas_combined = combine_forecasts(
    [gas_forecasts[s] for s in SPANS], None, get_fdm(4, "carry")
)
result10 = run_recipe("10")
gap = (gas_combined - result10.outputs["forecast__gas"].reindex(gas_combined.index)).abs()
print("largest difference from recipe 10's gas forecast:", gap.max())

ax = gas_combined.loc["2015":"2022"].plot(title="GAS_US combined carry forecast (recipe 10)")
ax.set_ylabel("forecast")
plt.show()

# %% [markdown]
# In a configuration file the same strategy is four rule entries and the carry FDM table
# (`examples/configs/ch10_carry.yaml`):
#
# ```yaml
# instruments:
#   SP500_micro: {weight: 0.5}
#   GAS_US: {weight: 0.5}
# rules:
#   - {rule: carry, span: 5}
#   - {rule: carry, span: 20}
#   - {rule: carry, span: 60}
#   - {rule: carry, span: 120}
# fdm: auto
# fdm_table: carry
# position_management: {method: buffering, buffer_fraction: 0.1}
# ```
#
# How big are the forecasts? The scalar 30 is meant to give an average absolute forecast
# of 10.

# %%
sp_prices = repo.daily_prices("SP500_micro")
sp_vol = blended_vol(sp_prices["adjusted"], sp_prices["current"])
sp_combined = result10.outputs["forecast__sp500"]
_helpers.show_stats(
    {
        name: {
            "mean |forecast|": f.abs().mean(),
            "mean forecast": f.mean(),
            "share at the cap": (f.abs() >= 20).mean(),
        }
        for name, f in {"GAS_US": gas_combined, "SP500_micro": sp_combined}.items()
    }
)

# %% [markdown]
# Neither is close to 10. Gas forecasts average about 14 in size, are mostly short (the
# average forecast is about −9) and sit at the ±20 cap about 30% of the time; S&P 500
# forecasts average only about 5. Carver set
# one scalar from many instruments, and two instruments need not match it (03.4 found the
# same for trend). Now the results:

# %%
_helpers.show_stats(result10.stats)

# %% [markdown]
# Honest reading:
#
# - Carry made money on gas (Sharpe ratio about 0.28) and lost money on the S&P 500
#   (about −0.15). The aggregate Sharpe ratio is about 0.17, well below the trend recipes
#   of Part III.
# - Before 2009 S&P 500 carry was mostly negative (futures above the index), so the
#   strategy was mostly **short** through a long bull market: its summed returns to the
#   end of 2008 are about −87% of capital. From 2009, with interest rates low, carry was
#   mostly positive and the S&P 500 part gained about 32%.
# - The drawdowns are measured on **summed** returns (notebook 01.1), so they can exceed
#   100%.
# - Two instruments and one history are a tiny sample. Do not judge carry as an idea on
#   this table alone; 04.2 shows what it adds next to trend.
#
# ### BUG-004: what did the fix change?
#
# We can reproduce the original by registering our own rule that smooths with
# `ewm(com=span)`, then running recipe 10's configuration with it.

# %%
if "carry_original" not in rule_names():

    @register("carry_original", needs=("carry",))
    def carry_original(inputs: RuleInputs, span: int) -> pd.Series:
        """Carry forecast smoothed as in the original code (BUG-004: com, not span)."""
        smooth = vol_adjusted_carry(inputs.carry, inputs.vol).ewm(com=span).mean()
        return cap(smooth * CARRY_SCALAR)


config10 = load_config(CONFIG_DIR / "ch10_carry.yaml")
original_rules = [{**r.model_dump(), "rule": "carry_original"} for r in config10.rules]
original10 = run_backtest(config10.with_updates(rules=original_rules), repo)
_helpers.show_stats(
    {
        "original smoothing (com)": original10.stats["aggregate"],
        "afts3, BUG-004 fixed (span)": result10.stats["aggregate"],
    }
)

# %% [markdown]
# The aggregate Sharpe ratio goes from 0.1774 with the original smoothing to 0.1671 with
# the fix (the bug log records these numbers, and for recipe 11 of 04.2: 0.3699 to
# 0.3707). The fix makes results neither clearly better nor worse: the Sharpe ratio is a
# little lower, while the maximum drawdown is smaller (1.60 to 1.24, about 22% smaller).
# What it does is make the code do what it says. That the *slower* original smoothing
# happened to give a slightly higher Sharpe ratio here is a reminder that tiny differences
# in a backtest are mostly noise.

# %% [markdown]
# ## Experiment
#
# - Try other spans, for example 250 (about a year). Does a year-long smoother remove the
#   gas season? Plot `smoothed_carry(gas_carry, gas_vol, 250)`.
# - Compute carry for `US10` (bonds) with `repo.carry("US10")`. Is it mostly positive or
#   negative? Remember NOTE-002 below.
# - Estimate a carry scalar from data as in 03.4: $10 / \text{mean}|\text{smoothed
#   carry}|$ for gas and for the S&P 500. How far from 30 are they? (This is in sample.)
# - When was S&P 500 carry positive? Group `annualised_carry(sp_carry) > 0` by decade.

# %% [markdown]
# ## Pitfalls
#
# - **Getting the sign wrong.** Carry is positive when the later contract is cheaper.
#   Always divide by $y_C - y_P$, never by its absolute value.
# - **Thinking carry is a free return.** It is what you earn if the curve keeps its
#   shape; prices move by much more than the roll-down most days.
# - **`ewm(x)` is a centre of mass.** Always name the parameter: `ewm(span=...)`,
#   `ewm(com=...)` or `ewm(halflife=...)`. BUG-004 is a one-word slip that changed every
#   carry forecast.
# - **Data on its own calendar (NOTE-002).** The carry tables do not share the price
#   table's dates. `GAS_US` has 311 and `SP500_micro` 261 carry rows on days with no
#   price (mostly US holidays, where `price` and `carry` are empty). The S&P 500 carry
#   table ends on 2022-09-09, three weeks before the prices end on 2022-09-30. And the
#   US10 carry `price` usually equals the *previous* day's daily price: it is stamped one
#   business day late. Like the original, `afts3` computes carry on the **union** of carry
#   and price dates and forward-fills both, so the last known carry is carried over gaps.
#   That means the final three weeks of the S&P 500 forecast use carry from 2022-09-09.
#   Before trusting any data set, check that its dates line up with the prices you trade.
# - **The same contract twice.** From 2020-04-23 to 2020-05-25 the gas table lists July
#   2020 as both price and carry contract, so $P - C = 0$ and $y_C - y_P = 0$. The carry
#   is $0/0$, missing, and is forward-filled from the last good value.
# - **Seasonality.** Much of gas carry is the calendar: winter contracts are dear every
#   year. A short span makes the forecast swing with the seasons; a long span averages
#   them out. Carver deals with seasonal carry in a later strategy (notebook 05.4).
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The futures curve slopes up (contango) or down (backwardation). Carry is the gain or
#   loss from rolling down an unchanged curve; positive in backwardation for a long.
# - Annualised carry $= (P - C)/(y_C - y_P)$ with year fraction $y = \text{YYYY} +
#   \text{MM}/12$; the sign takes care of itself whichever side the carry contract is on.
# - Divide by the annual price volatility, smooth with an EWMA (`span=`, not the
#   positional `com`; BUG-004), multiply by 30, cap at ±20, combine four spans with FDM
#   1.04.
# - On these two instruments carry earned on gas, lost on the S&P 500, and the aggregate
#   Sharpe ratio was about 0.17. The BUG-004 fix moved it from 0.1774 to 0.1671.
#
# ## Glossary terms
#
# - **Futures curve (term structure)**, **contango**, **backwardation**, **roll down**.
# - **Carry**, **annualised carry**, **vol-adjusted carry**, **carry forecast**.
# - **Price contract**, **carry contract**, **year fraction**, **centre of mass**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 10 (Strategy 10).
# - `docs/bug-log.md`: BUG-004 (smoothing) and NOTE-002 (carry calendar).
# - Next: 04.2, *Combining trend and carry*.
