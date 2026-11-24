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
# At correlation 1 the two stand-alone risks add up (both positions are long), so the portfolio
# risk equals their sum and is the larger of the two answers; at correlation 0 the risks combine like the
# sides of a right-angled triangle, which is smaller than their sum.

# %% [markdown]
# ### Exercise 2: the day of highest expected risk, with opposite signs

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
candidates = risk[opposite].dropna()
peak_date = candidates.idxmax()
w = weights.loc[peak_date, CODES].to_numpy()
matrix = covariances.most_recent_before(peak_date).loc[CODES, CODES].to_numpy()
peak_risk = float(np.sqrt(w @ matrix @ w))
peak_ratio = peak_risk / float(np.abs(w) @ np.sqrt(np.diag(matrix)))
print(peak_date.date(), w, peak_risk, peak_ratio)

# %%
_opposite = (weights[CODES[0]] * weights[CODES[1]] < 0).reindex(risk.index, fill_value=False)
_candidates = risk[_opposite].dropna()
_day = _candidates.idxmax()
_matrix = covariances.most_recent_before(_day).loc[CODES, CODES].to_numpy()
_ratio = float(_candidates.max() / (np.abs(weights.loc[_day, CODES].to_numpy()) @ np.sqrt(np.diag(_matrix))))
_checks.check_true(
    None if peak_date is None else bool(pd.Timestamp(peak_date) == _day),
    "peak_date",
    "keep only the days with opposite signs, then take the maximum of the expected-risk series",
)
_checks.check_close(peak_risk, float(_candidates.max()), "peak_risk")
_checks.check_close(peak_ratio, _ratio, "peak_ratio")

# %% [markdown]
# The mask keeps the days on which the product of the two weights is negative; `idxmax` then
# ignores the NaN days before the first covariance fit. The by-hand number agrees with the library's
# (`portfolio_risk` is the same formula applied day by day). The ratio is below 1: with opposite signs
# the positions partly offset each other, so the risk is under the sum of the stand-alone risks.
