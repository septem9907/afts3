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
# # 05.10 Acceleration: solutions
#
# Worked answers to the exercises in `05_10_acceleration`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.backtest.engine import prepare_inputs
from afts3.chapters import CONFIG_DIR
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.accel import accel
from afts3.forecasts.rules.trend import ewmac, ewmac_forecast
from afts3.forecasts.scaling import EWMAC_SCALARS

repo = ParquetRepository()
config23 = load_config(CONFIG_DIR / "ch23_acceleration.yaml")
inputs = prepare_inputs(config23, repo)
rule_inputs = {c: RuleInputs(i.adjusted, i.current, i.vol) for c, i in inputs.items()}
SPAN32 = 32
scaled32 = (
    ewmac(inputs["SP500_micro"].adjusted, SPAN32, 4 * SPAN32)
    / inputs["SP500_micro"].vol.daily_price_terms()
    * EWMAC_SCALARS[SPAN32]
)
rule32 = accel(rule_inputs["SP500_micro"], SPAN32, 1.98)
rule_forecasts = {
    f"span {s}, scalar {k:.2f}": accel(rule_inputs["SP500_micro"], s, k)
    for s, k in [(16, 1.87), (16, 1.90), (32, 1.98), (64, 2.05)]
}

# %% [markdown]
# ### Exercise 1: the acceleration forecast by hand

# %%
day = pd.Timestamp("2020-06-30")
accel_by_hand = float(np.clip(1.98 * (scaled32.loc[day] - scaled32.shift(32).loc[day]), -20, 20))

# %%
_checks.check_close(
    accel_by_hand,
    float(accel(rule_inputs["SP500_micro"], 32, 1.98).loc[day]),
    "accel_by_hand",
)

# %% [markdown]
# ### Exercise 2: when acceleration and trend disagree

# %%
trend32 = ewmac_forecast(rule_inputs["SP500_micro"], 32)
_s = np.sign(rule32).to_frame("a").join(np.sign(trend32).rename("t"), how="inner").dropna()
disagree_share = float(((_s["a"] * _s["t"]) == -1).mean())
print(disagree_share)

# %%
_both = pd.concat([rule32, trend32], axis=1, keys=["a", "t"]).dropna()
_table = pd.crosstab(np.sign(_both["a"]), np.sign(_both["t"]))
_opposite = sum(int(_table.loc[i, j]) for i, j in [(1, -1), (-1, 1)] if i in _table.index and j in _table.columns)
_checks.check_close(disagree_share, _opposite / len(_both), "disagree_share")

# %% [markdown]
# ### Exercise 3: the saturated original

# %%
capped_orig = accel(rule_inputs["SP500_micro"], 32, 7.27).dropna()
saturated_share = float((capped_orig.abs() >= 20 - 1e-9).mean())
fixed = accel(rule_inputs["SP500_micro"], 32, 1.98).dropna()
fixed_share = float((fixed.abs() >= 20 - 1e-9).mean())
print(saturated_share, fixed_share)

# %%
_d = (scaled32 - scaled32.shift(32)).dropna()
_checks.check_close(saturated_share, float((7.27 * _d).abs().ge(20 - 1e-9).mean()), "saturated_share")
_checks.check_close(fixed_share, float((1.98 * _d).abs().ge(20 - 1e-9).mean()), "fixed_share")

# %% [markdown]
# ### Exercise 4: how much does the duplicate add?

# %%
corr = pd.DataFrame(rule_forecasts).corr()
corr_duplicate = float(corr.loc["span 16, scalar 1.87", "span 16, scalar 1.90"])
corr_far = float(corr.loc["span 16, scalar 1.90", "span 64, scalar 2.05"])
print(corr_duplicate, corr_far)

# %%
def _pair_corr(x, y):
    joint = pd.concat([x, y], axis=1).dropna().to_numpy()
    return float(np.corrcoef(joint[:, 0], joint[:, 1])[0, 1])


_a = accel(rule_inputs["SP500_micro"], 16, 1.87)
_b = accel(rule_inputs["SP500_micro"], 16, 1.90)
_c = accel(rule_inputs["SP500_micro"], 64, 2.05)
_checks.check_close(corr_duplicate, _pair_corr(_a, _b), "corr_duplicate")
_checks.check_close(corr_far, _pair_corr(_b, _c), "corr_far")
