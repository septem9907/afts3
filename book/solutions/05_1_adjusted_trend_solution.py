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
# # 05.1 Adjusted trend: solutions
#
# Worked answers to the exercises in `05_1_adjusted_trend`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.trend import adjusted_trend, double_v, ewmac
from afts3.forecasts.scaling import EWMAC_SCALARS
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
CODES = ["SP500_micro", "US10"]
SPANS = [2, 4, 8, 16, 32, 64]
prices = {code: repo.daily_prices(code) for code in CODES}
vols = {code: blended_vol(p["adjusted"], p["current"]) for code, p in prices.items()}
inputs = {
    code: RuleInputs(p["adjusted"], p["current"], vols[code], None)
    for code, p in prices.items()
}


def scaled_forecast(code: str, span: int) -> pd.Series:
    """EWMAC forecast scaled by the book's scalar but not capped or adjusted."""
    raw = ewmac(prices[code]["adjusted"], span, 4 * span)
    return raw / vols[code].daily_price_terms() * EWMAC_SCALARS[span]


# %% [markdown]
# ## Exercise 1: implement `double_v`
#
# Five pieces, each a linear function. `np.select` picks the first matching condition. The
# default is NaN so that a missing forecast stays missing (the early days of a rule have
# no forecast). This is the "clean" V: exactly +20 gives 0, unlike the original (NOTE-008).

# %%
def my_double_v(f: pd.Series) -> pd.Series:
    conditions = [
        (f >= -20) & (f < -10),
        (f >= -10) & (f < 10),
        (f >= 10) & (f <= 20),
        (f < -20) | (f > 20),
    ]
    choices = [-2 * f - 40, 2 * f, -2 * f + 40, 0.0]
    return pd.Series(np.select(conditions, choices, default=np.nan), index=f.index)


# %%
test_values = pd.Series(np.arange(-30, 30.01, 0.5))
test_values = test_values[test_values != 20.0]
_result = my_double_v(test_values)
_checks.check_true(
    np.allclose(np.asarray(_result, dtype=float), double_v(test_values)),
    "my_double_v",
    "pieces: -2f-40 on [-20,-10), 2f on [-10,10), -2f+40 on [10,20), 0 outside [-20, 20]",
)

# %% [markdown]
# ## Exercise 2: the quirk at +20
#
# Mine gives 0 (the V comes back to zero at 20). The original's masks leave exactly +20
# unchanged, so `double_v` gives 20 (NOTE-008). Negligible for continuous forecasts.

# %%
mine_at_20 = my_double_v(pd.Series([20.0])).iloc[0]
library_at_20 = double_v(pd.Series([20.0])).iloc[0]
mine_at_20, library_at_20

# %%
_checks.check_close(library_at_20, 20.0, "library_at_20")
_checks.check_close(mine_at_20, 0.0, "mine_at_20")

# %% [markdown]
# ## Exercise 3: the span-2 forecast of the S&P 500

# %%
my_span2 = my_double_v(scaled_forecast("SP500_micro", 2))

# %%
_checks.check_true(
    np.allclose(
        np.asarray(my_span2, dtype=float),
        adjusted_trend(inputs["SP500_micro"], 2),
        equal_nan=True,
    ),
    "my_span2",
    "scale, then double-V; adjusted_trend(..., 2) does exactly that",
)

# %% [markdown]
# ## Exercise 4: how often is the plain forecast beyond ±20?

# %%
_f2 = scaled_forecast("SP500_micro", 2).dropna()
share_beyond_20 = float((_f2.abs() > 20).mean())
share_beyond_20

# %%
_checks.check_close(share_beyond_20, float((_f2.abs() > 20).mean()), "share_beyond_20")

# %% [markdown]
# ## Exercise 5: the FDM from the data
#
# $1/\sqrt{w^\top \rho\, w}$ with the correlation matrix of the stacked forecasts and equal
# weights $1/6$.

# %%
adjusted = {
    code: pd.DataFrame({n: adjusted_trend(inputs[code], n) for n in SPANS})
    for code in CODES
}
_rho = pd.concat(adjusted.values()).corr().to_numpy()
_w = np.full(6, 1 / 6)
fdm_six = 1 / np.sqrt(_w @ _rho @ _w)
fdm_six

# %%
_checks.check_close(fdm_six, 1 / np.sqrt(_w @ _rho @ _w), "fdm_six")
