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
# # 05.11 Skew: solutions
#
# Worked answers to the exercises in `05_11_skew`. Try them yourself first!

# %%
import numpy as np
import pandas as pd
from scipy import stats as sps

from afts3.backtest.engine import prepare_inputs
from afts3.chapters import CONFIG_DIR
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.skew import SKEW_SCALARS, skew, skew_raw

repo = ParquetRepository()
config24 = load_config(CONFIG_DIR / "ch24_skew.yaml")
inputs = prepare_inputs(config24, repo)
rule_inputs = {c: RuleInputs(i.adjusted, i.current, i.vol) for c, i in inputs.items()}


def perc_returns(code: str) -> pd.Series:
    """Daily percentage returns: adjusted price change over yesterday's current price."""
    return inputs[code].adjusted.diff() / inputs[code].current.shift(1)


quiet = pd.Series(np.random.default_rng(1).normal(0, 0.001, 60))
after_fall = quiet.copy()
after_fall.iloc[30] = -0.08
after_rise = quiet.copy()
after_rise.iloc[30] = 0.08

# %% [markdown]
# ### Exercise 1: a rolling skew by hand

# %%
day = pd.Timestamp("2020-03-31")
window60 = perc_returns("SP500_micro").loc[:day].iloc[-60:]
n_obs = len(window60)
z = (window60 - window60.mean()) / window60.std(ddof=1)
skew_by_hand = float(n_obs / ((n_obs - 1) * (n_obs - 2)) * (z**3).sum())
print(skew_by_hand)

# %%
_checks.check_close(
    skew_by_hand,
    float(sps.skew(window60.to_numpy(), bias=False)),
    "skew_by_hand",
)

# %% [markdown]
# ### Exercise 2: after a big fall, after a big rise

# %%
raw_after_fall = float(-after_fall.skew())
raw_after_rise = float(-after_rise.skew())
print(raw_after_fall, raw_after_rise)

# %%
_checks.check_close(
    None if raw_after_fall is None or raw_after_rise is None else [raw_after_fall, raw_after_rise],
    [-float(sps.skew(after_fall.to_numpy(), bias=False)), -float(sps.skew(after_rise.to_numpy(), bias=False))],
    "raw_after_fall, raw_after_rise",
)

# %% [markdown]
# ### Exercise 3: noise and horizon

# %%
def sign_changes(h: int) -> int:
    f = skew_raw(inputs["SP500_micro"].adjusted, inputs["SP500_micro"].current, h).dropna()
    return int((np.sign(f) != np.sign(f).shift()).iloc[1:].sum())


change_ratio = sign_changes(60) / sign_changes(240)
print(change_ratio)

# %%
_n = {
    h: int(
        (
            np.sign(skew_raw(inputs["SP500_micro"].adjusted, inputs["SP500_micro"].current, h).dropna()).diff()
            != 0
        ).iloc[1:].sum()
    )
    for h in (60, 240)
}
_checks.check_close(change_ratio, _n[60] / _n[240], "change_ratio")

# %% [markdown]
# ### Exercise 4: the saturated original

# %%
capped = skew(rule_inputs["SP500_micro"], 60, 33.3).dropna()
saturated_share = float((capped.abs() >= 20 - 1e-9).mean())
print(saturated_share)

# %%
_o = skew(rule_inputs["SP500_micro"], 60, 33.3) * SKEW_SCALARS[60]
_checks.check_close(
    saturated_share,
    float((_o.dropna().abs() >= 20 * SKEW_SCALARS[60] - 1e-9).mean()),
    "saturated_share",
)
