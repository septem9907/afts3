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
# # 01.3 Risk targeting with a fixed volatility
#
# ## Where this comes from
#
# Strategy 2 of AFTS: instead of holding "one contract", decide first how much risk you
# want, then work out how many contracts give you that risk. Carver's `chapter2.py`
# estimates the S&P 500's volatility from the last 30 days and sizes the position with
# one formula; in `afts3` that is **recipe 2**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 2 (Strategy 2: buy and hold with risk scaling) |
# | Original file | `legacy/afts_original/chapter2.py` (`calculate_standard_deviation_for_risk_targeting`, `calculate_position_series_given_fixed_risk`) |
# | `afts3` modules | `afts3.risk.volatility.fixed_vol`, `afts3.risk.sizing.position_fixed_risk` |
# | Recipe id | `2` |

# %% [markdown]
# ## Why this matters
#
# The single most important decision a trader makes is not *what* to trade but *how
# much*. Sizing by risk is what separates a planned strategy from a gamble; it is also the
# first line of defence against the ruin you saw in notebook 00.4.

# %% [markdown]
# ## Learning objectives
#
# - Explain the **risk target** $\tau$ and what a value like 20% means for your account.
# - Derive, in words and symbols, the number of contracts that delivers a risk target.
# - Estimate an instrument's volatility from recent returns.
# - Compute the position and the leverage it implies, and reproduce recipe 2.
# - Explain why risk targeting does not change the Sharpe ratio, and why a *fixed*
#   volatility estimate still misses the target.
#
# ## Prerequisites
#
# - Notebooks 01.1 (volatility, annualising) and 01.2 (`perc_returns`, notional value).

# %% [markdown]
# ## Intuition first
#
# ### Choose the risk first
#
# Think of the volume knob on a stereo. The song (the market) is what it is; you choose
# how loud it plays in your room (your account). The **risk target**, written $\tau$
# ("tau"), is the volume setting: the yearly volatility you want **your account** to have,
# as a fraction of your capital.
#
# With $\tau = 0.2$ (20%) and \$100,000, a typical year ends roughly \$20,000 above or below
# its average, and worse years happen: about one year in twenty you would expect a swing
# of twice that, \$40,000, and fat tails make bigger swings possible. Twenty percent is
# the value Carver uses in his examples; it is a lot of risk, and one option is to choose
# a lower target. (This is a teaching example, not a recommendation.)
#
# ### Then size the position
#
# The S&P 500 has a yearly volatility $\sigma$ of roughly 20%. If you put exactly your
# capital into it (notional value = capital, no leverage, as in notebook 01.2) your account
# volatility is that 20%. Want 10%? Hold half as much notional. Trading a bond future
# with 8% volatility and want 20%? Hold 2.5 times your capital in notional. In general
#
# $$\text{notional you need} = \text{capital} \times \frac{\tau}{\sigma}$$
#
# and then divide by the notional value of one contract to get a number of contracts.
#
# ### Estimating $\sigma$
#
# Carver's Strategy 2 estimates the instrument's volatility from the **last 30 daily
# returns**, annualised with $\sqrt{256}$, and keeps that one number for the whole
# backtest. Let's compute it.

# %%
import matplotlib.pyplot as plt
import pandas as pd

from afts3.analytics.returns import perc_returns
from afts3.analytics.stats import calculate_stats
from afts3.chapters import run_recipe
from afts3.constants import ROOT_BDAYS_INYEAR
from afts3.data.parquet import ParquetRepository
from afts3.risk.sizing import position_fixed_risk
from afts3.risk.volatility import fixed_vol, percentage_returns

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro").dropna()
adjusted, current = prices["adjusted"], prices["current"]
multiplier = repo.catalogue().get("SP500_micro").multiplier
fx = pd.Series(1.0, index=prices.index)  # USD instrument, USD account

capital = 100_000
risk_target = 0.2  # tau
returns = percentage_returns(adjusted, current)
print(f"last 30 days run from {returns.index[-30].date()} to {returns.index[-1].date()}")

# %% [markdown]
# ## The maths, explained
#
# We want the **dollar risk of the position** to equal the **dollar risk we are willing to
# take**. Both are yearly standard deviations measured in US dollars.
#
# **Step 1: the dollar risk we want.** A fraction $\tau$ of capital $C$:
#
# $$\text{target dollar risk} = C \times \tau$$
#
# **Step 2: the dollar risk of one contract.** One contract's notional value in dollars is
# $M \times p \times x$ (multiplier × current price × FX rate, notebook 00.3). The
# instrument moves by a fraction $\sigma$ of its price in a typical year, so one contract's
# yearly dollar risk is
#
# $$\text{dollar risk of one contract} = M \times p \times x \times \sigma$$
#
# **Step 3: $N$ contracts.** Holding $N$ contracts multiplies every profit and loss, and so
# the risk, by $N$: $N \times M \times p \times x \times \sigma$.
#
# **Step 4: set them equal and solve for $N$:**
#
# $$N \times M \times p \times x \times \sigma = C \times \tau
# \quad\Longrightarrow\quad
# N = \frac{C \times \tau}{M \times p \times x \times \sigma}$$
#
# - $N$: the number of contracts to hold (usually not a whole number; notebook 01.5 deals
#   with rounding).
# - $C$: your capital in US dollars; $\tau$: the risk target (a yearly fraction, e.g. 0.2).
# - $M$: the multiplier; $p$: the current price; $x$: US dollars per unit of the
#   instrument's currency.
# - $\sigma$: the instrument's yearly volatility, as a fraction of its price.
#
# Check the units: top is dollars; bottom is (currency per point) × points × (dollars per
# currency) = dollars per contract. Dollars ÷ dollars-per-contract = contracts.
#
# **What it implies.** The leverage (notional ÷ capital) is
#
# $$L = \frac{N \times M \times p \times x}{C} = \frac{\tau}{\sigma}$$
#
# so the account's return each day is $\tau/\sigma$ times the instrument's percentage
# return. Multiplying every return by the same number $\tau/\sigma$ scales the mean and the
# volatility equally, so **the Sharpe ratio does not change**. Risk targeting does not make
# a strategy better or worse; it sets how loud it plays.
#
# Because $p$ changes every day, $N$ changes every day: as the price rises, each contract
# carries more dollar risk and you hold fewer of them.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the 30-day volatility
#
# Compute $\sigma$: the standard deviation of the **last 30** daily percentage `returns`,
# annualised. Hint: `returns.tail(30)`, `.std()`, `ROOT_BDAYS_INYEAR`.

# %%
sigma = None  # TODO: annualised std of the last 30 daily returns

# %%
_checks.check_close(sigma, fixed_vol(adjusted, current), "sigma")

# %% [markdown]
# ### Exercise 2: the position on the last day
#
# With capital 100,000 and $\tau = 0.2$, how many contracts does the formula give on the
# **last** date of the data? Use your `sigma` (or `fixed_vol(adjusted, current)` if you
# skipped Exercise 1), `multiplier`, the last value of `current` and an FX rate of 1.

# %%
last_position = None  # TODO: capital * tau / (multiplier * last price * fx * sigma)

# %%
_checks.check_close(
    last_position,
    position_fixed_risk(
        capital, risk_target, current, fx, multiplier, fixed_vol(adjusted, current)
    ).iloc[-1],
    "last_position",
)

# %% [markdown]
# ### Exercise 3: the leverage on the last day
#
# What leverage does that position mean? Leverage = notional value held ÷ capital. You can
# compute it from `last_position`, or directly as $\tau / \sigma$; both must agree.

# %%
last_leverage = None  # TODO: last_position * multiplier * last price / capital

# %%
_last_n = position_fixed_risk(
    capital, risk_target, current, fx, multiplier, fixed_vol(adjusted, current)
).iloc[-1]
_checks.check_close(
    last_leverage, _last_n * multiplier * current.iloc[-1] / capital, "last_leverage"
)

# %% [markdown]
# Less than 1: the S&P 500's recent volatility (about 23%) was above the 20% target, so you
# hold a bit less than your capital in notional value.
#
# ### Exercise 4: predict the realised volatility
#
# Recipe 2 uses this one $\sigma$ for the **whole** history since 1982. From the maths
# section, the strategy's daily return is $\tau/\sigma$ times the instrument's percentage
# return. So its realised yearly volatility should be $\tau/\sigma$ times the instrument's
# realised volatility over the whole history. Compute that prediction. Hint: the whole
# history's volatility is `returns.std() * ROOT_BDAYS_INYEAR`.

# %%
predicted_vol = None  # TODO: risk_target / sigma * full-history annualised volatility

# %%
_checks.check_close(
    predicted_vol, run_recipe("2").stats["daily"]["ann_std"], "predicted_vol"
)

# %% [markdown]
# About 16%, not 20%. The last 30 trading days (mid-August to September 2022) were more
# turbulent than the 40-year average, so a position sized on them is too small for most
# of history.

# %% [markdown]
# ## The library way
#
# `fixed_vol` estimates $\sigma$ and `position_fixed_risk` applies the formula on every
# date. `run_recipe("2")` does all of it and also computes the returns (with
# `perc_returns`, capital fixed at 100,000) and statistics.

# %%
ann_vol = fixed_vol(adjusted, current)
position = position_fixed_risk(capital, risk_target, current, fx, multiplier, ann_vol)
strategy2_returns = perc_returns(position, adjusted, fx, multiplier, capital)

result = run_recipe("2")
print("outputs:", list(result.outputs))
print("extra:", result.stats["extra"])
_helpers.show_stats({k: result.stats[k] for k in ["daily", "monthly"]})

# %% [markdown]
# `stats` has three parts: `daily` and `monthly` statistics, and `extra` (the volatility
# estimate `instrument_risk` and the `minimum_capital`, which notebook 01.5 explains).
# Compare the Sharpe ratios with notebook 01.1: the daily and monthly Sharpe ratios are
# exactly those of the plain percentage returns, as the maths promised.
#
# The position falls as the price rises, from over 100 contracts in 1982 (when one contract
# was worth about \$600) to under 5 today:

# %%
ax = result.outputs["position"].plot(logy=True, title="Recipe 2: contracts held")
ax.set_ylabel("contracts (log scale)")
plt.show()

# %% [markdown]
# And here is the problem with a fixed $\sigma$. The realised volatility of the strategy,
# measured over each rolling year, wanders far from the 20% target:

# %%
rolling_vol = result.outputs["perc_return"].rolling(256).std() * ROOT_BDAYS_INYEAR
ax = rolling_vol.plot(label="realised volatility, rolling 1 year")
ax.axhline(risk_target, color="black", linestyle="--", label="target 20%")
ax.set_title("Recipe 2: realised risk vs target")
ax.legend()
plt.show()

# %% [markdown]
# In quiet years (the mid-1990s, 2017) the account ran at 10% volatility or less; in the
# years after the 1987 crash and the 2008 crisis it ran at nearly twice the target. Volatility changes, so the estimate has to
# change too: that is notebook 01.4.

# %% [markdown]
# ## Experiment
#
# - Set `risk_target = 0.1` and rerun from the setup cell. What happens to `position` and
#   to `calculate_stats(strategy2_returns)`: the mean return, the volatility, the Sharpe
#   ratio? (`run_recipe("2")` itself always uses 0.2.)
# - Use the whole history to estimate $\sigma$: `returns.std() * ROOT_BDAYS_INYEAR`. Does
#   the realised volatility get closer to 20% on average? Why is this still cheating?
#   (Hint: in 1982 you could not have known the next 40 years.)
# - Size `US10` (multiplier 1000) the same way. Its volatility is much lower; how much
#   leverage does a 20% target need?
# - Change the lookback: `fixed_vol(adjusted, current, lookback=256)`. How sensitive is
#   the position to the choice?

# %% [markdown]
# ## Pitfalls
#
# - **Mixing up units of $\sigma$.** The formula needs a *yearly* volatility as a
#   *fraction of price*. A daily figure (16 times too small) gives 16 times too many
#   contracts.
# - **Forgetting FX.** For an instrument priced in euros, leave out $x$ and your position is
#   off by the exchange rate.
# - **Look-ahead.** Recipe 2 uses the volatility of the last 30 days of data for all of
#   history; no one in 1982 could have done that. It is fine for a first illustration, not
#   for judging a strategy.
# - **A target is not a limit.** With fat tails, a 20% target can still produce a 30% loss
#   in a single day (as on 19 October 1987).
# - **Fractional contracts.** You cannot hold 4.69 contracts; notebook 01.5 shows the
#   consequences.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Choose a risk target $\tau$ first: the yearly volatility you want for your account.
# - $N = C\tau / (M \, p \, x \, \sigma)$: target dollar risk divided by one contract's dollar
#   risk.
# - The implied leverage is $\tau/\sigma$; scaling returns by it leaves the Sharpe ratio
#   unchanged.
# - Recipe 2 estimates $\sigma$ once, from the last 30 days, so its realised risk drifts far
#   from target.
#
# ## Glossary terms
#
# - **Risk target** ($\tau$): the yearly volatility you aim for, as a fraction of capital.
# - **Risk targeting / volatility targeting**: sizing positions to hit a risk target.
# - **Instrument risk** ($\sigma$): the instrument's yearly volatility as a fraction of its
#   price.
# - **Dollar risk**: a yearly standard deviation measured in money.
# - **Realised volatility**: the volatility actually observed afterwards.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 2 (Strategy 2).
# - Robert Carver, *Leveraged Trading* (2019), on choosing a risk target.
# - Next: notebook 01.4, *Estimating volatility that changes*.
