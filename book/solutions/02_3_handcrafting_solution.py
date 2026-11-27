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
# # 02.3 Handcrafting portfolio weights: solutions
#
# Worked answers to the exercises in `02_3_handcrafting`. Try them yourself first!

# %%
import numpy as np
import pandas as pd
from scipy.cluster import hierarchy as sch
from scipy.spatial.distance import pdist, squareform

from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import diversification_multiplier
from afts3.portfolio.handcrafting import handcraft_weights

repo = ParquetRepository()
returns = repo.example_returns()
corr = returns.corr()

four = ["BUND", "US10", "EDOLLAR", "GOLD"]
corr4 = corr.loc[four, four]
corr4.round(3)

# %% [markdown]
# ## Exercise 1: distance between two rows
#
# About 0.215. The four squared differences are those of the BUND column (0.580 vs
# 0.542), the US10 and EDOLLAR columns (1 vs 0.851 and 0.851 vs 1) and the GOLD column
# (almost equal); the two diagonal terms dominate.

# %%
diff = corr4.loc["US10"] - corr4.loc["EDOLLAR"]
d_us10_edollar = np.sqrt((diff**2).sum())
d_us10_edollar

# %%
_dist4 = pd.DataFrame(squareform(pdist(corr4.to_numpy())), index=four, columns=four)
_checks.check_close(d_us10_edollar, _dist4.loc["US10", "EDOLLAR"], "d_us10_edollar")

# %% [markdown]
# ## Exercise 2: complete linkage
#
# $\max(d_{\text{US10,BUND}}, d_{\text{EDOLLAR,BUND}}) = \max(0.669, 0.702) \approx
# 0.702$.

# %%
d_group_bund = max(_dist4.loc["US10", "BUND"], _dist4.loc["EDOLLAR", "BUND"])
d_group_bund

# %%
_linked4 = sch.linkage(pdist(corr4.to_numpy()), method="complete")
_checks.check_close(d_group_bund, _linked4[1, 2], "d_group_bund")

# %% [markdown]
# ## Exercise 3: the handcrafted weights by hand
#
# GOLD: 1/2. The bonds share the other half: BUND alone gets 1/2 of it (1/4), and US10 and
# EDOLLAR split the last quarter (1/8 each).

# %%
weights4 = {"BUND": 0.25, "US10": 0.125, "EDOLLAR": 0.125, "GOLD": 0.5}

# %%
_hc4 = handcraft_weights(corr4)
_checks.check_close(
    None if weights4 is None else pd.Series(weights4).reindex(four),
    _hc4.reindex(four),
    "weights4",
)

# %% [markdown]
# ## Exercise 4: which is more diversified?
#
# About 1.48 (handcrafted) against 1.41 (equal weights).

# %%
idm_handcrafted = diversification_multiplier(pd.Series(weights4), corr4)
idm_equal = diversification_multiplier(pd.Series(0.25, index=four), corr4)
idm_handcrafted, idm_equal

# %%
_checks.check_close(
    idm_handcrafted, diversification_multiplier(_hc4, corr4), "idm_handcrafted"
)
_checks.check_close(
    idm_equal,
    diversification_multiplier(pd.Series(0.25, index=four), corr4),
    "idm_equal",
)
_checks.check_true(
    None if idm_handcrafted is None or idm_equal is None else idm_handcrafted > idm_equal,
    "handcrafting diversifies more here",
    "equal weights put three quarters of the risk into correlated bonds",
)
