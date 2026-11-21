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
# # 03.3 Long and short trend: solutions
#
# Worked answers to the exercises in `03_3_long_short_trend`. Try them yourself first!

# %%
import numpy as np
import pandas as pd
from scipy.stats import linregress

from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.trend import ewmac, trend_filter_position

repo = ParquetRepository()
adjusted = repo.daily_prices("SP500_micro")["adjusted"]
result6 = run_recipe("6")
average = result6.outputs["average_position__sp500"].reindex(adjusted.index)
trend = ewmac(adjusted)

# %% [markdown]
# ## Exercise 1: the long/short position
#
# As in 03.1, the condition is "not negative" so that the `NaN` day keeps $+A$.

# %%
my_long_short = average.where(~(trend < 0), -average)
my_long_short.tail()

# %%
_checks.check_close(
    my_long_short,
    trend_filter_position(adjusted, average, long_short=True),
    "my_long_short",
)

# %% [markdown]
# ## Exercise 2: days short
#
# 3,028 days, about 30% of the history.

# %%
days_short = int((my_long_short < 0).sum())
days_short

# %%
_checks.check_close(
    days_short,
    int((result6.outputs["position__sp500"] < 0).sum()),
    "days_short",
)

# %% [markdown]
# ## Exercise 3: checking the identity
#
# The largest difference is at the level of floating-point rounding, so the identity
# holds.

# %%
def gross_returns(config_name: str) -> pd.Series:
    """Gross daily SP500_micro returns of a recipe config."""
    config = load_config(CONFIG_DIR / config_name)
    result = run_backtest(config.model_copy(update={"costs_enabled": False}), repo)
    return result.instrument_returns["SP500_micro"].reindex(adjusted.index)


gross_bh = gross_returns("ch04_portfolio_buy_and_hold.yaml")
gross_lo = gross_returns("ch05_trend_filter_long_only.yaml")
gross_ls = gross_returns("ch06_trend_filter_long_short.yaml")

# %%
largest_gap = (gross_ls - (2 * gross_lo - gross_bh)).abs().max()
print("largest difference:", largest_gap)
identity_holds = bool(largest_gap < 1e-12)

# %%
_checks.check_true(
    identity_holds,
    "identity_holds",
    "compute (gross_ls - (2 * gross_lo - gross_bh)).abs().max() and compare with 1e-12",
)

# %% [markdown]
# ## Exercise 4: beta of long/short
#
# About 0.2.

# %%
config4 = load_config(CONFIG_DIR / "ch04_portfolio_buy_and_hold.yaml")
bh_portfolio = run_backtest(config4.model_copy(update={"costs_enabled": True}), repo)
both = pd.concat(
    {"ls": result6.outputs["perc_return_agg"], "bh": bh_portfolio.portfolio_returns},
    axis=1,
    sort=True,
).dropna()
ls_net, bh_net = both["ls"], both["bh"]

# %%
covariance = np.cov(ls_net, bh_net)
beta_long_short = covariance[0, 1] / covariance[1, 1]
beta_long_short

# %%
_checks.check_close(
    beta_long_short, linregress(bh_net, ls_net).slope, "beta_long_short"
)
