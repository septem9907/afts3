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
# # 05.5 Normalised and asset-class trend: solutions
#
# Worked answers to the exercises in `05_5_normalised_and_asset_class_trend`. Try them
# yourself first!

# %%
import dataclasses

import numpy as np
import pandas as pd

from afts3.backtest.engine import build_universe, prepare_inputs
from afts3.chapters import CONFIG_DIR
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.prices import asset_class_price, normalised_price, normalised_trend
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import EWMAC_SCALARS
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
CODES = ["SP500_micro", "EUROSTX", "US10", "US2", "GAS_US"]
prices = {code: repo.daily_prices(code) for code in CODES}
vols = {code: blended_vol(p["adjusted"], p["current"]) for code, p in prices.items()}
inputs = {
    code: RuleInputs(p["adjusted"], p["current"], vols[code]) for code, p in prices.items()
}
norm = {code: normalised_price(prices[code]["adjusted"], vols[code]) for code in CODES}
adj = prices["SP500_micro"]["adjusted"]
daily_vol = vols["SP500_micro"].daily_price_terms()
config18 = load_config(CONFIG_DIR / "ch18_asset_class_trend.yaml")
universe = build_universe(config18, prepare_inputs(config18, repo))
class_prices = {
    code: asset_class_price(
        {
            peer: normalised_price(
                universe.members[peer].adjusted_price, universe.members[peer].vol
            )
            for peer in universe.peers(code)
        }
    )
    for code in universe.asset_classes
}


def uncapped(price, vol_estimate, fast_span):
    return (
        ewmac(price, fast_span, 4 * fast_span)
        / vol_estimate.daily_price_terms()
        * EWMAC_SCALARS[fast_span]
    )


# %% [markdown]
# ## Exercise 1: one normalised return
#
# `adj.diff()` is the price change from the previous trading day; divide by the volatility
# of the same day and multiply by 100.

# %%
day = pd.Timestamp("2020-03-16")
norm_return = float(100 * adj.diff().loc[day] / daily_vol.loc[day])
norm_return

# %%
_checks.check_close(norm_return, float(norm["SP500_micro"].diff().loc[day]), "norm_return")

# %% [markdown]
# ## Exercise 2: the class price of two instruments

# %%
def my_class_price(norm_a: pd.Series, norm_b: pd.Series) -> pd.Series:
    side_by_side = pd.concat([norm_a, norm_b], axis=1, sort=True).ffill()
    return side_by_side.diff().mean(axis=1).cumsum()


# %%
my_bond_price = my_class_price(norm["US10"], norm["US2"])
_checks.check_true(
    bool(
        np.allclose(
            np.asarray(my_bond_price, dtype=float),
            class_prices["US10"].reindex(my_bond_price.index),
            equal_nan=True,
        )
        and my_bond_price.index.equals(class_prices["US10"].index)
    ),
    "my_class_price",
    "the union of dates, forward-filled, then diff, row mean, cumsum; skipping NaN in the mean",
)

# %% [markdown]
# ## Exercise 3: how often at the cap?

# %%
raw = ewmac(norm["US2"], 64, 256) / vols["US2"].daily_price_terms() * EWMAC_SCALARS[64]
capped = np.clip(raw.dropna(), -20, 20)
share_at_cap = float((capped.abs() >= 20).mean())
share_at_cap

# %%
_checks.check_close(
    share_at_cap,
    float((normalised_trend(inputs["US2"], 64).dropna().abs() >= 20).mean()),
    "share_at_cap",
)

# %% [markdown]
# ## Exercise 4: predict the size
#
# Normalised price is about (100 / sigma) times the price, so the forecast, divided by sigma
# once more, is about 100 / sigma times the plain forecast.

# %%
predicted_multiple = 100 / float(vols["US10"].daily_price_terms().median())
measured_multiple = float(
    uncapped(norm["US10"], vols["US10"], 64).abs().mean()
    / uncapped(prices["US10"]["adjusted"], vols["US10"], 64).abs().mean()
)
print(predicted_multiple, measured_multiple)

# %%
_us10_measured = float(
    uncapped(norm["US10"], vols["US10"], 64).abs().mean()
    / uncapped(prices["US10"]["adjusted"], vols["US10"], 64).abs().mean()
)
_checks.check_true(
    bool(
        np.isclose(measured_multiple, _us10_measured, rtol=1e-6)
        and 0.5 < predicted_multiple / measured_multiple < 2.0
    ),
    "predicted_multiple and measured_multiple",
    "the measured value is a ratio of two mean absolute forecasts of the same span",
)
