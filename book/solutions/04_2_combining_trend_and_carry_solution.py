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
# # 04.2 Combining trend and carry: solutions
#
# Worked answers to the exercises in `04_2_combining_trend_and_carry`. Try them yourself
# first!

# %%
import numpy as np
import pandas as pd

from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.carry import carry_forecast
from afts3.forecasts.rules.trend import ewmac_forecast
from afts3.forecasts.scaling import get_fdm
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
CARRY_SPANS = [5, 20, 60, 120]
TREND_SPANS = [16, 32, 64]
RULES = [f"carry{s}" for s in CARRY_SPANS] + [f"ewmac{n}" for n in TREND_SPANS]


def rule_forecasts(code: str) -> pd.DataFrame:
    """The seven capped forecasts of recipe 11 for one instrument, one column each."""
    prices = repo.daily_prices(code)
    vol = blended_vol(prices["adjusted"], prices["current"])
    inputs = RuleInputs(prices["adjusted"], prices["current"], vol, repo.carry(code))
    columns = {f"carry{s}": carry_forecast(inputs, s) for s in CARRY_SPANS}
    columns.update({f"ewmac{n}": ewmac_forecast(inputs, n) for n in TREND_SPANS})
    return pd.DataFrame(columns)[RULES]


gas = rule_forecasts("GAS_US")
sp500 = rule_forecasts("SP500_micro")

# %% [markdown]
# ## Exercise 1: carry against trend
#
# About 0.39: related, but far less than neighbouring trend speeds (about 0.87). (The
# averages in the notebook correlate 0.46: averaging the four carry and three trend spans
# smooths away some of the noise that keeps two single rules apart.)

# %%
corr_carry_trend = gas["carry20"].corr(gas["ewmac32"])
corr_carry_trend

# %%
_checks.check_close(
    corr_carry_trend, gas.corr().loc["carry20", "ewmac32"], "corr_carry_trend"
)

# %% [markdown]
# ## Exercise 2: the FDM for seven rules
#
# About 1.27, close to the table's 1.29.

# %%
rho = pd.concat([gas, sp500]).corr().to_numpy()
w = np.ones(7) / 7
fdm_seven = 1 / np.sqrt(w @ rho @ w)
fdm_seven

# %%
_rho = pd.concat([gas, sp500]).corr().to_numpy()
_w = np.full(7, 1 / 7)
_checks.check_close(fdm_seven, 1 / np.sqrt(_w @ _rho @ _w), "fdm_seven")

# %% [markdown]
# ## Exercise 3: recipe 11's forecast by hand

# %%
my_gas_forecast = (gas.mean(axis=1) * get_fdm(7)).clip(-20, 20)
my_gas_forecast.tail()

# %%
result11 = run_recipe("11")
_checks.check_close(
    my_gas_forecast,
    result11.outputs["forecast__gas"].reindex(gas.index),
    "my_gas_forecast",
)

# %% [markdown]
# ## Exercise 4: weights by idea, not by rule
#
# Half for carry split over four rules is $1/8$ each; half for trend split over three
# rules is $1/6$ each. They add up to $4/8 + 3/6 = 1$.

# %%
style_weights = [0.5 / 4] * 4 + [0.5 / 3] * 3
style_weights

# %%
_checks.check_close(style_weights, [1 / 8] * 4 + [1 / 6] * 3, "style_weights")

# %% [markdown]
# ## Exercise 5: should carry be added to trend?
#
# The correlation is about 0.31, so the threshold is $0.31 \times 0.4175 \approx 0.13$.
# Carry's Sharpe ratio, about 0.167, is above it: `True`. A *small* share of carry helps
# (only very slightly, as the mixing table in the notebook shows).

# %%
result10 = run_recipe("10")
config11 = load_config(CONFIG_DIR / "ch11_trend_and_carry.yaml")
trend_rules = [r for r in config11.rules if r.rule == "ewmac"]
trend_only = run_backtest(
    config11.with_updates(name="trend_sp500_gas", rules=trend_rules, fdm_table="trend"),
    repo,
)

# %%
rho_ab = trend_only.portfolio_returns.corr(result10.outputs["perc_return_agg"])
s_a = trend_only.stats["aggregate"]["sharpe_ratio"]
s_b = result10.stats["aggregate"]["sharpe_ratio"]
carry_helps = bool(s_b > rho_ab * s_a)
print(f"rho = {rho_ab:.3f}, S_A = {s_a:.4f}, S_B = {s_b:.4f}, threshold = {rho_ab * s_a:.4f}")
carry_helps

# %%
returns = pd.DataFrame(
    {
        "trend only, SP500 + GAS": trend_only.portfolio_returns,
        "10: carry": result10.outputs["perc_return_agg"],
    }
)
_rho_ab = returns["trend only, SP500 + GAS"].corr(returns["10: carry"])
_s_a = trend_only.stats["aggregate"]["sharpe_ratio"]
_s_b = result10.stats["aggregate"]["sharpe_ratio"]
_checks.check_close(rho_ab, _rho_ab, "rho_ab")
_checks.check_true(
    None if carry_helps is None else carry_helps == bool(_s_b > _rho_ab * _s_a),
    "carry_helps",
    "compare S_B with rho_ab times S_A",
)
