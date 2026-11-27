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
# # 06.4 Portfolio risk with covariances, and Part VI wrap-up
#
# ## Where this comes from
#
# So far the risk of a portfolio was a *target*: positions were sized so that, on average,
# the account would run at 20% a year (01.3, 02.1). Nobody checked what the risk of the
# portfolio actually held was on a given day. With several instruments you can: the covariance
# matrix of 02.2 and 06.2 says how the instruments move together, and the weights say how much of
# each you hold, so the two give the **expected risk of the portfolio**. This notebook builds
# that number, looks at it through time, compares it with the target and with what the
# portfolio then did, and shows what happens to it if correlations change. It finishes with the
# Part VI table: the runs of 06.1-06.3 side by side on one sample.
#
# **Honest scope.** The risk calculation here is *ours*, not the book's method. The original script
# for tactic 4 (`tactic4.py`) is the chapter 11 trend-and-carry backtest of two instruments; it
# imports two covariance functions and never calls them, so the script ends before any risk is
# computed (NOTE-018). `afts3.portfolio.risk` completes the idea with the standard formula built on
# the original's covariance code, and it is marked as new code, not a port. It is a risk
# *measurement*. It is not a recommendation to size, scale or stop anything with it, and nothing in
# the backtest uses it.
#
# | | |
# |---|---|
# | AFTS chapter | tactic 4 (portfolio risk), covariances from chapter 25 |
# | Original files | `legacy/afts_original/tactic4.py` (the backtest; the risk calculation is not in it), `correlation_estimate.py` |
# | `afts3` modules | `afts3.portfolio.risk` (`position_weights`, `portfolio_risk`; new code), `afts3.portfolio.correlation` (`covariance_matrices`, `CovarianceList`), `afts3.risk.sizing.weight_per_contract` |
# | Recipe id | `tactic4` (`examples/configs/tactic4.yaml`) |
# | Bug-log entries | [NOTE-018](../docs/bug-log.md) (the risk calculation is not in the original), [BUG-004](../docs/bug-log.md) (the carry smoothing in the recipe), [NOTE-017](../docs/bug-log.md) (the wrap-up compares on one sample), [NOTE-004](../docs/bug-log.md) (costs on rounded trades) |
#
# What the recipe does, read from the config and the code: SP500 micro and US10, half of the
# portfolio each, with seven rules (four carry speeds and three ewmac speeds), buffered positions,
# capital in the millions, and a cost of 5 per US10 contract in place of the catalogue's. Then the
# new part: the weights of the buffered positions, the covariance matrix fitted before each day, and
# the expected risk of the two together.

# %% [markdown]
# ## Why this matters
#
# 1. **A risk target is only a target.** The positions follow forecasts, forecasts change, and the
#    correlations of the markets change. The risk you actually hold moves; this is how to
#    see it.
# 2. **The risk of a portfolio is not the sum of the risks of its parts.** Diversification is
#    the reason the IDM exists (02.1); the covariance matrix is what puts a number on it.
# 3. **A model estimate is not a forecast of what will happen.** We compare the expected risk with
#    realised volatility and see how loosely the two agree.

# %% [markdown]
# ## Learning objectives
#
# - Turn positions into **weights** and a **leverage** number, and compute the **expected portfolio
#   risk** $\sqrt{w^\top\Sigma w}$ by hand for two assets.
# - Explain why it lies between zero and the **sum of the individual risks**, and what a
#   **correlation shock** does to it (and under which assumption).
# - Read the risk of the tactic 4 portfolio through time against the 20% target, and say what the
#   expected risk is and is not.
# - Say what is NaN in the risk series and why (no look-ahead), and what the recipe's mean skips.
# - Put the runs of Part VI side by side on one sample.
#
# ## Prerequisites
#
# - 02.2 (covariance matrices), 02.1 (IDM, diversification), 06.1 (weight per contract, common
#   sample), 06.2 (tracking error, which is the same formula applied to a gap), 06.3.

# %% [markdown]
# ## Intuition first
#
# ### Two risks, one portfolio
#
# Hold two instruments whose returns have a yearly volatility of 16% and 10%. You put 0.50 of
# your capital into the first and 1.00 into the second (futures are leveraged, 06.1: the weights
# add up to more than 1). On its own, the first instrument's position has a yearly risk of
# $0.50 \times 16\% = 8\%$ of capital and the second's $1.00 \times 10\% = 10\%$. What is the risk
# of holding both? It depends on how the two move together.
#
# - If they always move together (correlation $+1$) the gains and losses add: the risks add.
# - If they move independently (correlation 0) bad days of one are not bad days of the other,
#   and the risks combine like the sides of a right-angled triangle.
# - If they move oppositely (correlation $-1$) one cancels the other.
#
# The code builds the covariance matrix for a range of correlations and computes the risk of this
# portfolio for each.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import CovarianceList, covariance_matrices
from afts3.portfolio.risk import portfolio_risk, position_weights
from afts3.timeseries import align_to_index, values_before
from afts3.trading.costs import deflated_cost_per_contract


def covariance_for(vols, rho: float) -> np.ndarray:
    """Covariance matrix of two assets from their volatilities and one correlation."""
    vols = np.asarray(vols, dtype=float)
    return np.outer(vols, vols) * np.array([[1.0, rho], [rho, 1.0]])


def risk_of(weights, covariance) -> float:
    """Yearly standard deviation of the portfolio return: sqrt(w' Sigma w)."""
    w = np.asarray(weights, dtype=float)
    return float(np.sqrt(w @ covariance @ w))


intro_weights, intro_vols = [0.50, 1.00], [0.16, 0.10]
sum_of_risks = float(np.abs(intro_weights) @ np.array(intro_vols))
rhos = np.linspace(-1, 1, 41)
intro_risk = [risk_of(intro_weights, covariance_for(intro_vols, r)) for r in rhos]
fig, ax = plt.subplots()
ax.plot(rhos, intro_risk, label="risk of the portfolio")
ax.axhline(sum_of_risks, color="grey", linestyle="--", label="sum of the two risks")
ax.set_xlabel("correlation of the two instruments")
ax.set_ylabel("yearly risk, share of capital")
ax.set_title("Portfolio risk against correlation (two assets)")
ax.legend()
plt.show()
pd.Series(
    {
        "risk of the first alone": intro_weights[0] * intro_vols[0],
        "risk of the second alone": intro_weights[1] * intro_vols[1],
        "sum of the two": sum_of_risks,
        "portfolio, correlation 0": risk_of(intro_weights, covariance_for(intro_vols, 0.0)),
        "portfolio, correlation 1": risk_of(intro_weights, covariance_for(intro_vols, 1.0)),
        "portfolio, correlation -1": risk_of(intro_weights, covariance_for(intro_vols, -1.0)),
    }
).round(4)

# %% [markdown]
# The curve rises with the correlation and touches the dashed line, the sum of the risks, only
# at a correlation of $+1$. For any lower correlation the portfolio is less risky than the sum:
# that gap is the benefit of diversification. This is the reason the IDM of 02.1 exists: with
# many instruments the positions can be scaled up so that the account is back at its target.

# %% [markdown]
# ## The maths, explained
#
# ### Position to weight to leverage
#
# A position of $n_i$ contracts is worth $n_i \times M_i \times P_i \times \text{FX}_i$ in base
# currency ($M$ the multiplier, $P$ the price). As a share of capital $K$ this is the **weight**
# $w_i = n_i\, m_i$, with $m_i = M_i P_i \text{FX}_i / K$ the weight per contract of 06.1. A weight
# of 1.5 means that the notional value held is one and a half times your capital. **Leverage** is
# $\sum_i |w_i|$: the total exposure divided by capital (long and short both count). The library
# function is `position_weights`.
#
# ### Expected portfolio risk
#
# $$ \sigma_p = \sqrt{w^\top \Sigma\, w}
# = \sqrt{\sum_i \sum_j w_i w_j\, \sigma_i \sigma_j\, \rho_{ij}} $$
#
# - $w$ is the vector of weights, one per instrument; **signed**, so a short position has a
#   negative weight.
# - $\Sigma$ is the covariance matrix of 02.2: entry $(i,j)$ is $\sigma_i\sigma_j\rho_{ij}$, in
#   annualised fractions of price.
# - Each term $w_i w_j \sigma_i \sigma_j \rho_{ij}$ is the covariance of the return contributions of
#   instruments $i$ and $j$. The diagonal terms are the squared stand-alone risks
#   $(w_i\sigma_i)^2$; each pair appears twice off the diagonal.
# - For two instruments, $\sigma_p^2 = (w_1\sigma_1)^2 + (w_2\sigma_2)^2 +
#   2\rho\,(w_1\sigma_1)(w_2\sigma_2)$. At $\rho = 0$ the last term vanishes and the risks add like
#   the sides of a right-angled triangle: $\sigma_p = \sqrt{(w_1\sigma_1)^2 + (w_2\sigma_2)^2}$. At
#   $\rho = 1$ the expression is a perfect square, $\sigma_p = |w_1\sigma_1 + w_2\sigma_2|$: the
#   signed risks add. If both positions are long, that is the sum of the two stand-alone risks. If
#   one is short, the two cancel in part.
#
# What the number is, precisely. It is a one-day-ahead, **annualised** estimate: on each day, the
# weights are those of the positions *held that day* and $\Sigma$ is the matrix fitted from data
# strictly before the day (weekly returns, exponentially weighted correlations shrunk halfway
# towards zero, volatilities from before the date: 02.2 and 06.2). It is compared below with the 20%
# risk target. It is **not a forecast of realised risk over a year**: it says "if the matrix is
# right and returns have this volatility, this is the yearly standard deviation of today's
# holdings". Volatility and correlations change, positions change, and the estimate itself is noisy
# (02.2).
#
# ### On a toy, with the library
#
# `portfolio_risk(weights, covariances)` takes a table of weights (one row per date, one column
# per instrument) and a `CovarianceList`, the matrices with the dates they were fitted. We
# make a list with one matrix, fitted on 2020-01-01, and ask for three dates, to see three
# rules of the function: a date before any fit has no estimate (NaN), a date with no position has
# no risk (0), and a NaN weight is left out of the sum.

# %%
toy_names = ["A", "B"]
toy_matrix = pd.DataFrame(covariance_for([0.16, 0.10], 0.3), index=toy_names, columns=toy_names)
toy_list = CovarianceList(matrices=[toy_matrix], fit_dates=pd.DatetimeIndex(["2020-01-01"]))
toy_weights = pd.DataFrame(
    {"A": [0.5, 0.5, 0.0, np.nan], "B": [1.0, 1.0, 0.0, 1.0]},
    index=pd.DatetimeIndex(["2019-12-31", "2020-01-02", "2020-01-03", "2020-01-06"]),
)
pd.DataFrame(
    {
        "weight A": toy_weights["A"],
        "weight B": toy_weights["B"],
        "portfolio_risk": portfolio_risk(toy_weights, toy_list),
        "by hand": [
            np.nan,
            risk_of([0.5, 1.0], toy_matrix.to_numpy()),
            0.0,
            risk_of([0.0, 1.0], toy_matrix.to_numpy()),
        ],
    }
)

# %% [markdown]
# Row by row: the first date is before the only fit date, so there is no matrix fitted strictly
# before it (the function does not borrow a later one, which would look ahead); the second is the
# toy of the introduction at correlation 0.3; the third holds nothing; the fourth has a missing
# weight for A, which counts as no position in A, so the risk is that of B alone (the last column
# computes each by hand).

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: two-asset risk by hand at correlations 0 and 1
#
# Two instruments with weights $w = (0.80, 1.50)$ (both long) and volatilities $\sigma = (0.15,
# 0.06)$. Using the formulas above, without building a matrix, set `risk_rho0` to the portfolio risk
# if the correlation is 0 and `risk_rho1` if it is 1. Before running: is the second one larger or
# smaller than the first, and is it equal to the sum of the two stand-alone risks?

# %%
ex_weights = np.array([0.80, 1.50])
ex_vols = np.array([0.15, 0.06])
risk_rho0 = None  # TODO: portfolio risk at correlation 0
risk_rho1 = None  # TODO: portfolio risk at correlation 1


# %%
def _library_risk(rho: float) -> float:
    """The package's portfolio_risk on a one-row table (a different route from the formulas)."""
    names = ["X", "Y"]
    matrix = pd.DataFrame(covariance_for(ex_vols, rho), index=names, columns=names)
    fitted = CovarianceList(matrices=[matrix], fit_dates=pd.DatetimeIndex(["2020-01-01"]))
    table = pd.DataFrame([ex_weights], columns=names, index=pd.DatetimeIndex(["2020-01-02"]))
    return float(portfolio_risk(table, fitted).iloc[0])


_checks.check_close(risk_rho0, _library_risk(0.0), "risk_rho0")
_checks.check_close(risk_rho1, _library_risk(1.0), "risk_rho1")

# %% [markdown]
# ## The library way
#
# ### Run tactic 4 and rebuild its risk
#
# The recipe `tactic4` (a couple of seconds) runs the backtest and also returns `portfolio_risk`.
# We rebuild that series from the pieces: the weights of the held (buffered) positions, with
# the covariance matrices fitted before each date.

# %%
repo = ParquetRepository()
recipe = run_recipe("tactic4")
backtest = recipe.backtest
config = backtest.config
CODES = list(config.instruments)
inputs = prepare_inputs(config, repo)
print(
    "instruments:",
    CODES,
    "| capital:",
    config.capital,
    "| risk target:",
    config.risk_target,
    "| IDM:",
    config.idm,
)
covariances = covariance_matrices(
    {c: i.adjusted for c, i in inputs.items()},
    {c: i.current for c, i in inputs.items()},
    {c: i.vol for c, i in inputs.items()},
)
weights = position_weights(
    {c: backtest.traded_positions[c] for c in CODES},
    {c: i.current for c, i in inputs.items()},
    {c: i.fx for c, i in inputs.items()},
    {c: i.multiplier for c, i in inputs.items()},
    config.capital,
)
risk = portfolio_risk(weights, covariances)
print(
    "rebuilt risk equals the recipe's output:",
    bool(np.allclose(risk.fillna(-1), recipe.outputs["portfolio_risk"].fillna(-1))),
)
print(
    "first covariance fit date:",
    covariances.fit_dates[0].date(),
    "| matrices:",
    len(covariances.matrices),
)

# %% [markdown]
# ### Weights and leverage on a day
#
# One day, to see the steps of the maths section with real numbers. The table has the position
# (in contracts), the weight and the stand-alone risk $|w_i|\sigma_i$ of each instrument;
# $\sigma_i$ is the square root of the matrix's diagonal entry.

# %%
DAY = pd.Timestamp("2019-06-14")
matrix_day = covariances.most_recent_before(DAY)
day_table = pd.DataFrame(
    {
        "position (contracts)": backtest.traded_positions.loc[DAY, CODES],
        "weight": weights.loc[DAY, CODES],
        "volatility (sigma)": np.sqrt(np.diag(matrix_day)),
    }
)
day_table["stand-alone risk"] = day_table["weight"].abs() * day_table["volatility (sigma)"]
print(day_table.round(4))
w_day = weights.loc[DAY, CODES].to_numpy()
corr_day = float(matrix_day.iloc[0, 1] / np.sqrt(matrix_day.iloc[0, 0] * matrix_day.iloc[1, 1]))
print("leverage (sum of |weights|):", round(float(np.abs(w_day).sum()), 3))
print("correlation in the matrix (after shrinking):", round(corr_day, 3))
print("sum of stand-alone risks:", round(float(day_table["stand-alone risk"].sum()), 4))
print(
    "expected portfolio risk (by hand):",
    round(risk_of(w_day, matrix_day.to_numpy()), 4),
    "| library:",
    round(float(risk.loc[DAY]), 4),
)

# %% [markdown]
# The leverage printed is the total weight, and exceeds 1 as in 06.1. The expected risk is
# below the sum of the stand-alone risks: the matrix's correlation is not $+1$ (and,
# if the two weights have opposite signs, the positions partly cancel). The by-hand number
# and the library agree.
#
# ### What is NaN, and what the mean skips
#
# `portfolio_risk` returns NaN where it has no honest answer. The matrices start at the first fit
# date, and `CovarianceList.most_recent_before` returns the *first* matrix for any earlier date.
# That would use data from after the date. The function therefore reports NaN for a day with a held
# position before any matrix was fitted. We look at what the two behaviours give on a date before
# the first fit:

# %%
before_fit = pd.Timestamp("1999-06-01")
borrowed = covariances.most_recent_before(before_fit)
print("most_recent_before(1999-06-01) is the first matrix:", borrowed is covariances.matrices[0])
print("held position on that date:", backtest.traded_positions.loc[before_fit, CODES].to_dict())
print("portfolio_risk on that date:", risk.loc[before_fit])
print(
    "days in the series:",
    len(risk),
    "| NaN days:",
    int(risk.isna().sum()),
    "| first covariance fit:",
    covariances.fit_dates[0].date(),
    "| first day with a risk above zero:",
    risk[risk > 0].index[0].date(),
)
print(
    "days with zero risk (no position yet):",
    int((risk == 0).sum()),
    "| last such day:",
    risk[risk == 0].index[-1].date(),
)
print(
    "the recipe's mean_portfolio_risk equals the mean of the series:",
    bool(np.isclose(recipe.stats["extra"]["mean_portfolio_risk"], risk.mean())),
)

# %% [markdown]
# The held position on that date is not zero, yet the risk is NaN: the function refuses to pair the
# 1999 position with a matrix fitted in 2000. The recipe's mean is the pandas mean of the series,
# which skips NaN, so it averages the days from the first fit on, plus the days counted above as
# zero risk (a day with no position at all gets 0, not NaN, and those days fall before the first
# fit). It is not a mean over the whole history, and it is not a number you can compare with a mean
# that includes the NaN years.
#
# ### Risk through time against the 20% target
#
# The next plot shows the expected risk against the target of 0.20, together with the risk if every
# correlation took its worst value for the held weights (the sum of the stand-alone risks, which
# is the portfolio risk at a correlation of $+1$ when both are long, $-1$ when the signs differ).

# %%
rows = {}
for date, w in weights.loc[covariances.fit_dates[0] :].iterrows():
    matrix = covariances.most_recent_before(date)
    sigma = np.sqrt(np.diag(matrix.loc[CODES, CODES].to_numpy()))
    rows[date] = float(np.abs(w.fillna(0).to_numpy()) @ sigma)
upper = pd.Series(rows)
upper[risk.reindex(upper.index).isna()] = np.nan
leverage = weights.abs().sum(axis=1)
fig, axes = plt.subplots(2, 1, sharex=True, figsize=(9, 7))
axes[0].plot(risk.loc["2000":], label="expected risk (portfolio)", linewidth=0.9)
axes[0].plot(upper, label="sum of stand-alone risks", linewidth=0.7, alpha=0.6)
axes[0].axhline(config.risk_target, color="black", linestyle="--", label="risk target")
axes[0].set_ylabel("yearly risk, share of capital")
axes[0].legend()
axes[0].set_title("Expected risk of the tactic 4 portfolio")
axes[1].plot(leverage.loc["2000":], color="tab:green", linewidth=0.9)
axes[1].set_ylabel("leverage (sum of |weights|)")
plt.show()

# %% [markdown]
# The expected risk wanders around the target rather than sitting on it. The sum of the stand-alone
# risks can never be below it (that is the upper bound of the maths section), and the leverage panel
# moves with it. The numbers behind the plot:

# %%
expected = risk.dropna()
forecast_strength = (
    pd.concat([recipe.outputs["forecast__sp500"], recipe.outputs["forecast__us10"]], axis=1)
    .abs()
    .mean(axis=1)
)
both = pd.concat([expected, forecast_strength, leverage], axis=1, join="inner")
both.columns = ["risk", "mean |forecast|", "leverage"]
pd.Series(
    {
        "days with an estimate": len(expected),
        "mean expected risk": expected.mean(),
        "lowest (days with a position)": expected[expected > 0].min(),
        "highest": expected.max(),
        "share of days above the target": (expected > config.risk_target).mean(),
        "mean of the sum of stand-alone risks": upper.dropna().mean(),
        "correlation of risk with mean |forecast|": both["risk"].corr(both["mean |forecast|"]),
        "correlation of risk with leverage": both["risk"].corr(both["leverage"]),
    }
).round(3)

# %% [markdown]
# Positions are proportional to forecasts (03.4: a forecast of 10 is the average strength, and 0
# means no position), so when forecasts are weak the portfolio holds less and its risk falls. The
# correlation with the mean absolute forecast, printed above, shows how closely the two move
# together here; that is a statement about the two series moving together in this history, not that
# nothing else matters (the instruments' volatility, the buffer and the correlation matter too). The
# target is an average over forecasts of average strength; the held risk is a daily number that
# follows the forecasts.

# %% [markdown]
# ### Exercise 2: the day the two positions diversify most
#
# Take the days on which the two weights have **opposite signs** (use `weights`) and the expected
# risk is above zero. On such a day a long position in one instrument and a short position in the
# other offset each other when the two instruments move together, so the day's risk can be well
# below the sum of the stand-alone risks $\sum_i |w_i|\sigma_i$ ($\sigma_i$ is the square root of
# the matrix's diagonal; the matrix is `covariances.most_recent_before(day)` with only the two
# instruments' columns in the order of `CODES`). Find the opposite-sign day on which the ratio of
# the expected risk to that sum was **lowest** (`best_date`). Recompute that day's expected risk
# yourself as $\sqrt{w^\top\Sigma w}$ (`best_risk`) and set `best_ratio` to the ratio.

# %%
best_date = None  # TODO: the opposite-sign day with the lowest risk / stand-alone sum
best_risk = None  # TODO: sqrt(w' Sigma w) computed by hand on that date
best_ratio = None  # TODO: best_risk / sum of stand-alone risks that day

# %%
_opposite = (weights[CODES[0]] * weights[CODES[1]] < 0).reindex(risk.index, fill_value=False)
_ratios = {}
for _d in risk[_opposite & (risk > 0)].index:
    _m = covariances.most_recent_before(_d).loc[CODES, CODES].to_numpy()
    _ratios[_d] = risk[_d] / (np.abs(weights.loc[_d, CODES].to_numpy()) @ np.sqrt(np.diag(_m)))
_ratios = pd.Series(_ratios)
_day = _ratios.idxmin()
_checks.check_true(
    None if best_date is None else bool(pd.Timestamp(best_date) == _day),
    "best_date",
    "keep only the days with opposite signs, divide each day's risk by its stand-alone sum, "
    "take the minimum",
)
_checks.check_close(best_risk, float(risk[_day]), "best_risk")
_checks.check_close(best_ratio, float(_ratios.min()), "best_ratio")

# %% [markdown]
# ### Expected risk against realised volatility
#
# The expected risk is a model's estimate. To see how it relates to what happened, we compute the
# realised volatility of the backtest's daily returns in each calendar month (the standard deviation
# of the days' returns times 16, the square root of the 256 trading days of the year; 01.1) and put
# it next to the expected risk on the month's first day. A month has only about twenty returns, so
# each realised number is noisy: for normally distributed returns the standard error of a standard
# deviation from $T$ observations is about $1/\sqrt{2T}$ of its size.

# %%
returns = backtest.portfolio_returns.loc[covariances.fit_dates[0] :]
monthly = returns.groupby(pd.Grouper(freq="ME"))
realised = monthly.std() * 16
days_in_month = monthly.count()
start_of_month = risk.loc[covariances.fit_dates[0] :].groupby(pd.Grouper(freq="ME")).first()
compare = pd.concat([start_of_month, realised, days_in_month], axis=1).dropna()
compare.columns = ["expected", "realised", "days"]
compare = compare[compare["expected"] > 0]
ratio = compare["realised"] / compare["expected"]
print(
    "months compared:",
    len(compare),
    "| typical standard error of one month's realised vol (normal returns):",
    round(float(1 / np.sqrt(2 * compare["days"].mean())), 3),
)
fig, ax = plt.subplots()
ax.scatter(compare["expected"], compare["realised"], s=12, alpha=0.6)
top = float(max(compare["expected"].max(), compare["realised"].max()))
ax.plot([0, top], [0, top], color="grey", linestyle="--", label="realised = expected")
ax.set_xlabel("expected risk on the first day of the month")
ax.set_ylabel("realised volatility in the month")
ax.set_title("One estimate against one month of returns")
ax.legend()
plt.show()
pd.Series(
    {
        "correlation (expected, realised)": compare["expected"].corr(compare["realised"]),
        "mean of realised / expected": ratio.mean(),
        "median of realised / expected": ratio.median(),
        "10th percentile of the ratio": ratio.quantile(0.1),
        "90th percentile of the ratio": ratio.quantile(0.9),
        "share of months with realised above expected": (ratio > 1).mean(),
        "realised volatility over the whole span (daily returns x 16)": float(returns.std() * 16),
        "mean expected risk over the same span": float(expected.mean()),
    }
).round(3)

# %% [markdown]
# Read the table with the standard error printed above in mind. The two series move together, so the
# estimate carries information about the volatility that follows it. The spread of the ratio is
# wide, and a good part of that spread is the noise of measuring a standard deviation from about
# twenty days, plus whatever the estimate misses (a change in volatility inside the month, a change
# of position, an estimate that is itself noisy). The last two rows compare long-run averages and
# should not be read as an exact match either. Expected risk is a useful *gauge*, not a promise.

# %% [markdown]
# ### A correlation shock
#
# What if the correlation between the two instruments changed tomorrow? We keep a day's weights and
# volatilities fixed and replace the correlation in its matrix by a chosen value, computing the risk
# each time. **The assumption** is stated plainly: only the correlation changes; the weights do not
# (nobody rebalances), the volatilities do not (in a real stress they usually rise too, which would
# add to the risk), and the matrix is the estimate of the day, in which correlations were shrunk
# halfway to zero (02.2). With two instruments there is one correlation to set. It is an
# illustration of how sensitive the number is, not a scenario with a probability.
#
# We take two days chosen by a rule, not by looking at the answer: the last day up to the end of
# 2019 on which both exposures are at least half of capital in size, once with the two weights of
# the same sign and once with opposite signs.

# %%
big = weights.loc[covariances.fit_dates[0] : "2019-12-31"].dropna()
big = big[(big.abs() >= 0.5).all(axis=1)]
same_sign_day = big[big.prod(axis=1) > 0].index[-1]
opposite_sign_day = big[big.prod(axis=1) < 0].index[-1]
shock_levels = [-1.0, -0.5, 0.0, 0.5, 1.0]
rows = {}
for label, date in [("same signs", same_sign_day), ("opposite signs", opposite_sign_day)]:
    w = weights.loc[date, CODES].to_numpy()
    matrix = covariances.most_recent_before(date).loc[CODES, CODES].to_numpy()
    sigma = np.sqrt(np.diag(matrix))
    estimated = float(matrix[0, 1] / (sigma[0] * sigma[1]))
    row = {
        "date": date.date(),
        "weights": np.round(w, 2).tolist(),
        "estimated correlation": estimated,
        "risk as estimated": risk_of(w, matrix),
    }
    for level in shock_levels:
        row[f"risk at correlation {level:+.1f}"] = risk_of(w, covariance_for(sigma, level))
    row["sum of stand-alone risks"] = float(np.abs(w) @ sigma)
    rows[label] = row
pd.DataFrame(rows).T

# %% [markdown]
# For the day with same-sign weights, risk rises with the correlation and the sum of the stand-alone
# risks is reached at $+1$. For the day with opposite signs the pattern is reversed: the two
# positions offset each other, a *higher* correlation lowers the risk, and the sum of the
# stand-alone risks is reached at $-1$. So "correlations go to one in a crisis" is bad news for a
# portfolio whose positions have the same sign and not for one that is long one market and short a
# similar one. The risk at the estimated correlation is below the worst case in both rows, which is
# the diversification benefit the IDM relies on. Under the assumption above, the table shows how
# much of that benefit is left if the correlation moves.

# %% [markdown]
# ## Part VI wrap-up: the runs side by side
#
# Part VI has built four ways of holding whole contracts with 50 000: leave the positions unrounded
# (not possible in a real account, 06.1), round them one by one (06.1), run the plain dynamic
# optimiser (06.2), and add the cost penalty and buffer (06.3). We put the four on **one sample**,
# the days on which the optimised runs have a return (NOTE-017), and add what this notebook
# measures: the mean expected risk of each run's held portfolio, and the average tracking error of
# the held portfolio against the wanted (unrounded) one that its decision could see (the same
# formula as the portfolio risk, applied to the gap: 06.2). "Could see" matters: the optimised runs
# decide on data from before the date (NOTE-013), so each is compared with the previous wanted
# position; comparing it with the same day's would add a gap that comes from the lag and not from
# rounding.
#
# This runs four backtests and takes about ten seconds.

# %%
plain_config = load_config(CONFIG_DIR / "ch25_dynamic_optimisation.yaml")
CODES4 = list(plain_config.instruments)
inputs4 = prepare_inputs(plain_config, repo)
covariances4 = covariance_matrices(
    {c: i.adjusted for c, i in inputs4.items()},
    {c: i.current for c, i in inputs4.items()},
    {c: i.vol for c, i in inputs4.items()},
)
plain_recipe = run_recipe("25")
costly_recipe = run_recipe("25-costs-buffering")
unrounded_run = run_backtest(
    plain_config.with_updates(position_management={"method": "none"}), repo
)
rounded_run = run_backtest(
    plain_config.with_updates(position_management={"method": "none"}, round_positions=True), repo
)
runs = {
    "unrounded": (unrounded_run.portfolio_returns, unrounded_run.traded_positions),
    "naively rounded": (rounded_run.portfolio_returns, rounded_run.traded_positions),
    "dynamic optimisation (06.2)": (
        plain_recipe.outputs["perc_return_agg"],
        plain_recipe.backtest.traded_positions,
    ),
    "with cost penalty and buffer (06.3)": (
        costly_recipe.outputs["perc_return_agg"],
        costly_recipe.backtest.traded_positions,
    ),
}
wanted = plain_recipe.backtest.positions  # the unrounded positions every run starts from
common = runs["dynamic optimisation (06.2)"][0].dropna().index
for returns_, _ in runs.values():
    common = common.intersection(returns_.dropna().index)
years = len(common) / 256
START = pd.Timestamp("2000-01-01")
unit_costs4 = {
    c: (
        deflated_cost_per_contract(inputs4[c].vol, inputs4[c].cost_per_contract) * inputs4[c].fx
    ).dropna()
    for c in CODES4
}


def weights_of(positions: pd.DataFrame) -> pd.DataFrame:
    """Weights of a table of positions, with recipe 25's four instruments."""
    return position_weights(
        {c: positions[c] for c in CODES4},
        {c: i.current for c, i in inputs4.items()},
        {c: i.fx for c, i in inputs4.items()},
        {c: i.multiplier for c, i in inputs4.items()},
        plain_config.capital,
    )


def traded_each_day(positions: pd.DataFrame) -> pd.DataFrame:
    """Contracts bought or sold each day (a row with no position counts as 0)."""
    filled = positions.ffill().fillna(0)
    return filled.diff().fillna(filled).abs()


def cost_dollars(positions: pd.DataFrame) -> float:
    """Dollars of cost of the trades of the *rounded* positions (NOTE-004), deflated costs."""
    trades = traded_each_day(positions.round())
    return sum(
        float((trades[c] * align_to_index(unit_costs4[c], trades.index).fillna(0)).sum())
        for c in CODES4
    )


# The wanted weights each run's decision could see. The optimised runs read their inputs strictly
# before the date (NOTE-013), so they are compared with the last wanted row *before* each date; the
# rounded run rounds the same day's wanted position, so it is compared with the same day.
OPTIMISED = {"dynamic optimisation (06.2)", "with cost penalty and buffer (06.3)"}
wanted_same_day = weights_of(wanted)
wanted_seen = {}
table = {}
for name, (returns_, held) in runs.items():
    stats = calculate_stats(returns_.reindex(common))
    held_weights = weights_of(held)
    held_risk = portfolio_risk(held_weights, covariances4).reindex(common)
    if name in OPTIMISED:
        seen = pd.DataFrame(
            {c: values_before(wanted[c].dropna(), held.index) for c in CODES4}, index=held.index
        )
        reference = weights_of(seen)
    else:
        reference = wanted_same_day
    gap_risk = portfolio_risk(held_weights - reference, covariances4).reindex(common)
    window = held.loc[START:]
    table[name] = {
        "Sharpe (common sample)": stats["sharpe_ratio"],
        "rough standard error": float(np.sqrt((1 + stats["sharpe_ratio"] ** 2 / 2) / years)),
        "annual std (realised)": stats["ann_std"],
        "mean expected risk": held_risk.mean(),
        "mean tracking error vs the wanted weights it could see": gap_risk.mean(),
        "contracts traded": traded_each_day(window).sum().sum(),
        "cost per year (share of capital)": cost_dollars(window) / plain_config.capital / years,
    }
print("common sample:", common[0].date(), "to", common[-1].date(), "|", len(common), "days")
pd.DataFrame(table).T.round(4)

# %% [markdown]
# How to read this table, and what it can and cannot say.
#
# - **Sharpe ratios** differ by much less than their standard error (second column), as in
#   06.1-06.3. The four runs share their forecasts, so their returns are strongly related, but one
#   four-instrument history still cannot rank them. Do not read an order into that column.
# - **The mechanical columns** are what the methods do: the unrounded run trades fractions of a
#   contract (its count is in fractional contracts and is not comparable with the others; its cost
#   uses the rounded trades, as the engine does, NOTE-004), and its tracking error is zero by
#   definition. Compare the other three on contracts traded and cost per year (the brakes of 06.3
#   show here) and on the tracking-error column, which is the gap to the wanted weights each run
#   could see, not a ranking of the methods: its three values are on a similar scale and the column
#   is not tested for noise.
# - **Risk.** The expected risk of each run's held portfolio and the realised standard deviation are
#   both next to the 0.20 target. Rounding and optimising change the held risk, as 06.1 showed for
#   single positions. The mean expected risk skips days before any covariance exists (above) and
#   averages whatever instruments have data on each date, so it is not a measure of the same
#   portfolio in every year.
# - **Realised against expected.** In every row the realised standard deviation is above the mean
#   expected risk, and above the 0.20 target. This is one sample, and we do not explain it here. The
#   last two rows of the tactic 4 comparison above point the same way for that portfolio.
# - **Costs are in all four runs.** The table has no column for the diversification that rounding
#   removes; it shows up only indirectly in the risk columns.
#
# What Part VI does and does not establish. It shows, on one history, how far whole contracts move a
# 50 000 portfolio from the one the strategy wants (06.1). It shows a search that can reduce that
# gap (06.2; the column above shows a small difference and we have not tested it against noise) and
# two brakes that reduce trading (06.3, where the toy shows a larger gap as the price). It also
# gives a way to measure the risk of what is held (06.4). It does not show that any of this earns
# more, and none of it is advice. If you trade a small account, paper trade anything you build
# before risking money.

# %% [markdown]
# ## Experiment
#
# - In the correlation-shock cell, add the days with the largest and the smallest leverage. Does the
#   effect of the shock follow the sign of the weights?
# - Replace the monthly windows of the realised-volatility comparison by quarters. Does the spread
#   of the ratio shrink, as the noise estimate suggests it should?
# - Compute the expected risk with correlations that are **not** shrunk (the sample correlation of
#   `weekly_percentage_returns`, 02.2) for a few dates. Is it higher or lower than the shrunk one,
#   and what does that say about the number you plotted?
# - Run `portfolio_risk` on the weights of recipe 25's four instruments (the wrap-up cell
#   does it) and plot it through time.

# %% [markdown]
# ## Pitfalls
#
# - **Expected risk is a model number.** It is built from estimated volatilities and
#   correlations (with shrinkage) and holds the positions fixed; it is not realised risk and not a
#   forecast of a year.
# - **NaN is information.** Before the first covariance fit the risk is NaN, by design. A mean
#   over the series skips those days; know which days a mean covers.
# - **The sum of the risks is an upper bound only when the signs agree.** With a long and a short
#   position the worst correlation is $-1$, not $+1$.
# - **A correlation shock needs its assumptions stated**: weights and volatilities fixed, one
#   correlation changed. A real crisis moves everything at once.
# - **This risk calculation is ours (NOTE-018).** The book's script stops before it; do not quote
#   it as the book's method.
# - **Four runs on one history rank nothing.** Compare on one sample and keep the standard errors in
#   view.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - A position's **weight** is contracts times the weight per contract; **leverage** is the sum of
#   the absolute weights.
# - **Expected portfolio risk** is $\sqrt{w^\top\Sigma w}$, a one-day-ahead annualised estimate from
#   the covariance matrix fitted before the day; it is at most the **sum of the stand-alone risks**,
#   with equality only when the correlation is at its worst for the signs held.
# - A **correlation shock** (weights and volatilities fixed, one correlation changed) shows how much
#   of the diversification benefit is at stake, and its direction depends on the signs of the
#   positions.
# - The expected risk wanders around the 20% target with the forecasts, and is a noisy guide to
#   realised volatility.
# - The risk calculation is ours, not the book's (**NOTE-018**); `portfolio_risk` is NaN before the
#   first fit so that it never looks ahead.
# - **Part VI**: whole contracts distort a small portfolio (06.1); dynamic optimisation searches for
#   a closer one (06.2); a cost penalty and a buffer trade less (06.3); the covariance matrix also
#   measures the risk held (06.4). The comparisons are on one common sample and are noisy.
#
# ## Glossary terms
#
# - **Expected portfolio risk**, **Correlation shock**, **Sum of stand-alone risks**.
# - **Covariance matrix**, **Leverage**, **Weight (of a position)**, **Diversification**,
#   **Realised volatility**, **Common sample** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, tactic 4 (the backtest; the risk step is
#   ours).
# - Previous: 06.3, *Dynamic optimisation with costs and buffering*.
# - Next: [07.1](07_1_hourly_data_orders_fills.ipynb), *Hourly data, orders and fills* (Part VII).
