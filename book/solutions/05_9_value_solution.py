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
# # 05.9 Value: solutions
#
# Worked answers to the exercises in `05_9_value`. Try them yourself first!

# %%
import dataclasses

import numpy as np
import pandas as pd

from afts3.backtest.engine import build_universe, prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR
from afts3.config.models import load_config
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.prices import (
    asset_class_price,
    normalised_price,
    relative_price,
)
from afts3.forecasts.rules.value import VALUE_SCALAR, value, value_raw

repo = ParquetRepository()
config22 = load_config(CONFIG_DIR / "ch22_value.yaml")
universe = build_universe(config22, prepare_inputs(config22, repo))
CODES = list(universe.members)
norm = {
    code: normalised_price(m.adjusted_price, m.vol) for code, m in universe.members.items()
}
rel = {
    code: relative_price(
        norm[code], asset_class_price({p: norm[p] for p in universe.peers(code)})
    )
    for code in CODES
}
value_f = {
    code: value(dataclasses.replace(universe.members[code], universe=universe, code=code))
    for code in CODES
}
inputs_us10 = dataclasses.replace(universe.members["US10"], universe=universe, code="US10")
D = BUSINESS_DAYS_IN_YEAR * 5
bt_original = run_backtest(
    config22.with_updates(
        name="value_variant",
        rules=[{"rule": "value", "horizon_years": 5, "smooth": 65, "scalar": VALUE_SCALAR**2}],
    ),
    repo,
)

# %% [markdown]
# ## Exercise 1: the outperformance on one day

# %%
day = pd.Timestamp("2020-03-16")
r10 = rel["US10"]
outperf = float((r10.loc[day] - r10.shift(D).loc[day]) / D)
outperf

# %%
_checks.check_close(
    outperf,
    float(-value_raw(rel["US10"], 5, smooth=1).loc[day]),
    "outperf",
)

# %% [markdown]
# ## Exercise 2: history lost

# %%
first_price = universe.members["SP500_micro"].adjusted_price.index[0]
first_forecast = value_f["SP500_micro"].first_valid_index()
years_without_forecast = (first_forecast - first_price).days / 365.25
years_without_forecast

# %%
_first = universe.members["SP500_micro"].adjusted_price.index[0]
_checks.check_close(
    years_without_forecast,
    (value_f["SP500_micro"].dropna().index[0] - _first).days / 365.25,
    "years_without_forecast",
)

# %% [markdown]
# ## Exercise 3: reproduce the original for US10
#
# `ewm(32, ...)` is a centre of mass of 32 (BUG-019); the scalar is applied twice (BUG-017).

# %%
def original_output(code: str) -> pd.Series:
    r = rel[code]
    drift = -(r - r.shift(D)) / D
    return drift.ewm(32, min_periods=1).mean() * VALUE_SCALAR * VALUE_SCALAR


original_mean_abs = float(original_output("US10").abs().mean())
original_mean_abs

# %%
_checks.check_close(
    original_mean_abs,
    float(value(inputs_us10, smooth=65, scalar=VALUE_SCALAR**2).abs().mean()),
    "original_mean_abs",
)

# %% [markdown]
# ## Exercise 4: the original saturates

# %%
us2_original = original_output("US2").dropna()
share_at_cap = float((us2_original.abs() >= 20 - 1e-9).mean())
share_at_cap

# %%
_checks.check_close(
    share_at_cap,
    float((bt_original.forecasts["US2"].dropna().abs() >= 20 - 1e-9).mean()),
    "share_at_cap",
)
