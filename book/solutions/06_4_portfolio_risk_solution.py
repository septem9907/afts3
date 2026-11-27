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
# # 06.4 Portfolio risk with covariances, and Part VI wrap-up: solutions
#
# Worked answers to the exercises in `06_4_portfolio_risk`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.backtest.engine import prepare_inputs
from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import CovarianceList, covariance_matrices
from afts3.portfolio.risk import portfolio_risk, position_weights


def covariance_for(vols, rho: float) -> np.ndarray:
    """Covariance matrix of two assets from their volatilities and one correlation."""
    vols = np.asarray(vols, dtype=float)
    return np.outer(vols, vols) * np.array([[1.0, rho], [rho, 1.0]])


# %% [markdown]
# ### Exercise 1: two-asset risk by hand at correlations 0 and 1

# %%
ex_weights = np.array([0.80, 1.50])
ex_vols = np.array([0.15, 0.06])
stand_alone = ex_weights * ex_vols  # 0.12 and 0.09
risk_rho0 = float(np.sqrt((stand_alone**2).sum()))  # right-angled triangle
risk_rho1 = float(stand_alone.sum())  # both long: the risks add
print(stand_alone, risk_rho0, risk_rho1)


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
# At correlation 1 the two stand-alone risks add up (both positions are long), so the portfolio risk
# equals their sum and is the larger of the two answers; at correlation 0 the risks combine like the
# sides of a right-angled triangle, which is smaller than their sum.

# %% [markdown]
# ### Exercise 2: the day the two positions diversify most

# %%
recipe = run_recipe("tactic4")
backtest = recipe.backtest
config = backtest.config
CODES = list(config.instruments)
inputs = prepare_inputs(config, ParquetRepository())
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

# %%
opposite = (weights[CODES[0]] * weights[CODES[1]] < 0).reindex(risk.index, fill_value=False)
ratios = {}
for day in risk[opposite & (risk > 0)].index:
    matrix = covariances.most_recent_before(day).loc[CODES, CODES].to_numpy()
    ratios[day] = risk[day] / (
        np.abs(weights.loc[day, CODES].to_numpy()) @ np.sqrt(np.diag(matrix))
    )
ratios = pd.Series(ratios)
best_date = ratios.idxmin()
w = weights.loc[best_date, CODES].to_numpy()
matrix = covariances.most_recent_before(best_date).loc[CODES, CODES].to_numpy()
best_risk = float(np.sqrt(w @ matrix @ w))
best_ratio = best_risk / float(np.abs(w) @ np.sqrt(np.diag(matrix)))
print(best_date.date(), w, best_risk, best_ratio)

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
# The mask keeps the days on which the product of the two weights is negative and the risk is above
# zero (that also drops the NaN days before the first covariance fit). The by-hand risk agrees with
# the library's (`portfolio_risk` is the same formula applied day by day). The ratio is the share of
# the stand-alone risks that is left after diversification. The correlation printed below is
# positive on that day, which is why a long and a short position offset each other; a mask on the
# sign alone would not have moved the highest-risk day, which is why this exercise asks for the
# ratio instead.

# %%
print("correlation on that day:", matrix[0, 1] / np.sqrt(matrix[0, 0] * matrix[1, 1]))
