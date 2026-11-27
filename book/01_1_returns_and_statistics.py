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
# # 01.1 Returns and performance statistics
#
# ## Where this comes from
#
# Chapter 1 of *Advanced Futures Trading Strategies* (AFTS) introduces the handful of
# numbers Carver uses to judge every strategy in the book. His example code computes them
# in one function, `calculate_stats`; `afts3` keeps that function (with two small bugs
# fixed) in `afts3.analytics.stats`.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 1 (performance statistics) |
# | Original file | `legacy/afts_original/chapter1.py` (`calculate_stats`, `calculate_drawdown`, `calculate_quant_ratio_lower/upper`) |
# | `afts3` modules | `afts3.analytics.stats`, `afts3.risk.volatility.percentage_returns`, `afts3.constants` |
# | Recipe id | — (the statistics are used by every recipe; recipe 1 is notebook 01.2) |

# %% [markdown]
# ## Why this matters
#
# "It made 300%" tells you almost nothing. Before you ever trust a strategy you need to
# know how bumpy the ride was, how bad the worst days and years were, and how long you
# would have sat in a hole: these few numbers are how you find out.

# %% [markdown]
# ## Learning objectives
#
# - Compute daily percentage returns of a futures contract.
# - Turn daily or monthly numbers into yearly ones (**annualising**), and explain why
#   volatility scales with a square root.
# - Compute and interpret the **Sharpe ratio**, **skew**, **tail ratios** and
#   **drawdowns**.
# - Get all of them at once from `calculate_stats`, at daily, weekly, monthly or yearly
#   frequency.
#
# ## Prerequisites
#
# - Notebook 00.2 (adjusted and current prices, percentage returns).
# - Notebook 00.4 (volatility, leverage, a first look at drawdowns and the Sharpe ratio).

# %% [markdown]
# ## Intuition first
#
# Imagine two friends describe their year of trading. Both made 10%. One made it in small,
# steady steps. The other was down 30% in March, up 50% by August and ended at +10%. Same
# result, very different experience, and very different odds of giving up half way. A
# single return figure hides all of that.
#
# So we describe a stream of returns with a few numbers, each answering one question:
#
# | Statistic | Question it answers |
# |---|---|
# | **Average (mean) return** | Where do I end up, on average, per year? |
# | **Volatility** (standard deviation) | How bumpy is the ride? |
# | **Sharpe ratio** | How much return do I get for each unit of bumpiness? |
# | **Skew** | Are the surprises mostly nice (big gains) or nasty (big losses)? |
# | **Tail ratios** | Are the extreme days more extreme than a "normal" bell curve suggests? |
# | **Drawdown** | How far below my best-ever point am I, and how deep did it get? |
#
# We will compute them for the simplest possible strategy: holding the S&P 500 micro
# future all the time (**buy and hold**). Start with the daily percentage returns, as in
# notebook 00.2.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import norm

from afts3.analytics.stats import Frequency, calculate_drawdown, calculate_stats
from afts3.constants import BUSINESS_DAYS_IN_YEAR, ROOT_BDAYS_INYEAR
from afts3.data.parquet import ParquetRepository
from afts3.risk.volatility import percentage_returns

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro").dropna()
returns = percentage_returns(prices["adjusted"], prices["current"])
print(f"{returns.count()} daily returns from {returns.index[0].date()} "
      f"to {returns.index[-1].date()}")
returns.describe()

# %% [markdown]
# The first value is `NaN` (there is no "yesterday" for the first day), which pandas
# skips in averages and sums. A typical day moves about 1%; the worst day lost about 29%
# (19 October 1987, "Black Monday").
#
# A **histogram** counts how many days fell into each small range of returns. Below we
# draw it with a bell curve (the **normal distribution**) of the same average and
# volatility on top. If returns were "normal", the bars would follow the curve.

# %%
fig, ax = plt.subplots()
ax.hist(returns.dropna(), bins=200, range=(-0.08, 0.08), density=True, alpha=0.6,
        label="actual daily returns")
grid = np.linspace(-0.08, 0.08, 400)
ax.plot(grid, norm.pdf(grid, returns.mean(), returns.std()), label="normal curve")
ax.set_title("SP500_micro daily returns vs a normal distribution")
ax.set_xlabel("daily return")
ax.legend()
plt.show()

# %% [markdown]
# Two things stand out. The real returns are more **peaked** (lots of quiet days near
# zero) and they have **fat tails**: far more very big moves than the curve predicts. The
# 29% day is off the chart; under a normal curve with this volatility it would be
# expected essentially never in the lifetime of the universe. Fat tails are why
# volatility alone does not tell the whole story about risk, and why we also measure skew
# and tails.

# %% [markdown]
# ## The maths, explained
#
# ### Percentage return
#
# $$r_t = \frac{a_t - a_{t-1}}{p_{t-1}}$$
#
# - $r_t$: the return on day $t$, as a fraction (0.01 means 1%).
# - $a_t$: the **adjusted** price on day $t$; its daily changes are the real gains and
#   losses, with no jumps on roll days.
# - $p_{t-1}$: yesterday's **current** price, the price of the contract you actually held,
#   which sets the size of your position.
#
# ### Annualising the mean
#
# This book assumes 256 trading days in a year. If the average daily return is
# $\bar r$ ("r bar", the mean of all the $r_t$), a year of 256 such days adds up to
#
# $$\mu_{\text{year}} = 256 \times \bar r$$
#
# With **monthly** returns (12 per year) it is $12 \times$ the average monthly return.
#
# ### Annualising volatility: why a square root?
#
# Volatility $\sigma$ ("sigma") is the **standard deviation**: the square root of the
# **variance**, which is the average squared distance of returns from their mean. For
# returns that are **independent** (today tells you nothing about tomorrow), variances
# add up: the variance of a sum of 256 days is 256 times the variance of one day. Taking
# square roots to get back to standard deviations:
#
# $$\sigma_{\text{year}} = \sqrt{256 \times \sigma_{\text{day}}^2} =
#   \sqrt{256}\times\sigma_{\text{day}} = 16\,\sigma_{\text{day}}$$
#
# The mean grows with time ($\times 256$) but the bumpiness grows only with the square root
# of time ($\times 16$): randomness partly cancels out over many days. For monthly returns
# the factor is $\sqrt{12}\approx 3.46$.
#
# ### Sharpe ratio
#
# $$\text{SR} = \frac{\mu_{\text{year}}}{\sigma_{\text{year}}}$$
#
# Return per unit of risk. A Sharpe ratio of 0.5 means that in an average year you earn
# half of one typical yearly swing. Two notes:
#
# - In many textbooks you first subtract the **risk-free rate** (the interest on cash).
#   Futures returns already exclude it: you only post a small margin, and the rest of your
#   cash earns interest separately. So futures returns are **excess returns** and we use
#   them directly.
# - With monthly data, $\text{SR} = \dfrac{12\,\bar m}{\sqrt{12}\,s_m} = \sqrt{12}\,
#   \dfrac{\bar m}{s_m}$, where $\bar m$ and $s_m$ are the mean and standard deviation of
#   the monthly returns.
#
# ### Skew
#
# Skew measures lopsidedness. Standardise each return (subtract the mean, divide by the
# standard deviation) and average the **cubes**:
#
# $$\text{skew} \approx \frac{1}{n}\sum_{t=1}^{n}\left(\frac{r_t - \bar r}{s}\right)^3$$
#
# ($n$ is the number of returns and $s$ their standard deviation; pandas uses a slightly
# adjusted version of this formula for small samples.) Cubing keeps the sign but
# magnifies big values, so a few large losses make skew **negative**, a few large gains make
# it **positive**. Negative skew is the profile of "picking up pennies in front of a
# steamroller": many small gains, rare painful losses. Stock indices tend to have negative
# skew.
#
# ### Tail ratios
#
# A **percentile** (or **quantile**) is a cut-off: the 1st percentile of returns is the
# value that only 1% of returns fall below. Carver compares two percentiles of the
# **demeaned** returns (returns minus their average, with exact zeros ignored):
#
# $$\text{lower tail ratio} = \frac{q_{1\%} / q_{30\%}}{\text{the same ratio for a
#   normal distribution}}$$
#
# - $q_{1\%}$: the 1st percentile, an extreme bad day; $q_{30\%}$: the 30th percentile, an
#   ordinary mildly bad day.
# - For a normal distribution $q_{1\%}/q_{30\%} \approx -2.33 / -0.52 \approx 4.44$.
#
# The **upper** tail ratio does the same with the 99th and 70th percentiles (extreme and
# ordinary good days). A value of 1 means "tails like a bell curve"; 2 means the extreme
# days are twice as extreme, relative to ordinary days, as a bell curve would suggest.
#
# > **Two bugs fixed.** In Carver's original `chapter1.py`, `calculate_stats` reported the
# > *upper* tail ratio under the name `quant_ratio_lower` (BUG-001), and the helper that
# > removes zeros wrote `NaN` into the caller's data (BUG-002). Both are fixed in `afts3`;
# > see `docs/bug-log.md` for the details.
#
# ### Drawdown
#
# Add up the returns so far, $S_t = r_1 + r_2 + \dots + r_t$, and track the best value seen
# so far, $M_t = \max(S_1, \dots, S_t)$. The **drawdown** is the gap:
#
# $$D_t = M_t - S_t \;\ge 0$$
#
# The **maximum drawdown** is the largest $D_t$ (the deepest hole); the **average
# drawdown** is the mean of all $D_t$ (how far underwater you typically are).
#
# Note that Carver *adds* returns rather than compounding them (multiplying
# $(1+r_1)(1+r_2)\dots$). Adding is what you get if you keep the amount of money at risk
# constant: you take profits out after good days and top up after bad ones. It makes
# statistics comparable across decades, but it is not quite the same as the fall in an
# account that lets its gains and losses ride. A summed drawdown can even exceed 100%,
# which a compounding account cannot (it would just hit zero).
#
# ### Monthly statistics
#
# To get monthly statistics, first add up the daily returns within each calendar month,
# then apply the same formulas with 12 periods per year instead of 256.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: annualised volatility
#
# Using the daily `returns` above, compute the **annualised volatility**: the standard
# deviation of daily returns, scaled up to a year. Hint: `returns.std()` and
# `ROOT_BDAYS_INYEAR` (which is $\sqrt{256} = 16$).

# %%
annual_vol = None  # TODO: daily standard deviation times the square root of 256

# %%
_checks.check_close(annual_vol, calculate_stats(returns)["ann_std"], "annual_vol")

# %% [markdown]
# ### Exercise 2: the monthly Sharpe ratio
#
# First make `monthly_returns`: the sum of the daily returns in each calendar month.
# Hint: `returns.resample("ME").sum()` ("ME" means "month end", so each month is labelled
# with its last day). Then compute the annualised Sharpe ratio from the monthly returns:
# 12 × mean divided by $\sqrt{12}$ × standard deviation.

# %%
monthly_returns = None  # TODO: sum of daily returns within each month
monthly_sharpe = None  # TODO: (12 * mean) / (sqrt(12) * std) of monthly_returns

# %%
_checks.check_close(
    monthly_sharpe, calculate_stats(returns, Frequency.MONTH)["sharpe_ratio"],
    "monthly_sharpe",
)

# %% [markdown]
# ### Exercise 3: the maximum drawdown of monthly returns
#
# Using `monthly_returns`, compute the maximum drawdown as in the maths section: the
# running total ($S_t$, `.cumsum()`), the best value so far ($M_t$, `.cummax()` of the
# running total), the gap $M_t - S_t$, and finally its largest value.

# %%
monthly_max_drawdown = None  # TODO: max of (running max of cumsum) minus cumsum

# %%
_checks.check_close(
    monthly_max_drawdown, calculate_stats(returns, Frequency.MONTH)["max_drawdown"],
    "monthly_max_drawdown",
)

# %% [markdown]
# A maximum drawdown around 0.67 means the running total of monthly returns fell about 67
# percentage points from its peak. When did it happen? The next cell finds the bottom and
# the peak before it.

# %%
_monthly = returns.resample("ME").sum()
_dd = calculate_drawdown(_monthly)
_bottom = _dd.idxmax()
_peak = _monthly.cumsum().loc[:_bottom].idxmax()
print(f"peak {_peak.date()}, bottom {_bottom.date()}: {_dd.max():.0%} summed drawdown")

# %% [markdown]
# From the dot-com peak in March 2000 to the depths of the financial crisis in February
# 2009, nine years. Someone who held on through that and never added fresh money would
# have seen their account lose roughly 60% of its value from the 2000 peak to the 2009
# low; that is what "buy and hold" can mean in practice.

# %% [markdown]
# ## The library way
#
# `calculate_stats(returns, frequency)` returns all eight statistics in a dictionary.
# `Frequency` says how to group the returns first: `NATURAL` (as they come, here daily),
# `WEEK`, `MONTH` or `YEAR`. `show_stats` turns the results into a table.

# %%
_helpers.show_stats(
    {freq.name: calculate_stats(returns, freq) for freq in Frequency}
)

# %% [markdown]
# Reading the table (rows are frequencies, columns are statistics):
#
# - `ann_mean` (around 8.7% a year) barely depends on the frequency: adding up returns
#   does not change their total.
# - `ann_std` and so `sharpe_ratio` *do* change. Monthly volatility is lower than daily
#   volatility scaled by 16, which hints that daily returns are not perfectly independent
#   (big days tend to be partly reversed within weeks).
# - `skew` is negative at every frequency: crashes are bigger than rallies.
# - `quant_ratio_lower` is above 1 everywhere: the bad tail is fat. On daily data even
#   `quant_ratio_upper` is well above 1: big up days are also more common than a bell
#   curve says (they often come right after crashes).
#
# `calculate_drawdown` gives the whole drawdown series, which is worth looking at:

# %%
ax = calculate_drawdown(returns.resample("ME").sum()).plot(
    title="SP500_micro buy and hold: drawdown of summed monthly returns"
)
ax.set_ylabel("drawdown (summed returns)")
ax.invert_yaxis()
plt.show()

# %% [markdown]
# ## Experiment
#
# - Drop the single worst day and recompute the daily skew:
#   `returns.drop(pd.Timestamp("1987-10-19")).skew()`. What happens to the sign? What
#   does that tell you about how much to trust skew measured on daily data?
# - Compute the statistics for `US10` (the 10-year US Treasury bond future). Is its skew
#   also negative? Is its Sharpe ratio higher or lower than the S&P 500's?
# - Look at only the last 20 years: `returns.loc["2002-10-01":]`. How do the statistics
#   change? Which one moves the most?
# - Compound instead of adding: `account = (1 + returns.fillna(0)).cumprod()` and
#   `(1 - account / account.cummax()).max()`. How does this compounded maximum drawdown
#   compare with the summed one?

# %% [markdown]
# ## Pitfalls
#
# - **Mixing frequencies.** Annualise monthly numbers with 12 and $\sqrt{12}$, daily
#   numbers with 256 and 16. Using 16 on monthly data overstates volatility hugely.
# - **Comparing Sharpe ratios computed at different frequencies.** Daily and monthly
#   Sharpe ratios of the same strategy differ; compare like with like.
# - **Trusting skew from a few extreme points.** One day (1987) decides the sign of the
#   daily skew here.
# - **Reading a summed drawdown as an account balance.** Carver's drawdowns add returns;
#   a compounding account behaves a little differently.
# - **Forgetting hindsight.** Forty years of the US stock market, one of the best
#   performing markets in history, is not a promise about the next forty.
# - **A good-looking Sharpe ratio is not a reason to trade.** This is not financial advice;
#   paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Daily percentage return: change in the adjusted price divided by yesterday's current
#   price.
# - Annualise means by the number of periods per year (256 days, 12 months) and
#   volatilities by its square root (16, $\sqrt{12}$), because variances of independent
#   returns add up.
# - Sharpe ratio = annual mean / annual volatility; futures returns are already excess
#   returns.
# - Skew and tail ratios describe the shape of returns; stock index returns have negative
#   skew and fat tails.
# - Drawdown = best running total so far minus the current running total.
# - `calculate_stats(returns, Frequency.MONTH)` computes all of it.
#
# ## Glossary terms
#
# - **Annualise**: convert a daily or monthly figure to a yearly one.
# - **Average drawdown / maximum drawdown**.
# - **Excess return**: return above the interest earned on cash.
# - **Fat tails**: extreme moves happen more often than a normal distribution predicts.
# - **Histogram**.
# - **Normal distribution**: the symmetric bell curve.
# - **Percentile (quantile)**.
# - **Skew**: lopsidedness of returns (negative: rare large losses).
# - **Tail ratio** (quantile ratio).
# - **Variance**: volatility squared.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 1.
# - `docs/bug-log.md`, entries BUG-001 and BUG-002.
# - Next: notebook 01.2, *Buy and hold a single contract*.
