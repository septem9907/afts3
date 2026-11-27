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
# # 00.4 Honest expectations
#
# ## Where this comes from
#
# Before any strategy, the facts every futures trader has to live with: leverage, how
# volatile a leveraged account is, how accounts get wiped out, what trading costs, and why
# great-looking backtests often fail.
#
# | | |
# |---|---|
# | AFTS chapter | — (themes from the Introduction and Chapters 1–2) |
# | Original file | — |
# | `afts3` modules | `afts3.data.parquet`, `afts3.constants` |
# | Recipe id | — |

# %% [markdown]
# ## Why this matters
#
# A common pattern among traders who lose money is that the idea was not the problem:
# they took far too much risk, paid too much in costs, or believed a backtest that
# was too good to be true.
#
# > **This is not financial advice. Nothing in this book is a recommendation to trade.
# > Paper trade anything you build before risking money**: run it with pretend money on
# > live prices for months, and never risk money you cannot afford to lose.

# %% [markdown]
# ## Learning objectives
#
# - Compute the leverage of a futures position and the volatility of a leveraged account.
# - Convert volatility between yearly and daily figures.
# - Explain, with real data, why too much leverage leads to ruin even when the market
#   rises on average.
# - Estimate the yearly cost of a trading habit.
# - Explain overfitting and why the best backtest out of many is usually flattered.
#
# ## Prerequisites
#
# - Notebook 00.2 (notional value, margin, percentage returns from `adjusted` and
#   `current`).

# %% [markdown]
# ## Intuition first
#
# ### Leverage
#
# **Leverage** is the size of your exposure divided by the money in your account. Suppose
# you have \$10,000 and buy one `SP500_micro` contract with a notional value of about
# \$18,000. Your leverage is 1.8: a 1% move in the index moves your account by 1.8%.
#
# Futures make leverage easy because margin is small (notebook 00.2). Your broker might
# let you hold five or ten contracts on that \$10,000. *Being allowed to* is not the same as
# *it being wise*.
#
# ### Volatility
#
# **Volatility** measures how much returns jump around. We use the **standard deviation**
# of returns: roughly, the size of a typical move away from the average. The S&P 500 has
# historically had a yearly volatility of around 15–20%: in a typical year it ends
# something like 15–20% above or below its average return, and worse years happen.
#
# Leverage multiplies volatility. At leverage 3, an index with 19% volatility gives an
# account with about 57% volatility.
#
# ### Ruin
#
# **Ruin** means losing so much that you cannot continue (in the extreme, the account hits
# zero; with futures it can even go below zero, and you owe your broker money). Two things
# drive it:
#
# 1. **A single terrible day.** At leverage 5, a 20% fall in the index is a 100% loss of
#    your account. On 19 October 1987 the S&P 500 future fell about 29% in one day.
# 2. **Volatility drag.** Losses hurt more than equal gains help: lose 50% and you need
#    +100% to get back. The more volatile the account, the bigger this drag, until more
#    leverage makes you *poorer* on average, not richer.
#
# ### Costs
#
# Each trade costs a **commission** (the broker's fee) and half the **bid-ask spread**
# (the gap between the price you can buy at and the price you can sell at; you pay
# roughly half of it each time). Small per trade, but they add up for frequent traders.
#
# ### Overfitting
#
# **Overfitting** is tuning a strategy so closely to past data that it fits the noise
# (random wiggles that will not repeat) instead of a real pattern. Try enough rules and
# one will look brilliant on the past by luck alone. We will show this with rules that
# are pure coin flips.
#
# Let's load the S&P 500 micro future and compute its daily percentage returns, exactly as
# in notebook 00.2.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.constants import BUSINESS_DAYS_IN_YEAR, ROOT_BDAYS_INYEAR
from afts3.data.parquet import ParquetRepository

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro")
returns = (prices["adjusted"].diff() / prices["current"].shift(1)).dropna()

mean_return = returns.mean() * BUSINESS_DAYS_IN_YEAR  # average yearly return
instrument_vol = returns.std() * ROOT_BDAYS_INYEAR  # yearly volatility
_helpers.show_stats(
    {
        "average yearly return": mean_return,
        "yearly volatility": instrument_vol,
        "worst day": returns.min(),
        "date of worst day": returns.idxmin().strftime("%Y-%m-%d"),
    }
).T

# %% [markdown]
# ## The maths, explained
#
# **Leverage** of a position:
#
# $$L = \frac{n \times p \times M}{C}$$
#
# $n$ contracts, current price $p$, multiplier $M$ (so the top is the notional value) and
# account capital $C$.
#
# **Account return and volatility.** If the instrument returns $r_t$ on day $t$, the
# account returns $L \times r_t$. Scaling every return by $L$ scales their standard
# deviation by $L$:
#
# $$\sigma_{\text{account}} = L \times \sigma_{\text{instrument}}$$
#
# where $\sigma$ ("sigma") is the standard deviation (the volatility).
#
# **Yearly vs daily volatility.** This book assumes 256 trading days a year. If daily
# returns are independent, variance (volatility squared) adds up over days, so
#
# $$\sigma_{\text{year}} = \sigma_{\text{day}} \times \sqrt{256} = 16 \times
#   \sigma_{\text{day}}$$
#
# A 16% yearly volatility is a 1% typical daily move.
#
# **Volatility drag.** If an account has average yearly return $L\mu$ and volatility
# $L\sigma$ ($\mu$, "mu", is the instrument's average yearly return), its long-run
# **compound growth rate** is approximately
#
# $$g(L) \approx L\mu - \tfrac{1}{2} L^2 \sigma^2$$
#
# The first term grows in proportion to leverage, but the second (the drag) grows with
# leverage *squared*. So growth rises, peaks at $L^* = \mu / \sigma^2$, then falls, and
# becomes negative beyond $L = 2\mu/\sigma^2$. ($L^*$ is known as the **Kelly**
# leverage.) Caution: $\mu$ and $\sigma$ here are estimated from history *with hindsight*.
# The future $\mu$ is unknown and could be much lower, which is why careful traders use
# far less than $L^*$.

# %%
kelly = mean_return / instrument_vol**2
print(f"hindsight Kelly leverage L* = {kelly:.1f}, zero growth at L = {2 * kelly:.1f}")

# %% [markdown]
# Now the real history, at different leverages. We start each account at 1 and compound
# the daily account returns $L \times r_t$. If one day's loss is 100% or more, the account
# is wiped out and stays at zero.

# %%
def leveraged_account(leverage: float) -> pd.Series:
    """Account value (starting at 1) holding a constant leverage, floored at zero."""
    growth = (1 + leverage * returns).clip(lower=0)
    return growth.cumprod()


accounts = pd.DataFrame({f"L={lev}": leveraged_account(lev) for lev in [1, 2, 3, 5]})
summary = {}
for name, account in accounts.items():
    summary[name] = {
        "yearly volatility": account.pct_change().std() * ROOT_BDAYS_INYEAR,
        "final value": account.iloc[-1],
        "worst drawdown": (account / account.cummax() - 1).min(),
    }
_helpers.show_stats(summary)

# %% [markdown]
# The **drawdown** is how far the account is below its previous peak; the worst drawdown
# is the deepest hole you would have had to sit through. Notice:
#
# - Even without leverage (L=1) the account once fell more than 60% from its peak
#   (2007–2009).
# - Leverage 2 ended highest, but fell more than 90% from a peak along the way. Almost no
#   one keeps trading through that.
# - Leverage 3 ended *lower* than leverage 2 despite taking 50% more risk: that is
#   volatility drag at work.
# - Leverage 5 was wiped out on 19 October 1987 and never came back.

# %%
ax = accounts.replace(0, np.nan).plot(logy=True, title="SP500_micro at constant leverage")
ax.set_ylabel("account value (log scale, start = 1)")
plt.show()

# %% [markdown]
# (These accounts ignore costs and interest, rebalance to the exact leverage every day,
# and use one lucky market: US stocks rose a lot over this period. Real results would be
# worse.)
#
# ### Overfitting in one experiment
#
# We generate 1,000 days of purely random "market" returns, and 200 "strategies" that are
# each a random coin flip every day: long or short. None has any skill. We measure each on
# the first 500 days (**in sample**, the data you design on) and on the last 500 days
# (**out of sample**, data the strategy has not seen). Performance is measured by the
# **Sharpe ratio**: average yearly return divided by yearly volatility (higher is better;
# Part I covers it properly).

# %%
rng = np.random.default_rng(seed=42)
market = rng.normal(loc=0.0, scale=0.01, size=1000)
positions = rng.choice([-1.0, 1.0], size=(200, 1000))
strategy_returns = positions * market


def sharpe(daily_returns: np.ndarray) -> np.ndarray:
    """Yearly Sharpe ratio of each row of daily returns."""
    mean = daily_returns.mean(axis=-1)
    return mean / daily_returns.std(axis=-1) * ROOT_BDAYS_INYEAR


in_sample = sharpe(strategy_returns[:, :500])
out_sample = sharpe(strategy_returns[:, 500:])
best = in_sample.argmax()
print(f"best strategy in sample:   Sharpe {in_sample[best]:.2f}")
print(f"same strategy out of sample: Sharpe {out_sample[best]:.2f}")
print(f"average over all strategies out of sample: {out_sample.mean():.2f}")

# %% [markdown]
# Picking the best of 200 coin flips produced an impressive-looking in-sample Sharpe
# ratio, and close to nothing out of sample (run it with other seeds: out of sample it is
# just as likely to be negative). Every time you tweak a rule and keep the version that backtests
# best, you are doing a gentler version of this. The book fights it with simple rules,
# few parameters, and parameters fixed *before* looking at results.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the volatility of a leveraged account
#
# Using `instrument_vol` from above, what is the yearly volatility of an account that
# holds the S&P 500 micro future at a constant leverage of 3? Give it as a decimal
# (0.25 means 25%).

# %%
account_vol = None  # TODO: leverage times instrument_vol

# %%
# Reference: measure it directly from the leveraged daily returns.
_checks.check_close(account_vol, (3 * returns).std() * ROOT_BDAYS_INYEAR, "account_vol")

# %% [markdown]
# ### Exercise 2: from yearly to daily
#
# An account targets a yearly volatility of 20% (0.20). Using the 256-trading-day year,
# what is its typical **daily** volatility?

# %%
daily_vol = None  # TODO: yearly volatility divided by the square root of 256

# %%
_checks.check_close(daily_vol, np.sqrt(0.20**2 / BUSINESS_DAYS_IN_YEAR), "daily_vol")

# %% [markdown]
# ### Exercise 3: the cost of a habit
#
# You have \$10,000 and, 52 times a year, buy one `SP500_micro` contract and sell it
# again later (a **round trip**: two trades). The catalogue's `cost_per_contract` is the
# estimated cost of **one** trade of one contract (commission plus half the spread), in
# US dollars. What fraction of your account do you pay in costs per year? (0.01 means 1%.)

# %%
sp500 = repo.catalogue().get("SP500_micro")
capital = 10_000
print("cost per contract per trade:", sp500.cost_per_contract, sp500.currency)

# %%
yearly_cost_fraction = None  # TODO: trades per year * cost per trade / capital

# %%
_checks.check_close(
    yearly_cost_fraction, 52 * 2 * sp500.cost_per_contract / capital, "yearly_cost_fraction"
)

# %% [markdown]
# That looks small. But compare it with the returns you might hope for: if a strategy's
# edge is only a few percent a year (and it may be less, or nothing), 1% a year is a large
# slice of it. Trade every day instead of every week and the cost is about five times
# larger.
# Part III measures costs properly, as a fraction of risk.

# %% [markdown]
# ## The library way
#
# `afts3.constants` holds the conventions used throughout the book, so every notebook
# annualises the same way:

# %%
import afts3.constants as constants

print("trading days per year:", constants.BUSINESS_DAYS_IN_YEAR)
print("square root of that:  ", constants.ROOT_BDAYS_INYEAR)

# %% [markdown]
# From Part I on, the package provides functions for returns, volatility and performance
# statistics; this notebook only needs the repository, the catalogue and these constants.

# %% [markdown]
# ## Experiment
#
# - Add leverage 1.5 and 4 to the `accounts` table. Where does final value peak? Is it
#   near the hindsight Kelly leverage?
# - Start the history in 1990: add the line `returns = returns.loc["1990-01-01":]`
#   straight after `returns` is created (before `mean_return`), then re-run from that
#   cell down. Which leverage wins now? What happens to the hindsight Kelly leverage?
# - Change `seed=42` in the overfitting experiment, or the number of strategies from 200 to
#   2,000. What happens to the best in-sample Sharpe ratio? To its out-of-sample one?
# - In Exercise 3, how many round trips a year would cost 5% of the account?

# %% [markdown]
# ## Pitfalls
#
# - **Sizing by margin.** "My broker lets me hold 10 contracts" says nothing about whether
#   you should. Size by risk (Part I shows how).
# - **Trusting an average.** A positive average return does not protect a highly leveraged
#   account: one bad day or volatility drag can still ruin it.
# - **Hindsight.** Numbers like the Kelly leverage above use the whole history, which you
#   would not have known at the start.
# - **Ignoring costs** in a backtest, or assuming you trade at the exact closing price.
# - **Keeping the best of many backtests** and expecting the same performance live.
# - **Skipping paper trading.** Bugs, data errors and your own reactions to losses only
#   show up when you run a strategy forward.

# %% [markdown]
# ## Recap
#
# - Leverage = notional / capital. Account volatility = leverage × instrument volatility.
# - Yearly volatility ≈ 16 × daily volatility (256 trading days).
# - Too much leverage ruins accounts, through single crashes and through volatility drag:
#   compound growth $\approx L\mu - \tfrac{1}{2}L^2\sigma^2$ peaks and then falls.
# - Costs per trade are small but add up with frequent trading.
# - The best of many backtests is flattered by luck (overfitting).
# - **This is not financial advice. Paper trade anything you build before risking money.**
#
# ## Glossary terms
#
# - **Leverage**: exposure divided by capital.
# - **Volatility / standard deviation** ($\sigma$): typical size of moves.
# - **Ruin**: losing so much you cannot continue.
# - **Volatility drag**: the gap between average return and compound growth.
# - **Kelly leverage**: leverage that maximises long-run compound growth if $\mu$ and
#   $\sigma$ were known.
# - **Drawdown**: fall from the previous peak.
# - **Commission, bid-ask spread, round trip**.
# - **Overfitting; in sample / out of sample**.
# - **Sharpe ratio**: average return divided by volatility.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapters 1–2 (risk and
#   position sizing).
# - Robert Carver, *Leveraged Trading* (2019): a gentler introduction to leverage for
#   retail traders.
# - Next: Part I, *Measuring returns and risk*.
