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
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 03.6 Multiple trend speeds and the FDM
#
# ## Where this comes from
#
# Strategy 9 of AFTS: rather than betting on one trend speed, average the forecasts of
# several (EWMAC 16/64, 32/128 and 64/256), then scale the average back up with a
# **forecast diversification multiplier** (FDM). Carver's `chapter9.py` does this in
# `calculate_combined_ewmac_forecast`; in `afts3` it is `combine_forecasts` with the
# `trend` FDM table, and the strategy is **recipe 9**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 9 (Strategy 9: multiple trend following rules) |
# | Original file | `legacy/afts_original/chapter9.py` (`calculate_combined_ewmac_forecast`, `calculate_position_with_multiple_trend_forecast_applied`) |
# | `afts3` modules | `afts3.forecasts.combine.combine_forecasts`, `afts3.forecasts.scaling` (`get_fdm`, `FDM_TABLES`), `afts3.forecasts.rules.trend.ewmac_forecast` |
# | Recipe id | `9` |

# %% [markdown]
# ## Why this matters
#
# Nobody knows in advance which trend speed will work best over the next decade. Combining
# several is a hedge against picking the wrong one, and the FDM makes sure the combination
# still takes the risk you planned.

# %% [markdown]
# ## Learning objectives
#
# - Explain why combining forecasts of different speeds diversifies, and why it shrinks
#   the combined forecast.
# - Measure the **correlation** of forecasts of different speeds.
# - Derive the FDM $= 1 / \sqrt{w^\top \rho\, w}$ and compute it from data.
# - Compare the result with the book's table value 1.08 for three rules, honestly.
# - Combine forecasts by hand and match `combine_forecasts` and recipe 9.
#
# ## Prerequisites
#
# - Notebook 03.4 (forecasts, scaling and capping) and 03.5 (buffering; recipe 9 is
#   buffered too).
# - Notebook 01.1 (variance).

# %% [markdown]
# ## Intuition first
#
# ### Different speeds see different trends
#
# A fast rule (16/64) reacts within weeks; a slow one (64/256) needs months. They often
# agree, but not always: after a sharp reversal the fast rule flips while the slow one is
# still riding the old trend. Let's look at all three speeds for the S&P 500 in 2018–2020.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.combine import combine_forecasts
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.trend import ewmac_forecast
from afts3.forecasts.scaling import FDM_TABLES, get_fdm
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
SPEEDS = [16, 32, 64]


def speed_forecasts(code: str) -> pd.DataFrame:
    """Capped EWMAC forecasts of one instrument, one column per fast span."""
    prices = repo.daily_prices(code)
    vol = blended_vol(prices["adjusted"], prices["current"])
    inputs = RuleInputs(prices["adjusted"], prices["current"], vol)
    return pd.DataFrame({n: ewmac_forecast(inputs, n) for n in SPEEDS})


forecasts = speed_forecasts("SP500_micro")
ax = forecasts.loc["2018":"2020"].plot(title="SP500_micro forecasts, three speeds")
ax.set_ylabel("forecast")
ax.legend([f"EWMAC {n}/{4 * n}" for n in SPEEDS])
plt.show()

# %% [markdown]
# Mostly the lines move together, but around each turn the fast forecast leads and the
# slow one lags.
#
# ### Averaging shrinks the forecast
#
# When forecasts disagree, their average is smaller than each of them. If they were
# **perfectly correlated** (always moving together) the average would be just as big as
# each one; the less they move together, the more the average shrinks. A shrunken
# forecast means smaller positions, and less risk than we targeted. The **FDM** is the
# factor that scales the average back up so that it again has the size of a single
# forecast. It is the same idea as the instrument diversification multiplier (IDM) for a
# portfolio of instruments (Part II, coming in a later milestone).

# %% [markdown]
# ## The maths, explained
#
# ### Correlation
#
# The **correlation** $\rho_{ij}$ between two series $i$ and $j$ is their covariance
# (notebook 03.3) divided by the product of their standard deviations. It lies between
# $-1$ and $+1$: $+1$ means they move in perfect lockstep, $0$ means no linear
# relationship. With three forecasts we collect all pairs in a **correlation matrix**
# $\rho$ (3 × 3, ones on the diagonal).
#
# ### How big is a weighted average?
#
# Let $f_1, f_2, f_3$ be the forecasts, $w_1, w_2, w_3$ the **forecast weights** (shares
# adding up to 1; here equal, $w_i = 1/3$), and $\bar f = \sum_i w_i f_i$ the combined
# forecast. The variance of a weighted sum is
#
# $$\operatorname{var}(\bar f) = \sum_i \sum_j w_i w_j\, \sigma_i \sigma_j\, \rho_{ij}$$
#
# where $\sigma_i$ is the standard deviation of forecast $i$. Thanks to the scaling of
# 03.4 every forecast has roughly the same size, so set all $\sigma_i = \sigma$:
#
# $$\operatorname{var}(\bar f) = \sigma^2 \sum_i \sum_j w_i w_j \rho_{ij}
#   = \sigma^2\, w^\top \rho\, w$$
#
# ($w^\top \rho\, w$ is the matrix way of writing the double sum; in numpy `w @ rho @ w`.)
# The combined forecast's standard deviation is therefore $\sigma \sqrt{w^\top \rho w}$,
# smaller than $\sigma$ unless every correlation is 1.
#
# ### The FDM
#
# To restore the size of a single forecast, multiply by
#
# $$\text{FDM} = \frac{1}{\sqrt{w^\top \rho\, w}}$$
#
# then cap at ±20 again. Two checks of the formula:
#
# - All correlations 1: $w^\top \rho w = (\sum w_i)^2 = 1$, so FDM = 1 (no diversification).
# - Two rules with correlation 0.9 and equal weights:
#   $w^\top \rho w = \tfrac14 (1 + 1 + 2 \times 0.9) = 0.95$, so FDM $= 1/\sqrt{0.95}
#   \approx 1.026$, close to the book's table value 1.03 for two rules.
#
# Carver's table for trend rules (`FDM_TABLES["trend"]`) gives 1.08 for three rules. It
# was derived from forecasts across many instruments.

# %%
print("trend FDM table:", FDM_TABLES["trend"])

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: how correlated are fast and slow?
#
# `forecasts` holds the SP500_micro forecasts (columns 16, 32 and 64). What is the
# correlation between the fastest (16) and the slowest (64) forecast? Hint:
# `forecasts.corr()` gives the whole matrix (pandas skips missing values).

# %%
corr_16_64 = None  # TODO: correlation between forecasts[16] and forecasts[64]

# %%
_checks.check_close(corr_16_64, forecasts.corr().loc[16, 64], "corr_16_64")

# %% [markdown]
# ### Exercise 2: the FDM for SP500_micro
#
# With equal weights $w = (1/3, 1/3, 1/3)$, compute the FDM from the correlation matrix of
# `forecasts`. Hint: `rho = forecasts.corr().to_numpy()` and `w = np.ones(3) / 3`.

# %%
fdm_sp500 = None  # TODO: 1 / sqrt(w @ rho @ w)

# %%
_rho = forecasts.corr().to_numpy()
_w = np.full(3, 1 / 3)
_checks.check_close(fdm_sp500, 1 / np.sqrt(_w @ _rho @ _w), "fdm_sp500")

# %% [markdown]
# ### Exercise 3: pooling two instruments
#
# One instrument gives a noisy estimate. Stack the forecasts of `SP500_micro` and `US10`
# on top of each other (`pd.concat([forecasts, us10_forecasts])`), compute the correlation
# matrix of the stacked data and the FDM from it.

# %%
us10_forecasts = speed_forecasts("US10")

# %%
fdm_pooled = None  # TODO: FDM from the correlation matrix of both instruments stacked

# %%
_pooled = pd.concat([forecasts, us10_forecasts]).corr().to_numpy()
_checks.check_close(fdm_pooled, 1 / np.sqrt(_w @ _pooled @ _w), "fdm_pooled")

# %%
_us10_rho = us10_forecasts.corr().to_numpy()
_helpers.show_stats(
    {
        "SP500_micro": {"FDM": 1 / np.sqrt(_w @ _rho @ _w)},
        "US10": {"FDM": 1 / np.sqrt(_w @ _us10_rho @ _w)},
        "both, pooled": {"FDM": 1 / np.sqrt(_w @ _pooled @ _w)},
        "book table (3 rules)": {"FDM": get_fdm(3, "trend")},
    }
)

# %% [markdown]
# The estimates land very close to the book's 1.08: about 1.07 for the S&P 500, about
# 1.09 for bonds, and about 1.08 pooled. Do not read too much into the near-perfect match:
#
# - Carver's table comes from many instruments; ours from two. Different instruments give
#   somewhat different correlations, as the two rows show.
# - The correlations are estimated on the full history (in sample).
# - The three speeds are highly correlated (neighbouring speeds about 0.87 to 0.89,
#   fastest with slowest about 0.6), so the FDM is small: combining these three rules diversifies only a
#   little. Combining *different kinds* of rules, such as trend and carry in Part IV,
#   diversifies much more and the FDM is larger.
#
# ### Exercise 4: the combined forecast
#
# Build `my_combined` for SP500_micro: the row-wise mean of the three forecasts
# (`forecasts.mean(axis=1)`), times the table FDM `get_fdm(3, "trend")`, capped at ±20.

# %%
my_combined = None  # TODO: (mean of the three forecasts * FDM) clipped to [-20, 20]

# %%
_checks.check_close(
    my_combined,
    combine_forecasts([forecasts[n] for n in SPEEDS], None, get_fdm(3, "trend")),
    "my_combined",
)

# %% [markdown]
# ## The library way
#
# `combine_forecasts(list_of_forecasts, weights, fdm)` averages (equal weights when
# `weights` is `None`), multiplies by the FDM and caps. In a configuration, list the rules
# and let the engine look up the FDM:
#
# ```yaml
# rules:
#   - {rule: ewmac, fast_span: 16}
#   - {rule: ewmac, fast_span: 32}
#   - {rule: ewmac, fast_span: 64}
# fdm: auto
# fdm_table: trend
# ```
#
# as in `examples/configs/ch09_multiple_trend.yaml` (recipe 9, buffered like recipe 8).

# %%
result9 = run_recipe("9")
recipe_forecast = result9.outputs["forecast__sp500"].reindex(forecasts.index)
combined = combine_forecasts([forecasts[n] for n in SPEEDS], None, get_fdm(3, "trend"))
gap = (combined - recipe_forecast).abs().max()
print("largest difference from recipe 9's forecast:", gap)
print(f"mean |combined forecast|: {combined.abs().mean():.2f}")

# %%
result7, result8 = run_recipe("7"), run_recipe("8")
_helpers.show_stats(
    {
        "EWMAC 64/256 only (recipe 7)": result7.stats["aggregate"],
        "EWMAC 16/64 buffered (recipe 8)": result8.stats["aggregate"],
        "three speeds buffered (recipe 9)": result9.stats["aggregate"],
    }
)

# %% [markdown]
# Honest reading for these two instruments:
#
# - The combination (recipe 9, Sharpe ratio about 0.45) beats the fast rule alone
#   (recipe 8, about 0.34) but not the slow rule alone (recipe 7, about 0.46).
# - That is what diversification promises: not the best result, but protection from
#   picking the worst. In 1982 you could not have known that the slow rule would do best
#   on these markets; Carver's own comment in `chapter9.py` calls the three spans
#   "arbitrary" and notes that in reality you would check costs and turnover.
# - The average absolute combined forecast is below 10 (about 8.6), mostly because, as in
#   03.4, the book's forecast scalars are a little small for these two instruments; the
#   FDM only corrects for the averaging.

# %% [markdown]
# ## Experiment
#
# - Add faster speeds (8 and 4) and compute the FDM for 4 and 5 rules. Compare with
#   `FDM_TABLES["trend"]`.
# - Compute the correlation matrix using only 1982–2000 and only 2001–2022. How stable is
#   the FDM?
# - Give the slow rule more weight, for example $w = (0.2, 0.3, 0.5)$. Recompute the FDM
#   with the same formula, and use
#   `combine_forecasts(..., weights=[0.2, 0.3, 0.5], fdm=...)`.
# - Check that the FDM roughly restores the size: compare the mean absolute value of a
#   single forecast with that of the average before and after multiplying by the FDM.

# %% [markdown]
# ## Pitfalls
#
# - **Forgetting the FDM** leaves the combined forecast too small, so the strategy takes
#   less risk than targeted.
# - **A big FDM from too few data** can make positions too large. Estimates from short or
#   few histories are noisy; a table from many instruments is a sensible default.
# - **Re-capping matters.** The FDM is applied before the ±20 cap, never after.
# - **More rules is not automatically better.** Highly correlated rules add little; each
#   extra rule is another chance to overfit.
# - **Not financial advice.** Paper trade first.

# %% [markdown]
# ## Recap
#
# - Combine forecasts of several speeds with weights; the average is smaller than a single
#   forecast when they are not perfectly correlated.
# - FDM $= 1/\sqrt{w^\top \rho w}$ restores the size; then cap at ±20
#   (`combine_forecasts`).
# - For EWMAC 16, 32 and 64 the FDM estimated from these two instruments is about 1.08,
#   matching the book's table value; the three speeds are highly correlated.
# - Recipe 9 beat the fast rule but not the slow rule on this data: diversification
#   protects, it does not guarantee the best result.
#
# ## Glossary terms
#
# - **Correlation**, **correlation matrix**, **forecast weights**.
# - **Forecast diversification multiplier (FDM)**, **trend speed**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 9 (Strategy 9).
# - Robert Carver, *Systematic Trading* (2015), on forecast weights and diversification
#   multipliers.
# - Next: Part IV, *Carry and combining strategies* (coming in a later milestone).
