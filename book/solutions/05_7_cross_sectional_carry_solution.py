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
# # 05.7 Cross-sectional carry: solutions
#
# Worked answers to the exercises in `05_7_cross_sectional_carry`. Try them yourself first!

# %%
import dataclasses

import numpy as np
import pandas as pd

from afts3.backtest.engine import build_universe, prepare_inputs
from afts3.chapters import CONFIG_DIR
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.carry import carry_forecast, smoothed_carry
from afts3.forecasts.rules.cross_sectional import (
    cross_sectional_carry,
    median_class_carry,
)

repo = ParquetRepository()
config20 = load_config(CONFIG_DIR / "ch20_cross_sectional_carry.yaml")
universe = build_universe(config20, prepare_inputs(config20, repo))
CODES = list(universe.members)
SPAN = 90
carry_f = {code: carry_forecast(universe.members[code], SPAN) for code in CODES}
rule_out = {
    code: cross_sectional_carry(
        dataclasses.replace(universe.members[code], universe=universe, code=code), SPAN
    )
    for code in CODES
}


def relative_carry_candidate(code: str, span: int = SPAN, scalar: float = 50.0) -> pd.Series:
    """50 x (own smoothed vol-adjusted carry - class median of the same), zeros -> NaN."""

    def smoothed(peer: str) -> pd.Series:
        member = universe.members[peer]
        return smoothed_carry(member.carry, member.vol, span)

    own = smoothed(code)
    median = pd.concat([smoothed(p) for p in universe.peers(code)], axis=1).median(axis=1)
    relative = own - median.reindex(own.index).ffill()
    return scalar * relative.mask(relative == 0, np.nan)


scale_table = pd.DataFrame(
    {
        "original": {c: rule_out[c].abs().mean() for c in CODES},
        "candidate": {c: relative_carry_candidate(c).abs().mean() for c in CODES},
    }
)

# %% [markdown]
# ## Exercise 1: a median class carry by hand

# %%
day = pd.Timestamp("2020-03-16")
median_by_hand = float(
    np.median([carry_f["SP500_micro"].loc[day], carry_f["EUROSTX"].loc[day]])
)
median_by_hand

# %%
_checks.check_close(
    median_by_hand,
    float(median_class_carry(universe, "SP500_micro", SPAN).loc[day]),
    "median_by_hand",
)

# %% [markdown]
# ## Exercise 2: the two-member shortcut

# %%
shortcut_value = float(25 * (carry_f["SP500_micro"].loc[day] - carry_f["EUROSTX"].loc[day]))
shortcut_value

# %%
_checks.check_close(shortcut_value, float(rule_out["SP500_micro"].loc[day]), "shortcut_value")

# %% [markdown]
# ## Exercise 3: the candidate's scale
#
# The class median of two smoothed carries is their mean; the difference is then taken,
# multiplied by 50, zeros dropped, and the absolute values averaged.

# %%
member_us2, member_us10 = universe.members["US2"], universe.members["US10"]
s_us2 = smoothed_carry(member_us2.carry, member_us2.vol, SPAN)
s_us10 = smoothed_carry(member_us10.carry, member_us10.vol, SPAN)
median_bonds = pd.concat([s_us2, s_us10], axis=1).median(axis=1)
difference = s_us2 - median_bonds.reindex(s_us2.index).ffill()
difference = difference.mask(difference == 0, np.nan)
candidate_to_original_us2 = float(
    (50 * difference).abs().mean() / rule_out["US2"].abs().mean()
)
candidate_to_original_us2

# %%
_checks.check_close(
    candidate_to_original_us2,
    float(scale_table.loc["US2", "candidate"] / scale_table.loc["US2", "original"]),
    "candidate_to_original_us2",
)

# %% [markdown]
# ## Exercise 4: days lost to the cap

# %%
both_dates = carry_f["US10"].dropna().index.intersection(carry_f["US2"].dropna().index)
a, b = carry_f["US10"].loc[both_dates], carry_f["US2"].loc[both_dates]
share_both_capped = float(
    (((a >= 20 - 1e-9) & (b >= 20 - 1e-9)) | ((a <= -20 + 1e-9) & (b <= -20 + 1e-9))).mean()
)
share_both_capped

# %%
_dates = carry_f["US10"].dropna().index.intersection(carry_f["US2"].dropna().index)
_checks.check_close(
    share_both_capped,
    1 - int(rule_out["US10"].reindex(_dates).notna().sum()) / len(_dates),
    "share_both_capped",
)
