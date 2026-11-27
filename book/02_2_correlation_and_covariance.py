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
# # 02.2 Correlations and covariance estimation
#
# ## Where this comes from
#
# Carver's `correlation_estimate.py` is a small helper library (it has no strategy of its
# own) that later strategies, starting with the dynamic optimisation of chapter 25, use to
# estimate how instruments move together. It turns daily prices into **weekly returns**,
# estimates **exponentially weighted correlations**, **shrinks** them towards zero and
# combines them with volatilities into **covariance matrices**. In `afts3` these steps are
# the functions of `afts3.portfolio.correlation`; the recipe `correlation` runs them on
# four instruments.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 25 (used by dynamic optimisation; this notebook covers only the estimation) |
# | Original file | `legacy/afts_original/correlation_estimate.py` (`get_weekly_df_of_percentage_returns`, `calculate_exponential_correlations`, `shrink_to_offdiag`, `calculate_covariance_given_correlation_and_stdev`, `calculate_covariance_matrices`) |
# | `afts3` modules | `afts3.portfolio.correlation` (`weekly_percentage_returns`, `exponential_correlations`, `correlation_at_date`, `shrink_correlation`, `covariance_from_correlation`, `covariance_matrices`) |
# | Recipe id | `correlation` |

# %% [markdown]
# ## Why this matters
#
# In 02.1 we took one correlation from the whole history, in hindsight. A real trader only
# has the past, and correlations change. You need an estimate that uses only past data,
# updates as markets change, and is not thrown around by noise.

# %% [markdown]
# ## Learning objectives
#
# - Explain why Carver measures correlations on **weekly** returns (asynchronous closes).
# - Compute an exponentially weighted correlation with a span of 25 weeks and estimate how
#   noisy it is.
# - Shrink a correlation towards zero, and explain what that buys and what it costs.
# - Build a **covariance matrix** from volatilities and correlations.
# - Reproduce the last shrunk correlation of `SP500_micro` and `US10` from the recipe by
#   hand.
#
# ## Prerequisites
#
# - Notebook 02.1 (correlation, the IDM).
# - Notebook 01.4 (exponentially weighted averages, the span, blended volatility).

# %% [markdown]
# ## Intuition first
#
# ### Markets close at different times
#
# The Euro Stoxx 50 future (EUROSTX) closes in the European afternoon, hours before the US
# stock market. News that arrives after Europe has closed moves US stocks *today* but
# European stocks only *tomorrow*. Measured day by day, the two markets look less related
# than they really are: part of each move is booked on different dates. These are
# **asynchronous closes**.
#
# Over a week the mismatch matters much less: a late piece of news still falls into the
# same week for both markets, except at the week's edge. Let's compare daily and weekly
# correlations. The recipe gives the weekly returns; we compute daily returns ourselves.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import (
    DATA_START,
    correlation_at_date,
    covariance_from_correlation,
    covariance_matrices,
    diversification_multiplier,
    exponential_correlations,
    shrink_correlation,
    weekly_percentage_returns,
)
from afts3.risk.volatility import blended_vol, percentage_returns

repo = ParquetRepository()
CODES = {"SP500_micro": "sp500", "EUROSTX": "eurostx", "US10": "us10", "US2": "us2"}
prices = {code: repo.daily_prices(code) for code in CODES}

daily = pd.DataFrame(
    {
        short: percentage_returns(prices[code]["adjusted"], prices[code]["current"])
        for code, short in CODES.items()
    }
).loc[DATA_START:]

result = run_recipe("correlation")
weekly = result.outputs["weekly_returns"]
weekly.tail()

# %% [markdown]
# `weekly` has one row per week (a 7-day grid starting on 3 January 2000, so every row is
# a Monday) and one column per instrument. Each instrument's price on a grid date is its
# last price at or before that date (`align_to_index`, the forward-fill of 02.1), and the
# weekly return is the change in the adjusted price divided by the previous week's current
# price, as in Part I.

# %%
pairs = [
    ("sp500", "eurostx"),
    ("sp500", "us10"),
    ("us10", "us2"),
    ("eurostx", "us10"),
]
_helpers.show_stats(
    {
        f"{a} / {b}": {
            "daily correlation": daily[a].corr(daily[b]),
            "weekly correlation": weekly[a].corr(weekly[b]),
        }
        for a, b in pairs
    }
)

# %% [markdown]
# The S&P 500 and the Euro Stoxx look clearly more related weekly (about 0.75) than daily
# (about 0.62). For the two US bond futures, which trade side by side in Chicago and close
# together, daily and weekly agree (about 0.80). That is the asynchronous-close effect.
#
# An honest footnote: in this data set part of the daily gap also comes from data quirks
# (missing days, repeated prices, and prices snapped at slightly different times in some
# years). In 2018–2020 the daily S&P / Euro Stoxx correlation was below 0.5 in every year,
# against about 0.7–0.8 in most other years. Weekly returns smooth over both problems.

# %%
both = daily[["sp500", "eurostx"]].dropna()
by_year = both.groupby(both.index.year).apply(lambda g: g["sp500"].corr(g["eurostx"]))
ax = by_year.plot(
    kind="bar", label="daily, by year", title="SP500_micro vs EUROSTX correlation"
)
ax.axhline(
    weekly["sp500"].corr(weekly["eurostx"]),
    color="black",
    linestyle="--",
    label="weekly, whole sample",
)
ax.set_ylabel("correlation")
ax.legend()
plt.show()

# %% [markdown]
# ### Correlations change
#
# One correlation for 2000–2022 hides a lot. The **exponentially weighted (EW)
# correlation** gives recent weeks more weight, exactly like the EWMA of 01.4: the weight
# of a week falls by a constant factor for every week it ages. Carver uses a span of 25
# weeks, about half a year (the weights halve every 8.7 weeks).

# %%
ew = {
    f"{a} / {b}": weekly[a].ewm(span=25, min_periods=3, ignore_na=True).corr(weekly[b])
    for a, b in [("sp500", "us10"), ("sp500", "eurostx")]
}
fig, ax = plt.subplots()
for name, series in ew.items():
    series.plot(ax=ax, label=name)
ax.axhline(0, color="grey", linewidth=0.8)
ax.set_title("Exponentially weighted correlation of weekly returns (span 25)")
ax.set_ylabel("correlation")
ax.legend()
plt.show()

# %% [markdown]
# Stocks and bonds (blue) were mostly negatively correlated from 2000 to 2021, swinging
# between about −0.85 and +0.58, and then turned clearly positive in 2022, when both fell
# together. US and European stocks (orange, from 2014) are always positively correlated,
# but the estimate still wanders between about 0.5 and 0.9.
#
# ### How much of that wandering is noise?
#
# Some of the movement is real, but some is just **estimation noise**: with only a few
# months of effective data, even two completely unrelated series show correlations far
# from zero. Simulate two independent random series and estimate their EW correlation:

# %%
rng = np.random.default_rng(42)
fake = pd.DataFrame(rng.standard_normal((5_000, 2)), columns=["x", "y"])
fake_corr = fake["x"].ewm(span=25, min_periods=3, ignore_na=True).corr(fake["y"])
fake_corr = fake_corr.iloc[100:]  # skip the start-up weeks

ax = fake_corr.iloc[:1_000].plot(title="EW correlation of two UNRELATED series")
ax.axhline(0, color="black")
ax.set_ylabel("estimated correlation")
plt.show()
print(f"standard deviation of the estimate: {fake_corr.std():.2f}")
print(f"95% of estimates lie within ±{fake_corr.abs().quantile(0.95):.2f}")

# %% [markdown]
# The true correlation is exactly zero, yet the estimate typically misses by about ±0.2
# and regularly by ±0.4. Any single EW correlation you read off the chart above carries
# that much uncertainty.
#
# ### Shrinking towards zero
#
# Carver's remedy is **shrinkage**: take the estimate halfway towards a dull, fixed
# **prior** (here zero). An estimate of 0.6 becomes 0.3; −0.8 becomes −0.4. Big estimates
# are the ones most likely to have been pushed out by noise, so pulling everything back
# halfway removes half the noise, at the price of a deliberate **bias** towards zero.

# %% [markdown]
# ## The maths, explained
#
# ### Correlation from returns
#
# For returns $r_{a,t}$ and $r_{b,t}$ the **covariance** is the average product of their
# deviations from their means, and the correlation divides it by the two standard
# deviations:
#
# $$\operatorname{cov}(a,b) = \overline{(r_a - \bar r_a)(r_b - \bar r_b)}, \qquad
#   \rho_{ab} = \frac{\operatorname{cov}(a,b)}{\sigma_a \sigma_b}$$
#
# ### The toy model of asynchronous closes
#
# Give every trading day one unit of news variance. Say a share $a$ of it arrives before
# Europe closes and $1-a$ after, and suppose (for the toy) that both markets react to the
# same news. The US return on day $t$ holds all of day $t$'s news. The European return
# holds the late news of day $t-1$ and the early news of day $t$. Only the early news is
# shared on the same date, so
#
# $$\rho_{\text{daily}} = a$$
#
# Over a 5-day week the US return holds the news of days 1–5; the European one holds the
# late news of day 0, all news of days 1–4 and the early news of day 5. They share
# $4 + a$ units out of 5:
#
# $$\rho_{\text{weekly}} = \frac{4 + a}{5}$$
#
# With $a = 0.6$: daily 0.60, weekly 0.92. Weekly returns shrink the timing problem from
# $1-a$ to $(1-a)/5$. Real markets do not react to identical news, so their true
# correlation is below 1, but the same mechanism pushes the daily estimate down.
#
# ### Exponentially weighted correlation
#
# The EW version replaces every plain average above by an exponentially weighted one.
# With span $s$, the smoothing factor is $\alpha = 2/(s+1)$ and the weight of the
# observation $k$ weeks old is proportional to $(1-\alpha)^k$ (01.4). For $s = 25$,
# $\alpha \approx 0.077$.
#
# How many observations is that "worth"? A standard measure is the **effective sample
# size** $n_{\text{eff}} = 1/\sum_k v_k^2$, with $v_k$ the weights scaled to add up to 1.
# With $v_k = \alpha(1-\alpha)^k$:
#
# $$\sum_k v_k^2 = \frac{\alpha^2}{1-(1-\alpha)^2} = \frac{\alpha}{2-\alpha}
#   \quad\Rightarrow\quad n_{\text{eff}} = \frac{2-\alpha}{\alpha} = s$$
#
# (put in $\alpha = 2/(s+1)$ to check). So a span-25 correlation is worth about 25
# independent weeks. A rule of thumb for the noise of a correlation estimated from $n$
# observations is a standard error of about $(1-\rho^2)/\sqrt n$; with $n = 25$ and
# $\rho = 0$ that is $1/5 = 0.2$, just what the simulation showed.
#
# `pandas` computes all pairs at once with
# `weekly.ewm(span=25, min_periods=3, ignore_na=True).corr(pairwise=True)`. `min_periods=3`
# means a number appears after only three weeks of data, and `ignore_na=True` lets missing
# weeks simply drop out of the weighting.
#
# ### Using only the past
#
# A correlation used on a date must be built from returns *before* that date, otherwise
# the backtest peeks into the future (**look-ahead**). `correlation_at_date` therefore
# takes the last EW correlation from a week *strictly before* the date. At the last date
# of the grid that is the second-to-last row.
#
# ### Shrinkage
#
# With a prior correlation $\rho_0$ and **shrinkage** $\lambda$ (between 0 and 1):
#
# $$\tilde\rho = \lambda\, \rho_0 + (1-\lambda)\, \hat\rho$$
#
# Carver uses $\rho_0 = 0$ and $\lambda = 0.5$, so $\tilde\rho = \hat\rho / 2$. The
# diagonal stays 1. Two things improve:
#
# - **Less noise.** Halving the estimate halves its random wobble (its standard deviation
#   halves).
# - **A better-behaved matrix.** A correlation matrix of several instruments can be
#   *nearly degenerate*: it says some combination (say, long the S&P, short the Euro
#   Stoxx) almost never moves. Mathematically, the matrix's smallest **eigenvalue** is
#   close to zero. An optimiser that trusts such a matrix (Part VI) would bet heavily on
#   that combination. The shrunk matrix is $0.5\,\hat\rho + 0.5\,I$ ($I$ is the identity
#   matrix, the all-zero-correlation prior), so each eigenvalue becomes
#   $0.5\lambda_i + 0.5 \ge 0.5$. It can never be nearly degenerate.
#
# The cost: if the true correlation really is high, the shrunk value understates it.
#
# ### Covariance from volatility and correlation
#
# The covariance of instruments $i$ and $j$ is $\Sigma_{ij} = \sigma_i \sigma_j
# \rho_{ij}$, with $\sigma_i$ their yearly volatilities. For two instruments
#
# $$\Sigma = \begin{pmatrix} \sigma_1^2 & \rho\,\sigma_1\sigma_2 \\
#   \rho\,\sigma_1\sigma_2 & \sigma_2^2 \end{pmatrix}
#   = \operatorname{diag}(\sigma)\; \rho\; \operatorname{diag}(\sigma)$$
#
# where $\operatorname{diag}(\sigma)$ is the matrix with the volatilities on its diagonal
# and zeros elsewhere. Carver takes $\sigma_i$ from the blended daily volatility of 01.4
# (yearly, as a fraction of price), the last value strictly before the date, and $\rho$
# from the shrunk weekly correlations. Splitting the job this way lets each part use its
# best data: volatility reacts quickly on daily data, correlation is estimated on slower
# weekly data.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: daily against weekly
#
# Compute the correlation of `sp500` and `eurostx` from the daily returns (`daily`) and
# from the weekly returns (`weekly`). Pandas uses only the dates on which both have a
# value.

# %%
daily_corr = None  # TODO: daily["sp500"] correlated with daily["eurostx"]
weekly_corr = None  # TODO: weekly["sp500"] correlated with weekly["eurostx"]

# %%
_checks.check_close(daily_corr, daily.corr().loc["sp500", "eurostx"], "daily_corr")
_checks.check_close(weekly_corr, weekly.corr().loc["sp500", "eurostx"], "weekly_corr")
_checks.check_true(
    None if weekly_corr is None or daily_corr is None else weekly_corr > daily_corr,
    "weekly correlation is higher",
    "asynchronous closes push the daily correlation down",
)

# %% [markdown]
# ### Exercise 2: the last raw EW correlation
#
# The recipe's last covariance matrix is fitted on the last grid date, `last_fit` below.
# Compute the EW correlation series of `weekly["sp500"]` and `weekly["us10"]` with span 25,
# `min_periods=3` and `ignore_na=True`, and take the value the recipe uses at `last_fit`:
# the last one *strictly before* that date (the second-to-last row).

# %%
flat = result.outputs["covariance_flat"]
last_fit = flat.index[-1]
print("last fit date:", last_fit.date())

# %%
raw_last = None  # TODO: EW correlation sp500/us10 from the week before last_fit

# %%
exp_corr = exponential_correlations(weekly)
_raw = correlation_at_date(exp_corr, last_fit, list(weekly.columns))
_checks.check_close(raw_last, _raw.loc["sp500", "us10"], "raw_last")

# %% [markdown]
# ### Exercise 3: shrink it and match the recipe
#
# Shrink `raw_last` halfway towards zero. The recipe stores only covariances
# (`flat["sp500__us10"]` and so on), so the check turns its covariance back into a
# correlation by dividing by $\sigma_{\text{sp500}}\,\sigma_{\text{us10}}$, the square
# roots of the two diagonal entries.

# %%
shrunk_last = None  # TODO: shrink raw_last towards 0 with shrinkage 0.5

# %%
_f = flat.iloc[-1]
recipe_corr = _f["sp500__us10"] / np.sqrt(_f["sp500__sp500"] * _f["us10__us10"])
_checks.check_close(shrunk_last, recipe_corr, "shrunk_last")

# %% [markdown]
# About 0.25: the raw estimate of about 0.50 cut in half. Over the whole 2000–2022 history
# the weekly stock/bond correlation was about −0.30; by late 2022 the EW estimate had
# turned clearly positive.
#
# ### Exercise 4: the covariance
#
# Now build the covariance $\sigma_{\text{sp500}}\,\sigma_{\text{us10}}\,\tilde\rho$.
# `vols` holds each instrument's blended yearly volatility (Part I); use the last value
# strictly before `last_fit` (hint: `s[s.index < last_fit].iloc[-1]`).

# %%
vols = {
    short: blended_vol(prices[code]["adjusted"], prices[code]["current"]).values
    for code, short in CODES.items()
}

# %%
cov_last = None  # TODO: sigma_sp500 * sigma_us10 * shrunk_last

# %%
_checks.check_close(cov_last, flat.iloc[-1]["sp500__us10"], "cov_last")

# %% [markdown]
# ### Exercise 5: what IDM would that give?
#
# Use `shrunk_last` as the correlation of a 50/50 `SP500_micro` + `US10` portfolio and
# compute the IDM as in 02.1.

# %%
idm_shrunk = None  # TODO: sqrt(2 / (1 + shrunk_last))

# %%
_w = pd.Series({"sp500": 0.5, "us10": 0.5})
_corr2 = shrink_correlation(_raw).loc[["sp500", "us10"], ["sp500", "us10"]]
_checks.check_close(idm_shrunk, diversification_multiplier(_w, _corr2), "idm_shrunk")

# %% [markdown]
# About 1.27, compared with 1.42 from the whole-history correlation in 02.1 and 1.5 in
# recipe 4. With the raw estimate of 0.50 it would be about 1.15. The "right" IDM depends
# on which estimate you trust, which is one more reason to treat it as approximate.

# %% [markdown]
# ## The library way
#
# The functions of `afts3.portfolio.correlation`, step by step:
#
# - `weekly_percentage_returns(adjusted, current)`: dicts of daily price series in,
#   a DataFrame of weekly returns out (from `DATA_START`, 2000-01-01).
# - `exponential_correlations(weekly, span=25, min_periods=3)`: the EW correlation
#   matrices of every week, stacked in one DataFrame indexed by (date, instrument).
# - `correlation_at_date(exp_corr, date, columns)`: the matrix from the last week
#   strictly before `date`.
# - `shrink_correlation(corr, offdiag=0.0, shrinkage=0.5)`: shrink towards the prior.
# - `covariance_from_correlation(corr, stdev)`: $\operatorname{diag}(\sigma)\, \rho\,
#   \operatorname{diag}(\sigma)$, with NaN rows and columns for instruments without data.
# - `covariance_matrices(adjusted, current, vols)`: all of the above for every week, in a
#   `CovarianceList`; `.most_recent_before(date)` picks the matrix to use on a date.
#
# Let's ask for the covariance matrix the system would have used on 20 March 2020, in the
# middle of the Covid crash, and turn it back into correlations.

# %%
adjusted = {code: prices[code]["adjusted"] for code in CODES}
current = {code: prices[code]["current"] for code in CODES}
vol_estimates = {code: blended_vol(adjusted[code], current[code]) for code in CODES}
cov_list = covariance_matrices(adjusted, current, vol_estimates)

cov = cov_list.most_recent_before(pd.Timestamp("2020-03-20"))
sigma = np.sqrt(np.diag(cov))
print("yearly volatilities:", dict(zip(cov.columns, sigma.round(3))))
(cov / np.outer(sigma, sigma)).round(2)

# %% [markdown]
# Remember these correlations are already shrunk, so the raw estimates were twice as big:
# about 0.88 for S&P / Euro Stoxx, −0.83 for S&P / US10 and as much as 0.97 for the two
# bond futures. (This matrix was fitted on 16 March, the last fit date before the 20th,
# from weekly returns up to 9 March.) The recipe `correlation` runs
# the same steps (with the instruments renamed `sp500`, `eurostx`, `us10`, `us2`) and
# stores every matrix flattened into one row per fit date:

# %%
gap = cov_list.matrices[-1].loc["SP500_micro", "US10"] - flat.iloc[-1]["sp500__us10"]
print("difference from the recipe's last sp500/us10 covariance:", gap)
print("number of weekly fit dates:", result.stats["extra"]["n_fit_dates"])

# %% [markdown]
# ### Does shrinking give better forecasts? An honest check
#
# Shrinkage makes estimates calmer, but are they *better* predictions of the correlation
# that follows? Compare, every week, the raw and shrunk EW correlation with the plain
# correlation actually realised over the next 26 weeks, and average the squared errors
# (smaller is better).


# %%
def forecast_errors(a: str, b: str, shrinkages=(0.0, 0.25, 0.5)) -> dict[str, float]:
    data = weekly.loc[:"2022-09-26"]  # SP500_micro and US10 end in September 2022
    raw = data[a].ewm(span=25, min_periods=3, ignore_na=True).corr(data[b])
    future = data[a].rolling(26).corr(data[b]).shift(-26)
    both = pd.DataFrame({"raw": raw, "future": future}).dropna().iloc[26:]
    return {
        f"shrinkage {s:.2f}": ((1 - s) * both["raw"] - both["future"]).pow(2).mean()
        for s in shrinkages
    }


_helpers.show_stats({f"{a} / {b}": forecast_errors(a, b) for a, b in pairs})

# %% [markdown]
# The honest answer is "it depends on the pair":
#
# - For stock/bond pairs, whose correlation keeps swinging around zero, shrinking helps a
#   little (25% helps most here, 50% is still better than nothing).
# - For pairs that really are highly correlated (S&P / Euro Stoxx, US10 / US2), halving
#   the estimate makes the prediction much worse: shrinking towards zero is shrinking
#   towards the wrong answer.
#
# So the 50% shrinkage is not about forecasting each number more accurately; it buys
# stability (calmer estimates and a matrix that can never be nearly degenerate) for the
# optimiser of Part VI. It is a design choice with a cost, not a free lunch. (The test is
# itself crude: 26-week realised correlations are noisy too.)

# %% [markdown]
# ## Experiment
#
# - Change the span to 10 or 100 weeks in the EW correlation plot. How does the trade-off
#   between noise and speed look?
# - Re-run the simulation of unrelated series with span 100. Does the noise shrink like
#   $1/\sqrt{\text{span}}$?
# - Try other shrinkage amounts in `forecast_errors`, for example `(0.0, 0.1, 0.75)`.
# - Compute the eigenvalues (`np.linalg.eigvalsh`) of a raw and a shrunk 4 × 4 matrix from
#   `correlation_at_date`. Check that the shrunk ones are $0.5\lambda + 0.5$.
# - Build a 26-week rolling correlation (`weekly["sp500"].rolling(26).corr(...)`) and
#   compare it with the EW one.

# %% [markdown]
# ## Pitfalls
#
# - **Correlations jump in crises.** The EW S&P / Euro Stoxx correlation rose from about
#   0.56 in early January 2020 to about 0.91 in early March. Stocks/bonds went from about
#   −0.27 at the start of 2022 to about +0.53 by late September, as both fell together.
#   Diversification tends to be weakest exactly when you need it, and an estimate with a
#   half-life of 8.7 weeks only catches up afterwards.
# - **Stale prices are not "no news".** `SP500_micro` and `US10` stop on 2022-09-30, but
#   the weekly grid runs to 2022-10-31. Forward-filled prices give their last four weekly
#   returns as exactly zero, and their volatility stays frozen at the last value. Here this
#   nudges the last S&P / US10 correlation only slightly (about 0.49 to 0.50), but a long
#   stale stretch would distort both.
# - **Short histories.** EUROSTX only starts in 2014. Before that its rows and columns are
#   NaN, and with `min_periods=3` its first correlations rest on a handful of weeks
#   (very noisy, see the simulation).
# - **Look-ahead.** Always use the estimate from *before* the date you trade on
#   (`correlation_at_date`, `most_recent_before`).
# - **Shrinkage understates true high correlations.** The shrunk S&P / Euro Stoxx value
#   of about 0.43 (raw 0.86 at the end of the data) makes holding both long look less
#   risky than it is.
# - **Daily correlations of markets in different time zones** are biased towards zero;
#   use weekly returns.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Weekly returns avoid most of the distortion from asynchronous closes: S&P / Euro
#   Stoxx correlate about 0.62 daily but 0.75 weekly.
# - EW correlations with a span of 25 weeks follow changing markets, but are worth only
#   about 25 observations, so they carry noise of about ±0.2.
# - Shrinking halfway towards zero halves that noise and keeps the matrix well-behaved,
#   at the cost of understating correlations that really are high.
# - Covariance $= \operatorname{diag}(\sigma)\, \rho\, \operatorname{diag}(\sigma)$, with
#   $\sigma$ from daily volatility and $\rho$ from shrunk weekly correlations, both taken
#   strictly before the date.
# - The last shrunk S&P / US10 correlation was about 0.25, which would give a 50/50 IDM of
#   about 1.27.
#
# ## Glossary terms
#
# - **Asynchronous closes**, **weekly returns**.
# - **Exponentially weighted correlation**, **effective sample size**, **estimation
#   noise**.
# - **Shrinkage**, **prior**, **bias**, **eigenvalue**.
# - **Covariance matrix**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 25 (where these
#   estimates feed dynamic optimisation; Part VI of this book).
# - Robert Carver, *Systematic Trading* (2015), on estimating correlations and why to
#   distrust them.
# - Next: notebook 02.3, *Handcrafting portfolio weights*.
