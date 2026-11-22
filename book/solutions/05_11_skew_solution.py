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
raw_quiet = float(-quiet.skew())
print(raw_after_fall, raw_after_rise, raw_quiet)

# %%
_n_obs = len(after_fall)
_ok = (
    None
    if raw_after_fall is None or raw_after_rise is None or raw_quiet is None
    else bool(
        0.9 * np.sqrt(_n_obs) < raw_after_fall < np.sqrt(_n_obs)
        and 0.9 * np.sqrt(_n_obs) < -raw_after_rise < np.sqrt(_n_obs)
    )
)
_checks.check_true(
    _ok,
    "raw_after_fall, raw_after_rise",
    "check the sign of each, and the size of one extreme day among 60",
)
_checks.check_close(raw_quiet, -float(sps.skew(quiet.to_numpy(), bias=False)), "raw_quiet")

# %% [markdown]
# ### Exercise 3: noise and horizon

# %%
def sign_changes(h: int) -> int:
    f = skew_raw(inputs["SP500_micro"].adjusted, inputs["SP500_micro"].current, h).dropna()
    return int((np.sign(f) != np.sign(f).shift()).iloc[1:].sum())


flips_60, flips_240 = sign_changes(60), sign_changes(240)
print(flips_60, flips_240, flips_60 / flips_240)

# %%
def _flips(h: int) -> int:
    f = skew_raw(inputs["SP500_micro"].adjusted, inputs["SP500_micro"].current, h).dropna()
    s = np.signbit(f.to_numpy())
    return int((s[1:] != s[:-1]).sum())


_checks.check_close(flips_60, _flips(60), "flips_60")
_checks.check_close(flips_240, _flips(240), "flips_240")

# %% [markdown]
# ### Exercise 4: the saturated original

# %%
raw240 = skew_raw(inputs["SP500_micro"].adjusted, inputs["SP500_micro"].current, 240).dropna()
share_default = float((33.3 * raw240).abs().ge(20 - 1e-9).mean())
share_table = float((SKEW_SCALARS[240] * raw240).abs().ge(20 - 1e-9).mean())
print(share_default, share_table)

# %%
_at_cap = lambda scalar: float(  # noqa: E731
    skew(rule_inputs["SP500_micro"], horizon=240, scalar=scalar).dropna().abs().ge(20 - 1e-9).mean()
)
_checks.check_close(share_default, _at_cap(33.3), "share_default")
_checks.check_close(share_table, _at_cap(SKEW_SCALARS[240]), "share_table")
