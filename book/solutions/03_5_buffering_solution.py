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
# # 03.5 Buffering: trading less: solutions
#
# Worked answers to the exercises in `03_5_buffering`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.risk.turnover import annual_turnover
from afts3.trading.buffering import buffer_position

repo = ParquetRepository()
index = repo.daily_prices("SP500_micro").index
result8 = run_recipe("8")
optimal = result8.outputs["position__sp500"].reindex(index)
average = result8.outputs["average_position__sp500"].reindex(index)
buffered = result8.outputs["buffered_position__sp500"].reindex(index)

# %% [markdown]
# ## Exercise 1: the band today
#
# About 4.1 contracts.

# %%
half_band_today = 0.1 * abs(average.dropna().iloc[-1])
half_band_today

# %%
_checks.check_close(
    half_band_today,
    0.1 * abs(result8.outputs["average_position__sp500"].dropna().iloc[-1]),
    "half_band_today",
)

# %% [markdown]
# ## Exercise 2: the buffering loop
#
# Comparisons with `NaN` are always false, so a `NaN` edge leaves the position unchanged
# without any special code.

# %%
def my_buffer(optimal, average, fraction=0.1):
    band = average.abs() * fraction
    upper = (optimal + band).ffill().round().to_numpy()
    lower = (optimal - band).ffill().round().to_numpy()
    first = optimal.ffill().iloc[0]
    held = 0.0 if np.isnan(first) else float(first)
    values = [held]
    for i in range(1, len(optimal)):
        if held > upper[i]:
            held = upper[i]
        elif held < lower[i]:
            held = lower[i]
        values.append(held)
    return pd.Series(values, index=optimal.index)


my_buffered = my_buffer(optimal, average)
my_buffered.tail()

# %%
_checks.check_close(my_buffered, buffer_position(optimal, average, 0.1), "my_buffered")

# %% [markdown]
# ## Exercise 3: turnover with and without the buffer
#
# About 11 with the buffer and about 16 without.

# %%
config8 = load_config(CONFIG_DIR / "ch08_fast_trend_buffering.yaml")
no_buffer = config8.position_management.model_copy(update={"method": "none"})
unbuffered8 = run_backtest(
    config8.model_copy(update={"position_management": no_buffer}), repo
)
unbuffered_position = unbuffered8.traded_positions["SP500_micro"].reindex(index)

# %%
turnover_buffered = annual_turnover(buffered, average)
turnover_unbuffered = annual_turnover(unbuffered_position, average)
print(turnover_buffered, turnover_unbuffered)

# %%
_checks.check_close(
    turnover_buffered,
    annual_turnover(result8.outputs["buffered_position__sp500"].reindex(index), average),
    "turnover_buffered",
)
_checks.check_close(
    turnover_unbuffered,
    annual_turnover(result8.outputs["position__sp500"].reindex(index), average),
    "turnover_unbuffered",
)

# %% [markdown]
# ## Exercise 4: how much less trading?
#
# About 0.31: the buffer cuts turnover by roughly 30%.

# %%
turnover_cut = 1 - turnover_buffered / turnover_unbuffered
turnover_cut

# %%
_tb = annual_turnover(buffered, average)
_tu = annual_turnover(unbuffered_position, average)
_checks.check_close(turnover_cut, 1 - _tb / _tu, "turnover_cut")
