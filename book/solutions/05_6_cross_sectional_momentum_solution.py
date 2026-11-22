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
# # 05.6 Cross-sectional momentum: solutions
#
# Worked answers to the exercises in `05_6_cross_sectional_momentum`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.backtest.engine import build_universe, prepare_inputs
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.prices import (
    asset_class_price,
    normalised_price,
    relative_price,
)

repo = ParquetRepository()
config19 = load_config(CONFIG_DIR / "ch19_cross_sectional_momentum.yaml")
universe = build_universe(config19, prepare_inputs(config19, repo))
CODES = list(universe.members)
norm = {
    code: normalised_price(m.adjusted_price, m.vol) for code, m in universe.members.items()
}
class_prices = {
    code: asset_class_price({peer: norm[peer] for peer in universe.peers(code)})
    for code in CODES
}
rel = {code: relative_price(norm[code], class_prices[code]) for code in CODES}
bt19 = run_recipe("19").backtest

# %% [markdown]
# ## Exercise 1: a relative price by hand
#
# The relative price is the normalised price minus the class price, both on the same day.

# %%
day = pd.Timestamp("2020-03-16")
rel_by_hand = float(norm["EUROSTX"].loc[day] - class_prices["EUROSTX"].loc[day])
rel_by_hand

# %%
_checks.check_close(rel_by_hand, float(rel["EUROSTX"].loc[day]), "rel_by_hand")

# %% [markdown]
# ## Exercise 2: the change of a relative price
#
# For two members, the class moves by the average of the two changes, so US10's relative price
# moves by half of the difference of the two changes.

# %%
change_by_hand = float(
    (norm["US10"].diff().loc[day] - norm["US2"].diff().loc[day]) / 2
)
change_by_hand

# %%
_checks.check_close(change_by_hand, float(rel["US10"].diff().loc[day]), "change_by_hand")

# %% [markdown]
# ## Exercise 3: do the forecasts really mirror each other?

# %%
both = bt19.forecasts[["US10", "US2"]].dropna()
share_opposite = float((np.sign(both["US10"]) == -np.sign(both["US2"])).mean())
share_opposite

# %%
_both = bt19.forecasts[["US10", "US2"]].dropna()
_checks.check_close(
    share_opposite,
    float((np.sign(_both["US10"]) != np.sign(_both["US2"])).mean()),
    "share_opposite",
)

# %% [markdown]
# ## Exercise 4: how much of the class is left?

# %%
class_change = class_prices["US10"].reindex(rel["US10"].index).diff()
corr_rel_class = float(rel["US10"].diff().corr(class_change))
corr_rel_class

# %%
_own = rel["US10"].index
_x = rel["US10"].diff()
_y = class_prices["US10"].reindex(_own).diff()
_ok = _x.notna() & _y.notna()
_checks.check_close(
    corr_rel_class,
    float(np.corrcoef(_x[_ok], _y[_ok])[0, 1]),
    "corr_rel_class",
)
