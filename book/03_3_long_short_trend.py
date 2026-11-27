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
# # 03.3 Long and short trend
#
# ## Where this comes from
#
# Strategy 6 of AFTS: instead of stepping aside when the trend turns down, **bet on the
# fall** by going short. Carver's `chapter6.py` flips the sign of the position whenever
# the EWMAC 16/64 is negative. In `afts3` this is `trend_filter_position(...,
# long_short=True)` and the strategy is **recipe 6**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 6 (Strategy 6: slow trend following, long and short) |
# | Original file | `legacy/afts_original/chapter6.py` (`calculate_position_with_symmetric_trend_filter_applied`, `long_only_returns`) |
# | `afts3` modules | `afts3.forecasts.rules.trend.trend_filter_position`, `afts3.backtest.engine.run_backtest` |
# | Recipe id | `6` |

# %% [markdown]
# ## Why this matters
#
# A long-only strategy only makes money when markets rise. Being able to profit from
# falling prices too can give returns that do not depend on the market going up, which
# makes the strategy a better complement to things you already own.

# %% [markdown]
# ## Learning objectives
#
# - Explain how **going short** a future works and why it is as easy as going long.
# - Build the **long/short trend filter** position and match `trend_filter_position`.
# - Show that long/short = 2 × long-only − buy and hold, and use it to understand the
#   results.
# - Compare recipes 4, 5 and 6 on return, risk, skew, turnover and costs.
# - Measure how much a strategy moves with the market (**beta**) and what it earns on top
#   (**alpha**).
#
# ## Prerequisites
#
# - Notebook 03.1 (EWMAC and the long-only filter) and 03.2 (costs).
# - Notebook 00.2 (long and short positions, margin).

# %% [markdown]
# ## Intuition first
#
# ### Shorting a future
#
# To be **short** is to hold a negative position: you gain when the price falls and lose
# when it rises. With shares, going short means borrowing shares to sell, paying a fee and
# risking a recall. Futures are different: a futures contract is an agreement between a
# buyer and a seller, and there are always exactly as many short contracts as long ones.
# **Selling a future you do not own is just opening a short position**: no borrowing, the
# same margin (deposit) as a long position, and the gains and losses are the mirror image
# of a long one.
#
# ### The long/short filter
#
# - Trend up (EWMAC ≥ 0): hold the average position $+A_t$, as before.
# - Trend down (EWMAC < 0): hold $-A_t$, a short of the same size.
#
# You are always in the market, with the same amount of risk, betting the trend continues.
#
# ### A handy identity
#
# On up-trend days long/short and long-only both hold $+A$, and buy and hold holds $+A$.
# On down-trend days long/short holds $-A$, long-only holds $0$ and buy and hold $+A$.
# In both cases
#
# $$\text{long/short} = 2 \times \text{long-only} - \text{buy and hold}$$
#
# Since P&L is position × price change, the same holds for returns before costs. So
# long/short beats long-only exactly when long-only beats buy and hold, that is when the
# market actually *fell* (on average) during the bearish periods. In notebook 03.1 we saw
# that for the S&P 500 it did not.

# %% [markdown]
# ## The maths, explained
#
# Write $\operatorname{sign}(x)$ for $+1$ when $x \ge 0$ and $-1$ when $x < 0$. The
# long/short position is
#
# $$N_t = \operatorname{sign}(\text{EWMAC}_t) \times A_t$$
#
# (days where the EWMAC is still `NaN` keep $+A_t$, as in 03.1).
#
# **Turnover.** Every flip from $+A$ to $-A$ is a trade of $2A$, twice the size of a
# long-only flip ($A$ to $0$). With the same number of flips, long/short trades roughly
# twice as much, so (notebook 03.2) it pays roughly twice the cost.
#
# **Beta and alpha.** To see how much a strategy just follows the market, regress its
# daily returns $r_t$ on buy-and-hold returns $b_t$ (fit the best straight line):
#
# $$r_t = \alpha + \beta\, b_t + \varepsilon_t$$
#
# - $\beta$ (**beta**): how much the strategy moves when buy and hold moves 1%. The
#   least-squares estimate is $\beta = \operatorname{cov}(r, b) / \operatorname{var}(b)$,
#   where $\operatorname{cov}$ is the **covariance** (the average product of the two
#   series' deviations from their means) and $\operatorname{var}(b)$ the variance of $b$.
# - $\alpha$ (**alpha**): the average daily return left over after removing the part
#   explained by buy and hold, $\alpha = \bar r - \beta \bar b$ (bars are averages).
#   Multiply by 256 to annualise.
# - $\varepsilon_t$: everything else (noise).
#
# Carver's `chapter6.py` prints exactly these two numbers, comparing the strategy with
# buy and hold **after costs** (`long_only_returns`, which despite its name holds the
# average position all the time).

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the long/short position
#
# Build `my_long_short` from the average position `average`: the same as `average` where
# the EWMAC is not negative, and `-average` where it is negative. Hint:
# `average.where(condition, -average)`.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import linregress

from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.trend import ewmac, trend_filter_position
from afts3.risk.turnover import annual_turnover

repo = ParquetRepository()
adjusted = repo.daily_prices("SP500_micro")["adjusted"]
result4, result5, result6 = run_recipe("4"), run_recipe("5"), run_recipe("6")
average = result6.outputs["average_position__sp500"].reindex(adjusted.index)
trend = ewmac(adjusted)

# %%
my_long_short = None  # TODO: +average when trend >= 0 (or NaN), -average when trend < 0

# %%
_checks.check_close(
    my_long_short,
    trend_filter_position(adjusted, average, long_short=True),
    "my_long_short",
)

# %% [markdown]
# ### Exercise 2: days short
#
# On how many days does recipe 6 hold a **short** position in `SP500_micro`? Use the
# position from the library (`trend_filter_position(adjusted, average, long_short=True)`)
# or your own.

# %%
days_short = None  # TODO: number of days with a negative position

# %%
_checks.check_close(
    days_short,
    int((result6.outputs["position__sp500"] < 0).sum()),
    "days_short",
)

# %% [markdown]
# ### Exercise 3: checking the identity
#
# Using the **gross** (before costs) returns below, check that the long/short returns
# equal 2 × long-only − buy and hold for `SP500_micro`, day by day. Set `identity_holds`
# to `True` or `False` based on the largest absolute difference you find (anything below
# $10^{-12}$ counts as equal).

# %%
def gross_returns(config_name: str) -> pd.Series:
    """Gross daily SP500_micro returns of a recipe config."""
    config = load_config(CONFIG_DIR / config_name)
    result = run_backtest(config.with_updates(costs_enabled=False), repo)
    return result.instrument_returns["SP500_micro"].reindex(adjusted.index)


gross_bh = gross_returns("ch04_portfolio_buy_and_hold.yaml")
gross_lo = gross_returns("ch05_trend_filter_long_only.yaml")
gross_ls = gross_returns("ch06_trend_filter_long_short.yaml")

# %%
identity_holds = None  # TODO: compare gross_ls with 2 * gross_lo - gross_bh

# %%
_checks.check_true(
    identity_holds,
    "identity_holds",
    "compute (gross_ls - (2 * gross_lo - gross_bh)).abs().max() and compare with 1e-12",
)

# %% [markdown]
# ### Exercise 4: beta of long/short
#
# `bh_net` below is buy and hold for the two-instrument portfolio **after costs** (recipe
# 4's config with costs switched on), lined up with recipe 6's portfolio returns
# `ls_net`. Compute recipe 6's beta: the covariance of the two divided by the variance of
# `bh_net`. Hint: `np.cov(ls_net, bh_net)` returns a 2 × 2 matrix whose `[0, 1]` entry is
# the covariance and `[1, 1]` entry the variance of `bh_net`.

# %%
config4 = load_config(CONFIG_DIR / "ch04_portfolio_buy_and_hold.yaml")
bh_portfolio = run_backtest(config4.with_updates(costs_enabled=True), repo)
both = pd.concat(
    {"ls": result6.outputs["perc_return_agg"], "bh": bh_portfolio.portfolio_returns},
    axis=1,
    sort=True,
).dropna()
ls_net, bh_net = both["ls"], both["bh"]

# %%
beta_long_short = None  # TODO: cov(ls_net, bh_net) / var(bh_net)

# %%
_checks.check_close(
    beta_long_short, linregress(bh_net, ls_net).slope, "beta_long_short"
)

# %% [markdown]
# ## The library way
#
# Recipe 6 (`examples/configs/ch06_trend_filter_long_short.yaml`) is recipe 5 with
# `forecast_mode: trend_filter_long_short`. Compare the three slow strategies on the
# two-instrument portfolio:

# %%
_helpers.show_stats(
    {
        "buy and hold (recipe 4, no costs)": result4.stats["aggregate"],
        "long only (recipe 5)": result5.stats["aggregate"],
        "long/short (recipe 6)": result6.stats["aggregate"],
    }
)

# %%
cumulative = pd.DataFrame(
    {
        "buy and hold (recipe 4)": result4.outputs["perc_return_agg"],
        "long only (recipe 5)": result5.outputs["perc_return_agg"],
        "long/short (recipe 6)": result6.outputs["perc_return_agg"],
    }
).cumsum()
ax = cumulative.plot(title="Cumulative (summed) returns, SP500_micro + US10")
ax.set_ylabel("sum of daily returns")
plt.show()

# %% [markdown]
# Honest reading of the table, for these two markets over 1982–2022:
#
# - Long/short has the **lowest** Sharpe ratio (about 0.46 against 0.78 for long-only)
#   and much deeper drawdowns than long-only. Both markets rose over the period, so the
#   short positions lost money on average. By the identity above, long/short trails
#   long-only by the same amount that long-only trails buy and hold (before costs):
#   stepping aside cost about 3% a year, and going short cost about 3% a year more.
# - Its **skew** is about zero instead of negative: being short during sell-offs turns
#   some crashes into gains.
#
# How much of each strategy is just "the market"? Beta and alpha against buy and hold
# after costs, as Carver's `chapter6.py` prints them:

# %%
rows = {}
for name, result in [
    ("long only (recipe 5)", result5),
    ("long/short (recipe 6)", result6),
]:
    pair = pd.concat(
        {"r": result.outputs["perc_return_agg"], "b": bh_portfolio.portfolio_returns},
        axis=1,
        sort=True,
    ).dropna()
    fit = linregress(pair["b"], pair["r"])
    rows[name] = {
        "beta": fit.slope,
        "alpha (per year)": fit.intercept * 256,
        "correlation": pair.corr().iloc[0, 1],
    }
_helpers.show_stats(rows)

# %% [markdown]
# Long-only has a beta of about 0.6: it is largely a reduced-risk version of buy and hold.
# Long/short has a beta of about 0.2 and a correlation with buy and hold below 0.2, with a
# positive alpha. So although it earned less on its own, it is a quite **different**
# return stream, which is what makes it interesting to combine with other holdings (Part
# IV). Treat the alpha with suspicion: it is estimated from one history of two
# instruments.
#
# And the cost of being always in the market, measured as in 03.2:

# %%
avg_sp = result5.backtest.average_positions["SP500_micro"].dropna()
_helpers.show_stats(
    {
        "long only (recipe 5)": {
            "turnover SP500_micro": annual_turnover(
                result5.backtest.traded_positions["SP500_micro"].dropna(), avg_sp
            )
        },
        "long/short (recipe 6)": {
            "turnover SP500_micro": annual_turnover(
                result6.backtest.traded_positions["SP500_micro"].dropna(), avg_sp
            )
        },
    }
)

# %% [markdown]
# Turnover almost doubles (from about 7.8 to about 14 a year), as the maths predicted.
# The costs are still small for these slow rules.

# %% [markdown]
# ## Experiment
#
# - Compute the statistics of each instrument separately (`result6.stats["sp500"]`,
#   `result6.stats["us10"]`). On which market did going short hurt more?
# - Run the long/short filter on `GAS_US`, which fell a lot over the period, with
#   `trend_filter_position(adj, average, long_short=True)` and
#   `afts3.analytics.returns.perc_returns`. Does shorting help there?
# - Zoom the cumulative chart on 2008 and on 2022. What did each strategy do?
# - Check the identity of Exercise 3 on `US10`.

# %% [markdown]
# ## Pitfalls
#
# - **Shorting has no natural ceiling on losses.** A long position can lose at most the
#   price falling to zero; a short loses more the higher the price goes. Risk targeting
#   keeps the position size in check, but sudden jumps in price can still hurt.
# - **Judging long/short on markets that only went up.** Both instruments here had
#   40-year bull markets; that says little about other markets or the next 40 years.
# - **Alpha from one backtest is not a fact.** It is an estimate with a large error and
#   can disappear.
# - **Double the trades, double the costs.** Always-in-the-market rules flip the whole
#   position twice per round trip.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Going short a future is as simple as going long: same margin, mirror-image P&L.
# - Long/short filter: $+A_t$ when EWMAC ≥ 0, $-A_t$ when it is negative
#   (`trend_filter_position(..., long_short=True)`).
# - Long/short = 2 × long-only − buy and hold (before costs).
# - On SP500_micro + US10, recipe 6 earned less than recipe 5 but with near-zero skew,
#   a beta of about 0.2 against buy and hold, and about twice the turnover.
#
# ## Glossary terms
#
# - **Short selling (going short)**, **long/short**.
# - **Beta**, **alpha**, **covariance**, **regression**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 6 (Strategy 6).
# - Next: notebook 03.4, *Forecasts: scaling and capping*.
