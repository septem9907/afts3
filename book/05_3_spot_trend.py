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
# # 05.3 Spot trend
#
# ## Where this comes from
#
# So far every trend rule in this book looked at the **back-adjusted price** (00.2): the
# price series stitched across contract rolls so that its daily changes are the real gains
# and losses of holding the future. Chapter 14 asks whether the trend rule should look at
# something slightly different: a **synthetic spot price**, the adjusted price with the
# **carry** (04.1) taken out. In `afts3` the rule is `spot_trend`, built on the function
# `synthetic_spot`; the strategy is **recipe 14**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 14 (spot trend) |
# | Original file | `legacy/afts_original/chapter14.py` (`calculate_synthetic_spot`, `pd_series_of_diff_index_in_years`), with the EWMAC rule from `chapter11.py` |
# | `afts3` modules | `afts3.forecasts.rules.prices` (`synthetic_spot`, `spot_trend`), `afts3.forecasts.rules.carry` (`annualised_carry`, `contract_year_fraction`), `afts3.backtest.engine.run_backtest` |
# | Recipe id | `14` (config `examples/configs/ch14_spot_trend.yaml`) |
# | Bug-log entries | [NOTE-002](../docs/bug-log.md) (the carry data sits on its own calendar) |
#
# What the original does, read from the code: it builds the synthetic spot for each
# instrument, hands it to chapter 11's EWMAC machinery *in place of the adjusted price*
# (speeds 16, 32 and 64, equal weights), and then sizes positions, buffers them and
# computes returns exactly as before. Volatility, FX and costs still use the real prices:
# only the series the trend rule looks at changes. There is no carry rule in this
# strategy; carry only appears as something to *remove*.

# %% [markdown]
# ## Why this matters
#
# A futures trader earns two things: the **move in the underlying price** and the
# **carry** (04.1), which is what the futures curve pays for holding a contract as it rolls
# towards expiry. A back-adjusted price lumps the two together. A trend rule on that price
# is therefore reading a mix. Chapter 14 separates the two so that the trend rule looks at
# the price movement alone. Whether that is better is an empirical question for you to
# examine with the experiments below; what you will take away here is how to do the
# separation, which is a small piece of date arithmetic that is easy to get wrong.

# %% [markdown]
# ## Learning objectives
#
# - Explain the split: back-adjusted return = spot return + carry.
# - Compute the **annualised carry**, the **years elapsed** between carry dates, and the
#   carry earned per period.
# - Build the **synthetic spot** from them, by hand on a two-date toy example and then on
#   real data, and check it against `synthetic_spot`.
# - Build the `spot_trend` forecast from the synthetic spot.
# - Run recipe 14 and compare it with plain EWMAC on the same instruments.
# - Explain why the carry data's own calendar (NOTE-002) makes the series longer and gappy.
#
# ## Prerequisites
#
# - Notebook 04.1 (carry, annualised carry, carry contract) and 04.2.
# - Notebooks 03.4 and 03.6 (EWMAC forecast, scalars, speeds).

# %% [markdown]
# ## Intuition first
#
# ### Where does the adjusted price's return come from?
#
# Think of a futures contract on gas. Say the futures curve is in **contango** (04.1): later
# months cost more than nearer ones. If the *spot* price (the price for immediate delivery)
# does not move, the futures price of the contract you hold will still drift down towards
# it as expiry approaches (the **roll down**, 04.1). Holding a long position in such a
# market *loses* carry even if the spot price is flat. In **backwardation** (later months
# cheaper) it is the other way round: a long position *earns* carry.
#
# The back-adjusted price records the gains and losses of actually holding and rolling the
# future, so:
#
# $$ \text{change in adjusted price} \;=\; \text{change in spot} \;+\; \text{carry earned} . $$
#
# We do not observe the spot price directly in this data set, but we do observe the carry.
# Rearranging gives the **synthetic spot**:
#
# $$ \text{synthetic spot} \;=\; \text{adjusted price} \;-\; \text{cumulated carry} . $$
#
# "Synthetic" because it is a *reconstruction* from carry data, not a quoted spot price.
# Let us see the idea on real data before we do the arithmetic. We load the S&P 500 and gas
# adjusted prices and their carry tables (00.3) and let the library build the synthetic
# spot.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.carry import annualised_carry, contract_year_fraction
from afts3.forecasts.rules.prices import SECONDS_IN_YEAR, spot_trend, synthetic_spot
from afts3.forecasts.rules.trend import ewmac, ewmac_forecast
from afts3.forecasts.scaling import EWMAC_SCALARS, cap
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
CODES = ["SP500_micro", "GAS_US"]
prices = {code: repo.daily_prices(code) for code in CODES}
carry = {code: repo.carry(code) for code in CODES}
vols = {code: blended_vol(p["adjusted"], p["current"]) for code, p in prices.items()}
inputs = {
    code: RuleInputs(p["adjusted"], p["current"], vols[code], carry[code])
    for code, p in prices.items()
}
spot = {code: synthetic_spot(prices[code]["adjusted"], carry[code]) for code in CODES}

# Compare the two series over the dates where both exist.
rows = {}
for code in CODES:
    both = pd.concat(
        [prices[code]["adjusted"], spot[code]], axis=1, keys=["adj", "spot"], sort=True
    ).dropna()
    adj_change = both["adj"].iloc[-1] - both["adj"].iloc[0]
    spot_change = both["spot"].iloc[-1] - both["spot"].iloc[0]
    rows[code] = {
        "from": both.index[0].date(),
        "to": both.index[-1].date(),
        "change in adjusted price": adj_change,
        "change in synthetic spot": spot_change,
        "carry earned (difference)": adj_change - spot_change,
    }
pd.DataFrame(rows).T

# %% [markdown]
# Prices are in the instrument's own units (index points for the S&P 500, dollars per
# unit of gas), so compare the columns *within* a row, not between rows. The last column is
# the part of the adjusted price's change that the carry accounts for over the window. Its
# sign tells you whether a long position earned carry (positive) or paid it (negative).
# Now a picture of gas, where the carry matters most.

# %%
gas_both = pd.concat(
    [prices["GAS_US"]["adjusted"], spot["GAS_US"]],
    axis=1,
    keys=["adj", "spot"],
    sort=True,
).dropna()
fig, ax = plt.subplots()
ax.plot(gas_both["adj"], label="adjusted price")
ax.plot(gas_both["spot"], label="synthetic spot (adjusted minus carry)")
ax.set_title("Gas: the adjusted price and the synthetic spot")
ax.set_ylabel("price units")
ax.legend()
plt.show()

# %% [markdown]
# The two lines start together and then pull apart as the carry piles up. A trend rule
# applied to the second line responds to the movements of the underlying price only; a
# trend rule applied to the first also responds to the slow build-up of carry.

# %% [markdown]
# ## The maths, explained
#
# Everything follows from four small steps. Let $A_t$ be the adjusted price on day $t$.
#
# ### Step 1: annualised carry
#
# As in 04.1,
# $$ k_t = \frac{P_t - C_t}{y^{C}_t - y^{P}_t} , $$
#
# where $P_t$ is the price of the contract you hold, $C_t$ the price of the carry
# (neighbouring) contract, and $y^{P}_t$, $y^{C}_t$ their delivery dates written as a
# fractional year (`contract_year_fraction`: a contract id such as 20221200, meaning
# December 2022, becomes 2022 + 12/12 = 2023). The denominator is the gap between the two
# contracts *in years*, so $k_t$ is the carry **per year**, in price units. It is positive
# in backwardation.
#
# ### Step 2: years elapsed between dates
#
# $$ \Delta_t = \frac{\text{seconds between date } t-1 \text{ and date } t}{60 \times 60 \times 24 \times 365.25} . $$
#
# The 365.25 allows for leap years. A normal weekday gives a small $\Delta_t$ (about
# $1/365$); a weekend gives about three times that. The first row has no previous date, so
# its $\Delta$ is 0.
#
# ### Step 3: carry earned in each period, and its running total
#
# $$ c_t = \Delta_t \times k_t , \qquad K_t = \sum_{s \le t} c_s . $$
#
# If the annual carry is 4 price units and a quarter of a year has passed, you earned about
# 1 unit. $K_t$, the **cumulated carry**, is the running total. Note that the *later*
# date's annualised carry is applied to the time that has just passed (the code does not
# average the two ends).
#
# ### Step 4: subtract
#
# $$ S_t = A_t - K_t . $$
#
# That is the synthetic spot. In the code: `adjusted_price - carry_per_period.cumsum()`.
#
# One more thing to know before building it: the calendar. The result lives on the
# **union** of the price dates and the carry dates, and is NaN where the carry is NaN
# (a NaN carry value gives a NaN spot). The next cell shows how different the two
# calendars are (NOTE-002).

# %%
cal = {}
for code in CODES:
    price_dates, carry_dates = prices[code].index, carry[code].index
    cal[code] = {
        "price dates": len(price_dates),
        "carry dates": len(carry_dates),
        "carry dates not in prices": len(carry_dates.difference(price_dates)),
        "prices end": price_dates[-1].date(),
        "carry ends": carry_dates[-1].date(),
        "carry rows with no carry value": int(carry[code]["carry"].isna().sum()),
        "synthetic spot rows": len(spot[code]),
        "synthetic spot rows with a value": int(spot[code].notna().sum()),
    }
pd.DataFrame(cal)

# %% [markdown]
# The carry table has dates the price table does not (mostly holidays, when the price is
# missing; the bug log's NOTE-002 gives the details), it can end on a different date, and
# many carry values are missing. The synthetic spot lives on the union of the two calendars
# and has a value only where the carry does. Data like this is passed through unchanged;
# the strategy has to live with it.
#
# ### A first look at the date arithmetic
#
# A small example on made-up data, using the library functions. Two carry dates, six months
# apart; the price contract is June, the carry contract December.

# %%
toy_dates = pd.to_datetime(["2020-01-01", "2020-07-01"])
toy_carry = pd.DataFrame(
    {
        "price": [100.0, 104.0],
        "carry": [99.0, 102.0],
        "price_contract": [20200600, 20200600],
        "carry_contract": [20201200, 20201200],
    },
    index=toy_dates,
)
toy_adjusted = pd.Series([100.0, 104.0], index=toy_dates)
pd.DataFrame(
    {
        "contract gap (years)": contract_year_fraction(toy_carry["carry_contract"])
        - contract_year_fraction(toy_carry["price_contract"]),
        "annualised carry": annualised_carry(toy_carry),
    }
)

# %% [markdown]
# The contract gap is half a year, so a price difference of 1 point becomes an annualised
# carry of 2 points per year, and 2 points becomes 4 on the second date. Before we build
# the spot, here is a second example that shows what a *NaN* carry value does. The
# middle date has no carry.

# %%
gap_dates = pd.to_datetime(["2020-01-01", "2020-04-01", "2020-07-01"])
gap_carry = pd.DataFrame(
    {
        "price": [100.0, np.nan, 104.0],
        "carry": [99.0, np.nan, 102.0],
        "price_contract": [20200600] * 3,
        "carry_contract": [20201200] * 3,
    },
    index=gap_dates,
)
gap_adjusted = pd.Series([100.0, 102.0, 104.0], index=gap_dates)
pd.DataFrame(
    {
        "adjusted": gap_adjusted,
        "synthetic spot": synthetic_spot(gap_adjusted, gap_carry),
    }
)

# %% [markdown]
# On the middle date the synthetic spot is NaN, as promised. On the last date it is the
# adjusted price minus the carry earned over the **last three months only** (the days
# between the middle date and the last date). The interval that *ends* on a row with a NaN
# carry value (here January to April) contributes nothing to the running total, so every
# later synthetic-spot value is permanently offset by that interval's carry. (In a stretch
# of several NaN rows, the interval from the last NaN row to the next valid row *is*
# subtracted; only the earlier intervals are lost.)
#
# Rows that are **absent** from the carry table altogether behave differently: the next
# row's elapsed time then spans the whole gap, so that carry is subtracted. We can see it by
# dropping the middle row.

# %%
omit_carry = gap_carry.drop(gap_carry.index[1])
omit_adjusted = gap_adjusted.drop(gap_adjusted.index[1])
pd.DataFrame(
    {
        "adjusted": omit_adjusted,
        "synthetic spot": synthetic_spot(omit_adjusted, omit_carry),
    }
)

# %% [markdown]
# Now the last date subtracts the carry of the full six months. That is how the original
# behaves and `afts3` keeps it; it is worth knowing when you look at the synthetic spot of
# an instrument whose carry table has NaN carry values.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: years elapsed
#
# For the two dates of the toy example, how many years elapsed? Use the seconds in a year
# `SECONDS_IN_YEAR` (that is 60 × 60 × 24 × 365.25, imported above) and set `years_elapsed`.

# %%
d0, d1 = toy_dates
years_elapsed = None  # TODO: seconds between d1 and d0, divided by SECONDS_IN_YEAR

# %%
_checks.check_close(years_elapsed, 182 / 365.25, "years_elapsed")

# %% [markdown]
# ### Exercise 2: the toy synthetic spot by hand
#
# With the annualised carry of the second date (4 points per year) and your `years_elapsed`,
# compute the synthetic spot on the **second** date: the adjusted price on that date, minus
# the carry earned over the period (the first row's period is zero, so it earns nothing).
# Set `toy_spot_second`. The adjusted prices are in `toy_adjusted`.

# %%
toy_spot_second = None  # TODO: adjusted price on the second date minus years_elapsed * 4

# %%
_checks.check_close(
    toy_spot_second, float(synthetic_spot(toy_adjusted, toy_carry).iloc[1]), "toy_spot_second"
)

# %% [markdown]
# ### Exercise 3: write `my_synthetic_spot`
#
# Write `my_synthetic_spot(adjusted_price, carry)` for a price `Series` and a carry
# `DataFrame` like `carry["GAS_US"]`. Steps: annualised carry (use `annualised_carry`),
# the years between consecutive dates (`ann_carry.index.to_series().diff()` gives
# `Timedelta` values; `.dt.total_seconds()` converts them to seconds; the first one is
# missing, treat it as 0), carry per period, `cumsum()`, and subtract from the adjusted
# price. The subtraction aligns on dates by itself. The check compares you with the
# library on the toy example and on the real gas data.

# %%
def my_synthetic_spot(adjusted_price: pd.Series, carry_table: pd.DataFrame) -> pd.Series:
    # TODO: annualised carry -> years between rows -> carry per period -> cumsum -> subtract
    return None


# %%
_mine_toy = my_synthetic_spot(toy_adjusted, toy_carry)
_mine_gas = my_synthetic_spot(prices["GAS_US"]["adjusted"], carry["GAS_US"])
_checks.check_true(
    None
    if _mine_toy is None
    else bool(
        np.allclose(
            np.asarray(_mine_toy, dtype=float),
            synthetic_spot(toy_adjusted, toy_carry),
            equal_nan=True,
        )
        and _mine_gas.index.equals(spot["GAS_US"].index)
        and np.allclose(
            np.asarray(_mine_gas, dtype=float), spot["GAS_US"], equal_nan=True
        )
    ),
    "my_synthetic_spot",
    "years = diff of the carry index in seconds / SECONDS_IN_YEAR, first = 0; "
    "spot = adjusted - (years * ann_carry).cumsum()",
)

# %% [markdown]
# ### Exercise 4: the spot-trend forecast
#
# The `spot_trend` rule is the familiar EWMAC forecast (03.4) computed from the synthetic
# spot instead of the adjusted price. Build `my_spot_forecast` for gas at fast span 64:
# EWMAC of the synthetic spot (`ewmac(spot, 64, 256)`), divided by the daily price-terms
# volatility of the **real** instrument (`vols["GAS_US"].daily_price_terms()`), times the
# scalar `EWMAC_SCALARS[64]`, capped with `cap`. Compare with
# `spot_trend(inputs["GAS_US"], 64)`.

# %%
my_spot_forecast = None  # TODO: cap(ewmac(spot, 64, 256) / daily price vol * scalar)

# %%
_checks.check_true(
    None
    if my_spot_forecast is None
    else bool(
        np.allclose(
            np.asarray(my_spot_forecast, dtype=float),
            spot_trend(inputs["GAS_US"], 64),
            equal_nan=True,
        )
    ),
    "my_spot_forecast",
    "the vol is the real instrument's vol; only the price series changes",
)

# %% [markdown]
# ### Exercise 5: how different is it from plain EWMAC?
#
# For gas at span 64, compute `corr_gas`, the correlation between the spot-trend forecast
# (`spot_trend(inputs["GAS_US"], 64)`) and the plain capped EWMAC forecast
# (`ewmac_forecast(inputs["GAS_US"], 64)`), and `size_ratio`, the mean absolute spot-trend
# forecast divided by the mean absolute plain forecast. (`Series.corr` aligns on dates and
# ignores missing values.) Think about what each should look like: two forecasts built from
# nearly the same price should be strongly related; removing carry changes their size by
# some amount, not by a factor of several.

# %%
corr_gas = None  # TODO: correlation of the two span-64 forecasts for GAS_US
size_ratio = None  # TODO: mean |spot trend forecast| / mean |plain forecast|

# %%
_checks.check_true(
    None if corr_gas is None else bool(0.5 < corr_gas < 1.0),
    "corr_gas",
    "a correlation lies between -1 and 1; these forecasts share most of their signal",
)
_checks.check_true(
    None if size_ratio is None else bool(0.3 < size_ratio < 1.5),
    "size_ratio",
    "a ratio of two mean absolute forecasts, both on the same scale",
)

# %% [markdown]
# ## The library way
#
# Recipe 14 is a normal backtest (`examples/configs/ch14_spot_trend.yaml`):
#
# ```yaml
# instruments:
#   SP500_micro: {weight: 0.5}
#   GAS_US: {weight: 0.5}
# rules:
#   - {rule: spot_trend, fast_span: 16}
#   - {rule: spot_trend, fast_span: 32}
#   - {rule: spot_trend, fast_span: 64}
# fdm: auto
# position_management: {method: buffering, buffer_fraction: 0.1}
# ```
#
# `spot_trend(inputs, fast_span)` builds the synthetic spot from the instrument's carry
# table, runs EWMAC on it, divides by the instrument's own volatility, applies the scalar
# and caps at ±20. The rule *needs* carry data (it is registered with `needs=("carry",)`),
# which is why the engine loads the carry table for it.
#
# ### A fair comparison
#
# The fair comparison is **the same three speeds on the same instruments with the plain
# EWMAC rule** (`ewmac`, on the adjusted price). We build it with `config.with_updates`.

# %%
result14 = run_recipe("14")
config14 = load_config(CONFIG_DIR / "ch14_spot_trend.yaml")
plain_config = config14.with_updates(
    name="plain_ewmac_16_32_64",
    rules=[{"rule": "ewmac", "fast_span": n} for n in (16, 32, 64)],
)
plain = run_backtest(plain_config, repo)
spot_bt = result14.backtest  # the backtest behind recipe 14

_helpers.show_stats(
    {
        "recipe 14 (spot trend)": result14.stats["aggregate"],
        "plain EWMAC 16/32/64": plain.stats["aggregate"],
    }
)

# %%
print("stats keys:", list(spot_bt.stats))
_helpers.show_stats(
    {
        **{f"spot trend, {code}": spot_bt.stats[code] for code in CODES},
        **{f"plain, {code}": plain.stats[code] for code in CODES},
    }
)

# %% [markdown]
# How alike are the two strategies? The correlation of their daily portfolio returns and of
# their combined forecasts (per instrument), and the contracts traded per year, summed over
# both instruments (each contract costs money to trade, 03.2).

# %%
years = len(plain.portfolio_returns) / 256
pd.Series(
    {
        "correlation of daily portfolio returns": float(
            spot_bt.portfolio_returns.corr(plain.portfolio_returns)
        ),
        "correlation of forecasts, SP500_micro": float(
            spot_bt.forecasts["SP500_micro"].corr(plain.forecasts["SP500_micro"])
        ),
        "correlation of forecasts, GAS_US": float(
            spot_bt.forecasts["GAS_US"].corr(plain.forecasts["GAS_US"])
        ),
        "span-64 forecast days with a value, SP500_micro, spot trend": int(
            spot_trend(inputs["SP500_micro"], 64).notna().sum()
        ),
        "span-64 forecast days with a value, SP500_micro, plain": int(
            ewmac_forecast(inputs["SP500_micro"], 64).notna().sum()
        ),
        "contracts traded per year, spot trend": float(
            spot_bt.traded_positions.diff().abs().sum().sum() / years
        ),
        "contracts traded per year, plain": float(
            plain.traded_positions.diff().abs().sum().sum() / years
        ),
    },
    name="comparison",
).round(3)

# %%
window = slice("2015-01-01", "2018-12-31")
fig, ax = plt.subplots()
ax.plot(plain.forecasts["GAS_US"].loc[window], label="plain EWMAC")
ax.plot(spot_bt.forecasts["GAS_US"].loc[window], label="spot trend")
ax.axhline(0, color="grey", linewidth=0.8)
ax.set_title("Gas: combined forecast, plain versus spot trend")
ax.legend()
plt.show()

# %% [markdown]
# Reading these honestly:
#
# - The two aggregates are in the first table, the per-instrument rows in the second.
#   Compare the Sharpe ratios, but keep in mind that two backtests on two instruments differ
#   by amounts that are small relative to their noise (04.2). It does not show that the
#   spot version is better, and it does not show that it is worse.
# - The correlation row says how much of the two strategies is the same trend signal. A
#   high correlation means removing the carry changes the forecast only a little most of the
#   time; the interesting days are where they disagree (the plot).
# - The two instruments are very different in how much carry matters: compare the
#   carry-earned column in the first table of this notebook for S&P 500 and gas. A rule that
#   removes carry can only matter where there is carry to remove.
# - The synthetic spot itself has many missing values (see the calendar table), yet the
#   forecast is available on almost as many days as the plain one (the last rows of the
#   comparison): the moving averages simply carry on across the gaps. The forecast of a
#   day with a patchy carry table is therefore built from a spot series that skipped some
#   carry, as the pitfalls below explain.

# %% [markdown]
# ## Experiment
#
# - Add `US10` (it has a carry table too) with `config.with_updates(instruments={"US10":
#   {"weight": 0.34}})`: the update is a deep merge, so it adds an instrument; lower the
#   other two weights to match. Repeat the comparison. Where does spot trend differ most
#   from plain?
# - Run spot trend at one speed only (64) and compare with plain EWMAC at 64.
# - Combine the two: use both `spot_trend` and `carry` rules in one config (the carry rule
#   is from 04.1). The synthetic spot has carry removed; the carry rule adds it back as its
#   own forecast. Is that a cleaner way of mixing trend and carry than 04.2's?
# - Plot `spot["GAS_US"]` and the adjusted price together for the last three years.
#   When the two lines move apart, is carry positive or negative?
# - Hand-check Exercise 3 on a three-date toy table with a NaN in the middle (the second
#   toy example above). Does your function match the library's NaNs?

# %% [markdown]
# ## Pitfalls
#
# - **Elapsed time from neighbouring rows only.** The interval that ends on a row with a NaN
#   carry value is never subtracted, so later synthetic-spot values stay offset by its
#   carry; rows absent from the table are different, because the next row spans the whole
#   gap (the two toy examples in the maths section). Check how many NaN carry values a
#   table has before trusting its synthetic spot.
# - **Calendars that do not match (NOTE-002).** The carry table has its own dates; the
#   synthetic spot lives on the union of both calendars and is NaN where either side lacks
#   data. Aligning series on dates, not positions, is essential.
# - **Sign conventions.** Annualised carry is positive in backwardation. Subtracting the
#   wrong sign would *add* carry to the price. Test the sign on a toy example, as in
#   Exercise 2.
# - **It is a reconstruction.** The "spot" is built from a neighbouring contract's price
#   difference, spread over the gap between the contracts, so it is an approximation of the
#   real spot price, not a quoted one.
# - **Using the synthetic spot for everything.** In recipe 14 only the *trend signal* looks
#   at the synthetic spot; volatility, costs and returns use the real prices. Mixing them up
#   would change what is being measured.
# - **Two instruments, one history.** The comparison shows how the idea works, not
#   whether it is worth it.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The adjusted price's change is the spot change plus the carry earned; subtracting the
#   cumulated carry gives a **synthetic spot price**.
# - The **cumulated carry** is the running sum of annualised carry times the years elapsed
#   since the previous date, using the elapsed time between neighbouring rows.
# - The result lives on the union of the price and carry dates and is NaN where carry is
#   NaN; the interval ending on a NaN carry value is not subtracted (rows absent from the
#   table are spanned by the next row's elapsed time).
# - `spot_trend` is EWMAC on the synthetic spot, scaled by the instrument's real
#   volatility; recipe 14 uses speeds 16, 32 and 64.
# - Compared with plain EWMAC on the same instruments, the forecasts are alike but not the
#   same; two instruments cannot tell us which version is better.
#
# ## Glossary terms
#
# - **Synthetic spot price**, **Cumulated carry**, **Years elapsed (between dates)**,
#   **Spot trend**, **Union calendar**.
# - **Annualised carry**, **Contango** (existing terms, extended).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 14 (Strategy 14).
# - Robert Carver, *Systematic Trading* (2015), on carry and on the forecast rules.
# - Next: 05.4, *Seasonal carry, and look-ahead bias* (Chapter 15).
