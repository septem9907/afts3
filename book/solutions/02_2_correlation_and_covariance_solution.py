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
import sys

sys.path.insert(0, "..")

# %%
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 02.2 Correlations and covariance estimation: solutions
#
# Worked answers to the exercises in `02_2_correlation_and_covariance`. Try them yourself
# first!

# %%
import numpy as np
import pandas as pd

from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import (
    DATA_START,
    correlation_at_date,
    diversification_multiplier,
    exponential_correlations,
    shrink_correlation,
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
flat = result.outputs["covariance_flat"]
last_fit = flat.index[-1]

# %% [markdown]
# ## Exercise 1: daily against weekly
#
# About 0.62 daily and 0.75 weekly.

# %%
daily_corr = daily["sp500"].corr(daily["eurostx"])
weekly_corr = weekly["sp500"].corr(weekly["eurostx"])
daily_corr, weekly_corr

# %%
_checks.check_close(daily_corr, daily.corr().loc["sp500", "eurostx"], "daily_corr")
_checks.check_close(weekly_corr, weekly.corr().loc["sp500", "eurostx"], "weekly_corr")
_checks.check_true(
    None if weekly_corr is None or daily_corr is None else weekly_corr > daily_corr,
    "weekly correlation is higher",
    "asynchronous closes push the daily correlation down",
)

# %% [markdown]
# ## Exercise 2: the last raw EW correlation
#
# About 0.499, from the row dated 2022-10-24 (the last fit date is 2022-10-31).

# %%
ew = weekly["sp500"].ewm(span=25, min_periods=3, ignore_na=True).corr(weekly["us10"])
raw_last = ew[ew.index < last_fit].iloc[-1]  # the same as ew.iloc[-2]
raw_last

# %%
exp_corr = exponential_correlations(weekly)
_raw = correlation_at_date(exp_corr, last_fit, list(weekly.columns))
_checks.check_close(raw_last, _raw.loc["sp500", "us10"], "raw_last")

# %% [markdown]
# ## Exercise 3: shrink it and match the recipe
#
# $0.5 \times 0 + 0.5 \times 0.499 \approx 0.249$.

# %%
shrunk_last = 0.5 * 0.0 + (1 - 0.5) * raw_last
shrunk_last

# %%
_f = flat.iloc[-1]
recipe_corr = _f["sp500__us10"] / np.sqrt(_f["sp500__sp500"] * _f["us10__us10"])
_checks.check_close(shrunk_last, recipe_corr, "shrunk_last")

# %% [markdown]
# ## Exercise 4: the covariance
#
# About 0.200 × 0.083 × 0.249 ≈ 0.0041. Both volatilities are their last values on
# 2022-09-30, when the two price series end.

# %%
vols = {
    short: blended_vol(prices[code]["adjusted"], prices[code]["current"]).values
    for code, short in CODES.items()
}
sigma_sp500 = vols["sp500"][vols["sp500"].index < last_fit].iloc[-1]
sigma_us10 = vols["us10"][vols["us10"].index < last_fit].iloc[-1]
cov_last = sigma_sp500 * sigma_us10 * shrunk_last
sigma_sp500, sigma_us10, cov_last

# %%
_checks.check_close(cov_last, flat.iloc[-1]["sp500__us10"], "cov_last")

# %% [markdown]
# ## Exercise 5: what IDM would that give?
#
# $\sqrt{2 / 1.249} \approx 1.27$.

# %%
idm_shrunk = np.sqrt(2 / (1 + shrunk_last))
idm_shrunk

# %%
_w = pd.Series({"sp500": 0.5, "us10": 0.5})
_corr2 = shrink_correlation(_raw).loc[["sp500", "us10"], ["sp500", "us10"]]
_checks.check_close(idm_shrunk, diversification_multiplier(_w, _corr2), "idm_shrunk")
