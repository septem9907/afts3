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
# # 05.8 Breakout: solutions
#
# Worked answers to the exercises in `05_8_breakout`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.backtest.engine import prepare_inputs
from afts3.chapters import CONFIG_DIR
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.breakout import BREAKOUT_SCALARS, breakout, breakout_raw

repo = ParquetRepository()
config21 = load_config(CONFIG_DIR / "ch21_breakout.yaml")
inputs = prepare_inputs(config21, repo)
CODES = list(inputs)
rule_inputs = {c: RuleInputs(i.adjusted, i.current, i.vol) for c, i in inputs.items()}
HORIZONS = list(BREAKOUT_SCALARS)
fcst = {hz: breakout(rule_inputs["SP500_micro"], hz) for hz in HORIZONS}

# %% [markdown]
# ## Exercise 1: a channel position by hand

# %%
adjusted = inputs["SP500_micro"].adjusted
day = pd.Timestamp("2020-03-16")
last4 = adjusted.loc[:day].iloc[-4:]
top, bottom = last4.max(), last4.min()
by_hand = float(40 * (last4.iloc[-1] - (top + bottom) / 2) / (top - bottom))
by_hand

# %%
_checks.check_close(by_hand, float(breakout_raw(adjusted, 4).loc[day]), "by_hand")

# %% [markdown]
# ## Exercise 2: a breakout for one horizon

# %%
def my_breakout(price: pd.Series, horizon: int, scalar: float) -> pd.Series:
    top = price.rolling(horizon, min_periods=1).max()
    bottom = price.rolling(horizon, min_periods=1).min()
    position = 40 * (price - (top + bottom) / 2) / (top - bottom)
    return position.ewm(span=int(np.ceil(horizon / 4))).mean() * scalar


us10_adjusted = inputs["US10"].adjusted
mean_abs_h80 = float(my_breakout(us10_adjusted, 80, BREAKOUT_SCALARS[80]).abs().mean())
mean_abs_h80

# %%
_checks.check_close(
    mean_abs_h80,
    float(breakout(rule_inputs["US10"], 80).abs().mean()),
    "mean_abs_h80",
)

# %% [markdown]
# ## Exercise 3: the largest forecast a rule can give
#
# The unscaled value lies in [-20, +20] and the horizon-160 scalar is 0.74, so the bound
# is 20 times the scalar.

# %%
largest_h160 = 20 * BREAKOUT_SCALARS[160]
largest_h160

# %%
_checks.check_close(
    largest_h160,
    max(float(breakout(rule_inputs[c], 160).abs().max()) for c in CODES),
    "largest_h160",
)

# %% [markdown]
# ## Exercise 4: fast against slow

# %%
fast, slow = fcst[10], fcst[320]
both = pd.concat([fast, slow], axis=1, keys=["fast", "slow"]).dropna()
disagree = float((np.sign(both["fast"]) * np.sign(both["slow"]) < 0).mean())
disagree

# %%
_both = pd.concat([fcst[10], fcst[320]], axis=1, keys=["fast", "slow"]).dropna()
_checks.check_close(
    disagree,
    float(
        (
            ((_both["fast"] > 0) & (_both["slow"] < 0))
            | ((_both["fast"] < 0) & (_both["slow"] > 0))
        ).mean()
    ),
    "disagree",
)
