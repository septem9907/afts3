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
# # 02.1 Multiple instruments, FX and the IDM: solutions
#
# Worked answers to the exercises in `02_1_multiple_instruments_fx_idm`. Try them
# yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import diversification_multiplier
from afts3.risk.volatility import blended_vol, percentage_returns
from afts3.timeseries import align_to_index

repo = ParquetRepository()
catalogue = repo.catalogue()
result4 = run_recipe("4")
config4 = load_config(CONFIG_DIR / "ch04_portfolio_buy_and_hold.yaml")

eurostx = catalogue.get("EUROSTX")
es_prices = repo.daily_prices("EUROSTX")
fx_aligned = align_to_index(repo.fx_rate("EUR"), es_prices.index)

us10 = repo.daily_prices("US10")
us10_vol = blended_vol(us10["adjusted"], us10["current"])

daily = pd.DataFrame(
    {
        code: percentage_returns(prices["adjusted"], prices["current"])
        for code, prices in {
            "SP500_micro": repo.daily_prices("SP500_micro"),
            "US10": us10,
        }.items()
    }
)
weights = pd.Series({"SP500_micro": 0.5, "US10": 0.5})

# %% [markdown]
# ## Exercise 1: one EUROSTX contract in dollars
#
# 3,593 points × €10 × 0.9756 US$/€ ≈ \$35,054 on 2022-11-03.

# %%
notional_usd = es_prices["current"].iloc[-1] * eurostx.multiplier * fx_aligned.iloc[-1]
notional_usd

# %%
_checks.check_close(
    notional_usd,
    es_prices["current"].iloc[-1] * eurostx.multiplier * fx_aligned.iloc[-1],
    "notional_usd",
)

# %% [markdown]
# ## Exercise 2: recipe 4's US10 position by hand
#
# About 16.06 contracts on 2022-09-30 (price about 112.5, yearly volatility about 8.3%).

# %%
capital, tau, idm, weight = 1_000_000, 0.2, 1.5, 0.5
multiplier = catalogue.get("US10").multiplier
price = us10["current"].iloc[-1]
sigma = us10_vol.values.iloc[-1]
fx = 1.0  # US10 is priced in dollars
us10_position = capital * idm * weight * tau / (multiplier * price * fx * sigma)
us10_position

# %%
_checks.check_close(
    us10_position,
    result4.outputs["average_position__us10"].dropna().iloc[-1],
    "us10_position",
)

# %% [markdown]
# ## Exercise 3: how correlated are stocks and bonds?
#
# About −0.012 over 1982–2022: almost exactly uncorrelated on average.

# %%
rho_daily = daily["SP500_micro"].corr(daily["US10"])
rho_daily

# %%
_checks.check_close(rho_daily, daily.corr().loc["SP500_micro", "US10"], "rho_daily")

# %% [markdown]
# ## Exercise 4: the IDM from data
#
# About 1.42 (recipe 4 uses 1.5).

# %%
idm_estimate = np.sqrt(2 / (1 + rho_daily))
# the general formula gives the same: w = np.array([0.5, 0.5]);
# 1 / np.sqrt(w @ daily.corr().to_numpy() @ w)
idm_estimate

# %%
_checks.check_close(
    idm_estimate, diversification_multiplier(weights, daily.corr()), "idm_estimate"
)

# %% [markdown]
# ## Exercise 5: how much risk does recipe 4 really take?
#
# 0.2 × 1.5 / 1.42 ≈ 0.211, against a realised 0.2105.

# %%
expected_risk = 0.2 * 1.5 / idm_estimate
expected_risk

# %%
_idm_full = diversification_multiplier(weights, daily.corr())
_checks.check_close(
    expected_risk, config4.risk_target * config4.idm / _idm_full, "expected_risk"
)

# %% [markdown]
# ## Exercise 6: what if the correlation rises?
#
# IDM $= \sqrt{2/1.3} \approx 1.24$, so a fixed 1.5 gives 0.2 × 1.5 / 1.24 ≈ 0.242
# (24%); recipe 4 realised about 24.5% in 1982–1999.

# %%
idm_high = np.sqrt(2 / (1 + 0.3))
risk_high = 0.2 * 1.5 / idm_high
idm_high, risk_high

# %%
_corr_high = pd.DataFrame(
    [[1.0, 0.3], [0.3, 1.0]], index=weights.index, columns=weights.index
)
_idm_high = diversification_multiplier(weights, _corr_high)
_checks.check_close(idm_high, _idm_high, "idm_high")
_checks.check_close(
    risk_high, config4.risk_target * config4.idm / _idm_high, "risk_high"
)
_checks.check_true(
    None if idm_high is None else idm_high < _idm_full,
    "higher correlation gives a lower IDM",
    "with more correlated instruments there is less diversification to make up for",
)
