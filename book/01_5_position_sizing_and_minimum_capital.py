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
# # 01.5 Position sizing, minimum capital and turnover
#
# ## Where this comes from
#
# Two practical questions from AFTS chapters 2 and 3: how much money do you need before
# risk targeting works with real, whole contracts (**minimum capital**), and how much
# trading does it cause (**turnover**)? Carver's `chapter2.py` and `chapter3.py` print
# both for the S&P 500; `afts3` reports them in the `extra` statistics of recipes 2 and 3.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 2 (minimum capital), Chapter 3 (turnover) |
# | Original file | `legacy/afts_original/chapter2.py` (`calculate_minimum_capital`), `legacy/afts_original/chapter3.py` (`calculate_turnover`), `legacy/afts_original/chapter4.py` (`minimum_capital_for_sub_strategy`) |
# | `afts3` modules | `afts3.risk.sizing` (`minimum_capital`, `position_variable_risk`, `average_position`), `afts3.risk.turnover.annual_turnover` |
# | Recipe id | `2`, `3` |
#
# > **A crash in the original.** Carver's `chapter3.py` stops with a `NameError` before it
# > prints the minimum capital: it uses a variable, `instrument_risk_ann_perc`, that is
# > never defined (BUG-009 in `docs/bug-log.md`). The `afts3` recipe 3 does what was
# > intended and uses the latest volatility estimate.

# %% [markdown]
# ## Why this matters
#
# The formulas so far happily say "hold 5.49 contracts". Your broker will not sell you 0.49
# of a contract, and for a small account the honest answer to "how many contracts?" may be
# "fewer than one". Knowing your minimum capital before you start saves you from running
# a strategy that cannot work at your account size.

# %% [markdown]
# ## Learning objectives
#
# - Measure how much rounding to whole contracts distorts your risk, and why it matters
#   more for small positions.
# - Derive the minimum capital from the position formula and Carver's four-contract rule.
# - Compute the minimum capital for `SP500_micro` and `US10`, and judge what it means for
#   a retail account.
# - Compute annual turnover and explain what it measures.
#
# ## Prerequisites
#
# - Notebooks 01.3 (position sizing) and 01.4 (the blended volatility, recipe 3).

# %% [markdown]
# ## Intuition first
#
# ### Rounding hurts small positions most
#
# Suppose the formula says 5.49 contracts and you hold 5. Your risk is about 9% below
# target: annoying, not dramatic. Now suppose it says 1.48 and you hold 1: your risk is a
# third below target. Or it says 0.6 and you hold 1: you are two-thirds *over* target. The
# same half-contract rounding is a small error on a big position and a huge error on a
# small one.
#
# It gets worse when volatility moves. If volatility doubles, risk targeting halves your
# position. Four contracts become two: fine. One contract becomes "half a contract",
# which you cannot hold: you either keep one (twice your target risk) or sell it (no
# position at all). With too few contracts, you cannot really target risk.
#
# ### Minimum capital
#
# So Carver asks for enough capital that the position formula gives **at least four
# contracts**. Working backwards from the formula gives the capital that buys you that
# four-contract cushion.
#
# ### Turnover
#
# Even "buy and hold" with risk targeting trades: every day the price and the volatility
# estimate change, so the ideal number of contracts changes. **Turnover** counts how much:
# how many times a year you trade the equivalent of your whole average position. Every
# trade costs money (notebook 00.4), so turnover tells you how expensive a strategy is to
# run. Part III builds costs on top of it.
#
# Let's set up recipe 3's ingredients.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.risk.sizing import minimum_capital, position_variable_risk
from afts3.risk.turnover import annual_turnover
from afts3.risk.volatility import blended_vol
from afts3.timeseries import align_to_index

repo = ParquetRepository()
catalogue = repo.catalogue()
capital = 100_000
risk_target = 0.2

sp = repo.daily_prices("SP500_micro").dropna()
sp_multiplier = catalogue.get("SP500_micro").multiplier
sp_fx = pd.Series(1.0, index=sp.index)
sp_vol = blended_vol(sp["adjusted"], sp["current"])
sp_position = position_variable_risk(capital, risk_target, sp_fx, sp_multiplier, sp_vol)
print(f"ideal position on {sp.index[-1].date()}: {sp_position.iloc[-1]:.2f} contracts")

# %% [markdown]
# ## The maths, explained
#
# ### The rounding error
#
# If the ideal position is $N$ and you hold the nearest whole number, you are off by at
# most half a contract. Since risk is proportional to the number of contracts, the
# **relative** error in your risk is at most
#
# $$\frac{0.5}{N}$$
#
# | Ideal position $N$ | Worst-case risk error |
# |---|---|
# | 1 | 50% |
# | 2 | 25% |
# | 4 | 12.5% |
# | 10 | 5% |
#
# Four contracts keep the worst-case rounding error to one-eighth of the target, and
# leave room to halve the position (if volatility doubles) and still hold two. Four is
# Carver's rule of thumb rather than a law of nature; later parts (forecasts that scale
# positions up and down) give more reasons to want headroom.
#
# ### Minimum capital
#
# Start from the position formula of notebook 01.3 and require $N = 4$:
#
# $$4 = \frac{C \times \tau}{M \times p \times x \times \sigma}$$
#
# Multiply both sides by $M p x \sigma$ and divide by $\tau$:
#
# $$C_{\min} = \frac{4 \times M \times p \times x \times \sigma}{\tau}$$
#
# - $C_{\min}$: the minimum capital, in US dollars.
# - $4$: the number of contracts you want at least; $M, p, x$: multiplier, current price,
#   FX rate; $\sigma$: the instrument's yearly volatility; $\tau$: your risk target.
#
# Read it as: four contracts' worth of dollar risk ($4 M p x \sigma$), divided by the
# fraction of your capital you are willing to risk ($\tau$). Example: multiplier 5, price
# 4,000, FX 1, $\sigma = 0.16$, $\tau = 0.2$:
#
# $$C_{\min} = \frac{4 \times 5 \times 4{,}000 \times 1 \times 0.16}{0.2} = 64{,}000$$
#
# Two consequences:
#
# - **A lower risk target needs *more* capital**, not less: $\tau$ is in the denominator.
#   Halving $\tau$ to 10% doubles the minimum capital, because each contract is now a
#   bigger share of the risk you allow.
# - **In a portfolio** (notebook 02.1) an instrument gets only a share of the capital, its
#   **weight** $w$, boosted by a diversification multiplier, the **IDM**. The formula
#   becomes $C_{\min} = 4 M p x \sigma / (\tau \times \text{IDM} \times w)$; `afts3`'s
#   `minimum_capital` has `idm` and `weight` arguments that default to 1.
#
# ### Turnover
#
# $$T = 256 \times \text{average over days of } \frac{|N_t - N_{t-1}|}{\tilde N_{t-1}}$$
#
# - $|N_t - N_{t-1}|$: the size of the trade on day $t$ (contracts bought or sold, sign
#   ignored).
# - $\tilde N_{t-1}$: the **average position**, the yardstick a trade is measured against.
#   For a single instrument with no forecasts (as here) it is simply the position itself.
# - $256 \times$ the average daily fraction gives a yearly figure: $T = 6$ means you trade
#   the equivalent of your whole position about six times a year.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the risk you actually get after rounding
#
# Round `sp_position.iloc[-1]` to the nearest whole number of contracts. What yearly risk,
# as a fraction of capital, does the **rounded** position give? Use the formula of notebook
# 01.3 backwards: risk = $N \times M \times p \times x \times \sigma / C$, with the last
# current price and the last value of `sp_vol.values`.

# %%
rounded_risk = None  # TODO: round(N) * multiplier * price * 1.0 * sigma / capital

# %%
_n = position_variable_risk(capital, risk_target, sp_fx, sp_multiplier, sp_vol).iloc[-1]
_checks.check_close(
    rounded_risk,
    np.round(_n) * sp_multiplier * sp["current"].iloc[-1] * sp_vol.values.iloc[-1]
    / capital,
    "rounded_risk",
)

# %% [markdown]
# ### Exercise 2: minimum capital for `SP500_micro`
#
# Use the formula with four contracts, $\tau = 0.2$, the last current price, an FX rate
# of 1 and the **latest** blended volatility, `sp_vol.values.iloc[-1]`.

# %%
sp_min_capital = None  # TODO: 4 * multiplier * price * fx * sigma / tau

# %%
_checks.check_close(
    sp_min_capital,
    minimum_capital(
        sp_multiplier, sp["current"].iloc[-1], 1.0, sp_vol.values.iloc[-1], risk_target
    ),
    "sp_min_capital",
)

# %% [markdown]
# ### Exercise 3: minimum capital for `US10`
#
# Now the 10-year US Treasury note future. Load its prices with
# `repo.daily_prices("US10").dropna()`, look up its multiplier in the catalogue (it is
# 1000), estimate its blended volatility, and compute the minimum capital as in
# Exercise 2. It is priced in US dollars, so the FX rate is 1.

# %%
us10_min_capital = None  # TODO: same formula for US10

# %%
_us10 = repo.daily_prices("US10").dropna()
_checks.check_close(
    us10_min_capital,
    minimum_capital(
        catalogue.get("US10").multiplier,
        _us10["current"].iloc[-1],
        1.0,
        blended_vol(_us10["adjusted"], _us10["current"]).values.iloc[-1],
        risk_target,
    ),
    "us10_min_capital",
)

# %% [markdown]
# The bond needs far more capital even though it is much *less* volatile (about 8% a year
# against the S&P 500's 20%): one contract is worth about \$112,000 of notional, against
# about \$18,000 for the micro S&P 500. What drives minimum capital is the dollar risk of
# **one contract**, $M p x \sigma$, not the instrument's volatility alone.
#
# ### Exercise 4: turnover of recipe 3
#
# Compute the annual turnover of `sp_position`, using the position itself as the average
# position: the absolute daily change, divided by **yesterday's** position, averaged over
# all days, times 256. Hint: `.diff()`, `.abs()`, `.shift(1)`, `.mean()`.

# %%
sp_turnover = None  # TODO: 256 * mean of |daily change| / yesterday's position

# %%
_checks.check_close(
    sp_turnover, run_recipe("3").stats["extra"]["turnover"], "sp_turnover"
)

# %% [markdown]
# About 5.7: just keeping the risk on target means trading the whole position over five
# times a year, without a single opinion about where the market is going.

# %% [markdown]
# ## The library way
#
# `minimum_capital(multiplier, price, fx, ann_vol, risk_target, idm=1, weight=1,
# contracts=4)` and `annual_turnover(position, average_position)` do the two calculations;
# recipes 2 and 3 report them under `stats["extra"]`. (`average_position` in
# `afts3.risk.sizing` computes the average position of an instrument inside a portfolio,
# used from notebook 02.1 on.)

# %%
_helpers.show_stats(
    {
        "recipe 2": run_recipe("2").stats["extra"],
        "recipe 3": run_recipe("3").stats["extra"],
    }
)

# %% [markdown]
# Recipe 2 uses the fixed 30-day volatility (`instrument_risk`), recipe 3 the latest
# blended estimate, so their minimum capitals differ. From a terminal,
# `uv run afts3 chapter 3` prints the same figures.
#
# Here is the minimum capital of every instrument with stored prices. Instruments priced
# in another currency need the FX rate: `align_to_index` gives each price date the latest
# known rate (notebook 00.3).

# %%
rows = {}
for code in ["SP500_micro", "US2", "US5", "US10", "EUROSTX", "GAS_US", "VIX_C1"]:
    instrument = catalogue.get(code)
    prices = repo.daily_prices(code).dropna()
    fx_rate = align_to_index(repo.fx_rate(instrument.currency), prices.index).iloc[-1]
    sigma = blended_vol(prices["adjusted"], prices["current"]).values.iloc[-1]
    price = prices["current"].iloc[-1]
    rows[code] = {
        "multiplier": instrument.multiplier,
        "notional (USD)": instrument.multiplier * price * fx_rate,
        "vol": sigma,
        "min capital (USD)": minimum_capital(
            instrument.multiplier, price, fx_rate, sigma, risk_target
        ),
    }
_helpers.show_stats(rows).sort_values("min capital (USD)")

# %% [markdown]
# ### What this means for a small account
#
# Even the smallest figure in that table is around \$73,000, and these are for **one**
# instrument; a diversified portfolio (Part II, notebooks 02.1 and 02.4) needs more. Some
# honest observations:
#
# - **Micro contracts help a lot.** `SP500_micro` has a multiplier of 5. The E-mini S&P
#   500 future has a multiplier of 50, so its minimum capital is ten times larger, around
#   \$730,000. Micro contracts are what make risk targeting even thinkable for many retail
#   accounts.
# - **Not every market has one.** There is no micro version of the 10-year Treasury note
#   future in this data. Exchanges have launched smaller contracts in some markets, but
#   some have a different design (for example, micro Treasury *yield* futures are quoted
#   in yield rather than price), so read the contract specification carefully before
#   treating one as a substitute.
# - **Lowering $\tau$ does not help**; it raises the minimum capital.
# - **Holding fewer than four contracts is possible** but, as Exercise 1 and the table in
#   the maths section show, your actual risk will often be far from your target, and with
#   one contract you cannot scale with volatility at all.
# - **Minimum capital moves.** It rises when prices or volatility rise; recompute it
#   before you rely on it.
# - If your account is below the minimum, one option is to keep paper trading until it
#   is not. This is not financial advice.

# %% [markdown]
# ## Experiment
#
# - Recompute the table with `risk_target = 0.1`. By how much does every minimum capital
#   change?
# - Plot `sp_position.round()` against `sp_position` for 2022. How often does the rounded
#   position change?
# - Compute the turnover of recipe 2 with
#   `annual_turnover(run_recipe("2").outputs["position"], run_recipe("2").outputs["position"])`.
#   Why is it lower than recipe 3's? (Hint: what changes the position in each recipe?)
# - Try `minimum_capital(..., contracts=2)`. How much capital does relaxing the rule save,
#   and what worst-case rounding error do you accept in exchange?
# - Re-run Exercise 4 with `blended_vol(..., span=64)`. Does a slower volatility estimate
#   trade less?

# %% [markdown]
# ## Pitfalls
#
# - **Assuming fractional contracts.** Backtests in this part hold 5.49 contracts; real
#   accounts cannot.
# - **Confusing low volatility with low capital needs.** `US10` is calm but each contract
#   is large; minimum capital depends on one contract's dollar risk.
# - **Thinking a lower risk target fits a smaller account.** It is the opposite.
# - **Computing minimum capital once and forgetting it.** It changes with price and
#   volatility.
# - **Ignoring turnover.** Every unit of turnover is paid for in commissions and spreads
#   (Part III).
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Rounding to whole contracts changes your risk by up to $0.5/N$; small positions suffer
#   most.
# - Carver's rule: have enough capital for at least four contracts,
#   $C_{\min} = 4 M p x \sigma / \tau$ (divide also by IDM × weight in a portfolio).
# - `SP500_micro` needs around \$73,000 at $\tau = 20\%$ today; `US10` around \$187,000.
#   Micro contracts make a big difference for small accounts.
# - Turnover = 256 × average |daily trade| ÷ average position; recipe 3 turns over about
#   5.7 times a year just from risk targeting.
#
# ## Glossary terms
#
# - **Minimum capital**: the capital needed to hold at least four contracts at your risk
#   target.
# - **Rounding error**: the gap between the ideal and the whole-number position.
# - **Turnover**: how many times a year you trade your average position.
# - **Average position**: the position you would hold on average, used to measure trades.
# - **Micro contract**: a smaller version of a futures contract (e.g. multiplier 5 instead
#   of 50).
# - **Instrument weight** and **IDM** (instrument diversification multiplier): portfolio
#   ideas met properly in notebook 02.1.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapters 2 and 3.
# - `docs/bug-log.md`, entry BUG-009.
# - Next: Part II, *Building a portfolio*, starting with notebook 02.1, *Multiple
#   instruments, FX and the IDM*.
