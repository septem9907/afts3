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
# # 03.5 Buffering: trading less
#
# ## Where this comes from
#
# Strategy 8 of AFTS: a **faster** trend rule (EWMAC 16/64 as a forecast) that would trade
# a lot, tamed with a **buffer**, or no-trade zone: only trade when the position drifts
# far enough from where it should be. Carver's `chapter8.py` implements the buffer as a
# loop; in `afts3` it is `buffer_position` and the strategy is **recipe 8**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 8 (Strategy 8: fast trend following, long and short, with trading buffer) |
# | Original file | `legacy/afts_original/chapter8.py` (`apply_buffering_to_positions`, `apply_buffer`, `apply_buffer_single_period`) |
# | `afts3` modules | `afts3.trading.buffering.buffer_position`, `afts3.risk.turnover.annual_turnover`, `afts3.config.models.PositionManagement` |
# | Recipe id | `8` |

# %% [markdown]
# ## Why this matters
#
# Every day the ideal position changes a little: prices move, volatility moves, the
# forecast moves. Chasing every small change costs money and adds almost nothing. A
# buffer is the simplest way to cut trading without changing the strategy's idea.

# %% [markdown]
# ## Learning objectives
#
# - Explain the **no-trade zone** and why you trade only to its edge.
# - Implement Carver's buffering loop in Python and match `buffer_position`.
# - Measure how much buffering reduces turnover for recipe 8.
# - Judge honestly how much of recipe 8's improvement comes from saved costs.
#
# ## Prerequisites
#
# - Notebook 03.4 (forecasts and positions) and 03.2 (costs and turnover).
# - Notebook 01.5 (turnover).

# %% [markdown]
# ## Intuition first
#
# ### Small trades are not worth it
#
# Suppose the ideal position yesterday was 40.3 contracts and today it is 40.9. Should you
# buy one contract? The position is a noisy estimate anyway (the forecast and the
# volatility are estimates), and tomorrow it may be 40.2 again. Each trade costs money
# with certainty; the benefit of being exactly at the ideal is tiny.
#
# ### The no-trade zone
#
# Put a band around the ideal (the **optimal**) position, of half-width 10% of the
# average position. As long as what you hold is inside the band, do nothing. When the
# optimal position moves so far that your holding falls outside, trade, but **only to the
# nearest edge** of the band, not all the way to the optimal position. Moving to the edge
# is the smallest trade that puts you back in the zone; if the optimal keeps moving the
# same way you will trade again, and if it turns back you have saved a round trip.
#
# A picture makes it clear. Here is recipe 8's optimal `SP500_micro` position and the
# buffered position actually held, over a few months:

# %%
import matplotlib.pyplot as plt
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

window = slice("2021-01-01", "2021-06-30")
band = 0.1 * average.abs()
fig, ax = plt.subplots()
ax.fill_between(
    optimal.loc[window].index,
    (optimal - band).round().loc[window],
    (optimal + band).round().loc[window],
    alpha=0.2,
    label="no-trade zone (rounded edges)",
)
ax.plot(optimal.loc[window], label="optimal position")
ax.step(
    buffered.loc[window].index,
    buffered.loc[window],
    where="post",
    label="buffered position held",
)
ax.set_ylabel("contracts")
ax.set_title("SP500_micro, recipe 8, first half of 2021")
ax.legend()
plt.show()

# %% [markdown]
# The optimal position wiggles every day; the held position moves only when it reaches an
# edge of the zone, and then only as far as that edge.

# %% [markdown]
# ## The maths, explained
#
# Write $N^*_t$ for the optimal position (forecast × average position / 10, notebook 03.4),
# $A_t$ for the average position and $H_t$ for the position actually held.
#
# **Band half-width:** $B_t = 0.1 \times |A_t|$ (`buffer_fraction`, 10% in the book).
#
# **Band edges, rounded to whole contracts:**
#
# $$U_t = \operatorname{round}(N^*_t + B_t), \qquad L_t = \operatorname{round}(N^*_t - B_t)$$
#
# (missing values are forward-filled first, so a gap in the data keeps the last edges).
#
# **The rule**, applied day by day:
#
# $$H_t = \begin{cases} U_t & \text{if } H_{t-1} > U_t \\ L_t & \text{if } H_{t-1} < L_t
#   \\ H_{t-1} & \text{otherwise} \end{cases}$$
#
# - Each day depends on the day before, so this is a **loop**; it cannot be written as one
#   vectorised pandas expression.
# - The first held position $H_0$ is the first optimal position (forward-filled; 0 if
#   there is none yet). It is not rounded; after that, every move lands on a rounded edge,
#   so the held position is a whole number of contracts.
# - If an edge is `NaN` (before the strategy has data), neither comparison is true and the
#   position stays where it was.
#
# A wider band means fewer trades but a held position further from the optimal one
# (**tracking error**: the gap between what you hold and what you would ideally hold).
# 10% is Carver's default; he discusses other widths in the book.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the band today
#
# How wide is the half-band $B_t$, in contracts, on the last day of the data for
# `SP500_micro`? (Use `average`.)

# %%
half_band_today = None  # TODO: 0.1 * |average position| on the last day

# %%
_checks.check_close(
    half_band_today,
    0.1 * abs(result8.outputs["average_position__sp500"].dropna().iloc[-1]),
    "half_band_today",
)

# %% [markdown]
# About 4 contracts: the position is left alone until the optimal one has moved about 4
# contracts away from it.
#
# ### Exercise 2: the buffering loop
#
# Write `my_buffer(optimal, average, fraction)` that returns the held position as a
# `pd.Series` with the same index as `optimal`, following the rule above. A suggested
# skeleton (replace the `...`):
#
# ```python
# def my_buffer(optimal, average, fraction=0.1):
#     band = average.abs() * fraction
#     upper = (optimal + band).ffill().round().to_numpy()
#     lower = ...
#     first = optimal.ffill().iloc[0]
#     held = 0.0 if np.isnan(first) else float(first)
#     values = [held]
#     for i in range(1, len(optimal)):
#         if held > upper[i]:
#             held = ...
#         elif ...:
#             ...
#         values.append(held)
#     return pd.Series(values, index=optimal.index)
# ```
#
# Then set `my_buffered = my_buffer(optimal, average)`.

# %%
my_buffered = None  # TODO: write my_buffer and apply it to optimal and average

# %%
_checks.check_close(my_buffered, buffer_position(optimal, average, 0.1), "my_buffered")

# %% [markdown]
# ### Exercise 3: turnover with and without the buffer
#
# Below, `unbuffered8` runs recipe 8's configuration with buffering switched off
# (`method: none`). Compute the annual turnover of `SP500_micro` with `annual_turnover`
# (notebook 01.5), measured against the average position:
#
# - `turnover_buffered`: of the buffered position (`buffered`),
# - `turnover_unbuffered`: of the unbuffered position from `unbuffered8`.

# %%
config8 = load_config(CONFIG_DIR / "ch08_fast_trend_buffering.yaml")
no_buffer = config8.position_management.model_copy(update={"method": "none"})
unbuffered8 = run_backtest(
    config8.model_copy(update={"position_management": no_buffer}), repo
)
unbuffered_position = unbuffered8.traded_positions["SP500_micro"].reindex(index)

# %%
turnover_buffered = None  # TODO: annual_turnover(buffered, average)
turnover_unbuffered = None  # TODO: annual_turnover(unbuffered_position, average)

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
# ### Exercise 4: how much less trading?
#
# By what fraction does the buffer cut turnover? (`1 - buffered / unbuffered`; 0.25 would
# mean a quarter less trading.)

# %%
turnover_cut = None  # TODO: 1 - turnover_buffered / turnover_unbuffered

# %%
_tb = annual_turnover(buffered, average)
_tu = annual_turnover(unbuffered_position, average)
_checks.check_close(turnover_cut, 1 - _tb / _tu, "turnover_cut")

# %% [markdown]
# Roughly 30% less trading (from about 16 to about 11 times the average position a year).
# Note how much faster this rule trades than the slow filters of 03.1–03.3 (turnover
# around 8 to 14).

# %% [markdown]
# ## The library way
#
# `buffer_position(optimal, average_position, buffer_fraction=0.10)` is the loop above.
# In a configuration it is switched on with
#
# ```yaml
# position_management: {method: buffering, buffer_fraction: 0.1}
# ```
#
# as in `examples/configs/ch08_fast_trend_buffering.yaml`. The recipe output
# `position__…` is the optimal position and `buffered_position__…` the one traded.
#
# Did buffering pay? Compare recipe 8 with and without the buffer, before and after costs,
# for the two-instrument portfolio:

# %%
gross8 = run_backtest(config8.model_copy(update={"costs_enabled": False}), repo)
gross_unbuffered8 = run_backtest(
    config8.model_copy(update={"costs_enabled": False, "position_management": no_buffer}),
    repo,
)
comparison = {
    "buffered (recipe 8)": {
        "gross ann_mean": gross8.stats["aggregate"]["ann_mean"],
        "net ann_mean": result8.stats["aggregate"]["ann_mean"],
        "net sharpe": result8.stats["aggregate"]["sharpe_ratio"],
    },
    "unbuffered": {
        "gross ann_mean": gross_unbuffered8.stats["aggregate"]["ann_mean"],
        "net ann_mean": unbuffered8.stats["aggregate"]["ann_mean"],
        "net sharpe": unbuffered8.stats["aggregate"]["sharpe_ratio"],
    },
}
table = pd.DataFrame.from_dict(comparison, orient="index")
table["cost drag"] = table["gross ann_mean"] - table["net ann_mean"]
table.round(5)

# %% [markdown]
# Read this carefully:
#
# - The buffer **does** cut costs: the cost drag falls from about 0.19% to about 0.13% a
#   year, in line with the lower turnover.
# - But the buffered version also has a higher **gross** return (by about 0.3% a year),
#   which has nothing to do with costs: holding a slightly different position changed
#   which price moves it caught. That part is luck in this particular history, and it is
#   larger than the cost saving. Do not credit the whole Sharpe ratio improvement to the
#   buffer.
# - Costs are small here because these two markets are cheap to trade and the cost model
#   leaves out rolls and slippage (notebook 03.2). For expensive instruments the saving
#   matters much more.
#
# Also look at the instruments separately (`result8.stats["sp500"]`): this fast rule made
# almost nothing on the S&P 500 over the period, while the slow rules of 03.1–03.4 did
# better. Faster is not better by default.

# %% [markdown]
# ## Experiment
#
# - Try `buffer_fraction` of 0.05, 0.2 and 0.5 (`no_buffer`-style copies with
#   `{"method": "buffering", "buffer_fraction": ...}`). Plot turnover and net Sharpe ratio
#   against the fraction.
# - Apply buffering to the slow recipe 7 (EWMAC 64/256). Does it cut turnover by as much?
# - Plot `optimal - buffered` (the tracking error) over the whole history. How large is it
#   typically, in contracts and as a fraction of the average position?
# - For `US10` the average position is only about 16 contracts, so the half-band is about
#   1.6 contracts before rounding. What does rounding the edges do to such a narrow band?

# %% [markdown]
# ## Pitfalls
#
# - **Trading to the optimal position instead of the edge** throws away most of the
#   benefit: you would trade a big chunk every time you leave the zone.
# - **Updating config sections with plain dicts.** `config.model_copy(update=...)` does
#   not re-validate, so `update={"position_management": {"method": "none"}}` leaves a dict
#   where the engine expects a `PositionManagement` object and fails. Copy the section
#   itself, as above, or build a new config with `StrategyConfig.model_validate`.
# - **Crediting luck to the buffer.** Compare gross returns too, not just net.
# - **A band that is too wide** lets the position drift far from the strategy's intent
#   (tracking error); too narrow and it does nothing.
# - **Not financial advice.** Paper trade first.

# %% [markdown]
# ## Recap
#
# - No-trade zone: optimal ± 10% of the average position, edges rounded; trade only when
#   the held position leaves the zone, and only to the nearest edge (`buffer_position`).
# - The rule depends on yesterday's holding, so it is a loop.
# - In recipe 8 the buffer cut turnover by roughly 30% and the cost drag by about a third.
# - On this data part of recipe 8's better Sharpe ratio with buffering is luck in gross
#   returns, not saved costs.
#
# ## Glossary terms
#
# - **Buffer (no-trade zone)**, **optimal position**, **tracking error**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 8 (Strategy 8).
# - Next: notebook 03.6, *Multiple trend speeds and the FDM*.
