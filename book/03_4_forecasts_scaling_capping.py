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
# # 03.4 Forecasts: scaling and capping
#
# ## Where this comes from
#
# Strategy 7 of AFTS: instead of an all-or-nothing filter, size the position by **how
# strong** the trend is. Carver's `chapter7.py` turns the EWMAC into a **forecast**: divide
# by volatility, multiply by a **forecast scalar**, cap at ±20. In `afts3` this is
# `ewmac_forecast` (with `EWMAC_SCALARS` and `cap`), and the strategy is **recipe 7**
# (EWMAC 64/256).
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 7 (Strategy 7: slow trend following with trend strength) |
# | Original file | `legacy/afts_original/chapter7.py` (`calculate_risk_adjusted_forecast_for_ewmac`, `calculate_scaled_forecast_for_ewmac`, `calculate_forecast_for_ewmac`, `calculate_position_with_trend_forecast_applied`) |
# | `afts3` modules | `afts3.forecasts.rules.trend.ewmac_forecast`, `afts3.forecasts.scaling` (`EWMAC_SCALARS`, `cap`), `afts3.risk.sizing.position_from_forecast`, `afts3.forecasts.registry.RuleInputs` |
# | Recipe id | `7` |

# %% [markdown]
# ## Why this matters
#
# A forecast is the common language of every strategy in the rest of the book: trend,
# carry and the rules of Part V all produce one, on the same scale, so they can be
# compared, combined and turned into positions the same way.

# %% [markdown]
# ## Learning objectives
#
# - Explain why the raw EWMAC must be divided by volatility (**risk-adjusted**).
# - Explain the convention that the average absolute forecast is 10, and why forecasts are
#   **capped** at ±20.
# - Turn a forecast into a position: $N_t = F_t \times A_t / 10$.
# - Estimate a forecast scalar from data and compare it with Carver's 4.1 for EWMAC
#   16/64, honestly.
# - Run recipe 7 and read its results.
#
# ## Prerequisites
#
# - Notebook 03.1 (EWMAC) and 03.3 (long/short).
# - Notebook 01.4 (`blended_vol`, `daily_price_terms`).

# %% [markdown]
# ## Intuition first
#
# ### From "which way" to "how much"
#
# The filters of 03.1 and 03.3 only looked at the **sign** of the EWMAC. But a market that
# has been rising steadily for months is a stronger trend than one that just crossed over.
# A **forecast** is a number that says both which way (its sign) and how confident we are
# (its size). We then hold a position in proportion to it.
#
# ### Step 1: make it comparable (risk adjustment)
#
# The EWMAC is in price points. A 50-point gap between the averages means a lot for an
# index at 300 and little for one at 4,000, and means more in a calm market than in a
# storm. Dividing by the instrument's **daily volatility in price points** fixes both: the
# result says "the fast average is this many typical daily moves above the slow one". It is
# a pure number, comparable across instruments and decades.
#
# ### Step 2: put it on a standard scale (forecast scalar)
#
# Carver's convention: a forecast's **average absolute value is 10**. A forecast of +10 is
# an ordinary long, +20 a strong one, +5 a weak one. To get there, multiply the
# risk-adjusted EWMAC by a constant, the **forecast scalar**. For EWMAC 16/64 Carver uses
# 4.1.
#
# Why 10 and not 1? Any number would do; 10 leaves room to talk about "a forecast of 3" or
# "of 15" without decimals. What matters is that the position is the forecast divided by
# 10 times the average position: an average-sized forecast gives the average position,
# so on average you take the risk you targeted in Part I.
#
# ### Step 3: cap it at ±20
#
# Occasionally the risk-adjusted EWMAC is huge (a very smooth, long trend, or volatility
# that has collapsed). Carver caps the forecast at ±20, twice the average. This limits the
# position to twice the average position, so a single rule can never take an extreme bet.
# Carver also argues that very strong trends are not proportionally more likely to
# continue, so little is lost.

# %% [markdown]
# ## The maths, explained
#
# Write $s_t$ for the daily volatility in price points (`vol.daily_price_terms()`,
# $s_t = p_t \sigma_t / 16$; notebook 01.4) and $n$ for the fast span (slow span $4n$).
#
# **Risk-adjusted EWMAC:**
#
# $$R_t = \frac{\text{EWMA}_n(p)_t - \text{EWMA}_{4n}(p)_t}{s_t}$$
#
# **Scaled and capped forecast:**
#
# $$F_t = \max\big(-20,\; \min(20,\; k_n R_t)\big)$$
#
# - $k_n$: the forecast scalar for speed $n$ (`EWMAC_SCALARS[n]`: 4.1 for $n = 16$, 1.91
#   for $n = 64$). Slower rules have larger raw values (the averages drift further apart),
#   so they need smaller scalars.
#
# **Position:**
#
# $$N_t = \frac{F_t \times A_t}{10}$$
#
# **Estimating the scalar.** We want the average of $|k_n R_t|$ to be 10. Since $k_n$ is a
# constant, $\text{mean}|k_n R| = k_n \times \text{mean}|R|$, so
#
# $$k_n = \frac{10}{\text{mean}\,|R_t|}$$
#
# (the average taken before capping). Carver estimated his scalars from many instruments
# over long histories. Using one instrument's whole history is **in sample**: in 1990 you
# could not have known the average of the next 30 years. Here we do it only to see where
# the numbers come from.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the risk-adjusted EWMAC
#
# Build `risk_adjusted`, the EWMAC 16/64 of `SP500_micro` divided by
# `vol.daily_price_terms()`.

# %%
import matplotlib.pyplot as plt
import pandas as pd

from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.trend import ewmac, ewmac_forecast
from afts3.forecasts.scaling import EWMAC_SCALARS, cap
from afts3.risk.sizing import position_from_forecast
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
prices = repo.daily_prices("SP500_micro")
adjusted, current = prices["adjusted"], prices["current"]
vol = blended_vol(adjusted, current)
inputs = RuleInputs(adjusted, current, vol)
print("Carver's scalars:", EWMAC_SCALARS)

# %%
risk_adjusted = None  # TODO: ewmac(adjusted, 16, 64) / daily volatility in price points

# %%
# Reference: scaled by 4.1 and capped, it must equal the library's forecast.
_checks.check_close(
    None if risk_adjusted is None else cap(risk_adjusted * EWMAC_SCALARS[16]),
    ewmac_forecast(inputs, 16),
    "risk_adjusted",
)

# %% [markdown]
# ### Exercise 2: estimate the forecast scalar
#
# Estimate the forecast scalar for EWMAC 16/64 from `SP500_micro`'s whole history: 10
# divided by the mean absolute risk-adjusted EWMAC.

# %%
my_scalar = None  # TODO: 10 / mean of |risk_adjusted|

# %%
_raw = ewmac(adjusted, 16, 64) / vol.daily_price_terms()
_checks.check_close(my_scalar, 10 / _raw.abs().mean(), "my_scalar")

# %% [markdown]
# How does your estimate compare with Carver's 4.1? Run the next cell to see the same
# estimate for every speed and for both instruments.

# %%
rows = {}
for code in ["SP500_micro", "US10"]:
    p = repo.daily_prices(code)
    v = blended_vol(p["adjusted"], p["current"])
    for n in [16, 32, 64]:
        raw = ewmac(p["adjusted"], n, 4 * n) / v.daily_price_terms()
        rows[f"{code}, EWMAC {n}/{4 * n}"] = {
            "estimated scalar": 10 / raw.abs().mean(),
            "Carver's scalar": EWMAC_SCALARS[n],
        }
_helpers.show_stats(rows)

# %% [markdown]
# For EWMAC 16/64 the estimate is about 5.0 for the S&P 500 and about 4.5 for US bonds,
# both **above** Carver's 4.1, and the same is true at the other speeds. Our two
# instruments simply had smaller risk-adjusted EWMACs on average than Carver's large set
# of instruments. Consequences:
#
# - With the book's scalars, the average absolute forecast for these two instruments is
#   below 10 (you will measure it in Exercise 4), so the positions are a little smaller
#   than "average" on average.
# - Should we use our own estimates instead? One option is to keep the book's scalars,
#   which are pooled over many instruments and less noisy; another is to pool your own
#   instruments, estimating only from data available at each date. Fitting a separate
#   scalar per instrument on its full history uses the future and adds noise.
#
# ### Exercise 3: the forecast
#
# Build `my_forecast`: `risk_adjusted` times Carver's scalar `EWMAC_SCALARS[16]`, capped
# at ±20. Hint: `series.clip(-20, 20)`.

# %%
my_forecast = None  # TODO: (risk_adjusted * 4.1) clipped to [-20, 20]

# %%
_checks.check_close(my_forecast, ewmac_forecast(inputs, 16), "my_forecast")

# %% [markdown]
# ### Exercise 4: average size and capping
#
# Using the library forecast `forecast16` below (dropping missing values), compute
#
# - `mean_abs_forecast`: the average absolute forecast, and
# - `frac_capped`: the fraction of days on which the forecast is at the cap ($|F| = 20$).

# %%
forecast16 = ewmac_forecast(inputs, 16).dropna()

# %%
mean_abs_forecast = None  # TODO: mean of |forecast16|
frac_capped = None  # TODO: fraction of days with |forecast16| >= 20

# %%
_checks.check_close(mean_abs_forecast, forecast16.abs().mean(), "mean_abs_forecast")
_checks.check_close(frac_capped, (forecast16.abs() >= 20).mean(), "frac_capped")

# %% [markdown]
# About 8.1 rather than 10 (because 4.1 is smaller than this instrument's own estimate),
# and the cap binds on only about 2% of days.

# %%
ax = forecast16.plot.hist(bins=80)
ax.axvline(20, color="black", linestyle="--")
ax.axvline(-20, color="black", linestyle="--")
ax.set_title("SP500_micro: EWMAC 16/64 forecasts (capped at ±20)")
ax.set_xlabel("forecast")
plt.show()

# %% [markdown]
# The two spikes at ±20 are the capped days. The distribution leans to the right: the
# S&P 500 trended up more often than down.

# %% [markdown]
# ## The library way
#
# `ewmac_forecast(inputs, fast_span)` takes a `RuleInputs` bundle (adjusted price, current
# price and volatility; later rules use more fields) and returns the capped forecast with
# slow span `4 * fast_span`. `position_from_forecast(forecast, average_position)` is
# $F \times A / 10$. Recipe 7 (`examples/configs/ch07_trend_forecast.yaml`) uses the slow
# EWMAC 64/256 on both instruments:

# %%
result7, result6 = run_recipe("7"), run_recipe("6")
forecast7 = result7.outputs["forecast__sp500"].dropna()
position7 = position_from_forecast(
    result7.outputs["forecast__sp500"], result7.outputs["average_position__sp500"]
)
gap = (position7 - result7.outputs["position__sp500"]).abs().max()
print("largest difference from recipe 7's position:", gap)
print(f"mean |forecast| for SP500_micro: {forecast7.abs().mean():.2f}")

# %%
_helpers.show_stats(
    {
        "long/short filter (recipe 6)": result6.stats["aggregate"],
        "trend forecast 64/256 (recipe 7)": result7.stats["aggregate"],
    }
)

# %% [markdown]
# On these two instruments recipe 7 has about the same Sharpe ratio as recipe 6 (both
# about 0.46), with higher volatility, negative skew, fatter tails (larger quantile
# ratios) and a much deeper summed drawdown. It holds bigger positions in strong, smooth
# trends, and those trends sometimes end abruptly. The forecast is not a free upgrade over
# the filter here; its real value shows when rules are combined (notebook 03.6 and Part
# IV), because forecasts of different rules can be averaged and filters cannot.

# %% [markdown]
# ## Experiment
#
# - Estimate the scalar using only data up to 2000 (`_raw.loc[:"2000"]`) and only data
#   after 2000. How stable is it?
# - Pool both instruments: concatenate their risk-adjusted EWMACs (`pd.concat`) before
#   taking the mean absolute value. Where does the pooled estimate land?
# - Change the cap to 10 or 40 with `cap(series, limit)`. How often does it bind?
# - Plot `forecast7` against `result6.outputs["position__sp500"]`. When does recipe 7 hold
#   a bigger position than recipe 6?

# %% [markdown]
# ## Pitfalls
#
# - **Forgetting the risk adjustment.** A raw EWMAC of an index at 4,000 is meaningless
#   next to one of a bond at 110.
# - **Scaling with the full sample.** Estimating a scalar on the same history you then
#   backtest is look-ahead; the effect is small for scalars, but it is a habit to avoid.
# - **Wrong scalar for the speed.** Each speed has its own scalar; reusing 4.1 for EWMAC
#   64/256 would make forecasts about twice too big (Carver's scalar there is 1.91).
# - **Uncapped forecasts** can produce positions many times the average.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Forecast = risk-adjusted EWMAC × forecast scalar, capped at ±20
#   (`ewmac_forecast`).
# - Convention: average |forecast| = 10, so position $= F \times A / 10$ is on average
#   the average position.
# - Scalar estimate: $k = 10 / \text{mean}|R|$. On SP500_micro alone it is about 5.0 for
#   16/64, above Carver's 4.1; the book's values come from many instruments.
# - Recipe 7 (EWMAC 64/256) had a Sharpe ratio similar to recipe 6 on this data.
#
# ## Glossary terms
#
# - **Forecast**, **risk-adjusted EWMAC**, **forecast scalar**, **forecast cap
#   (capping)**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 7 (Strategy 7).
# - Robert Carver, *Systematic Trading* (2015), for the forecast framework in more depth.
# - Next: notebook 03.5, *Buffering: trading less*.
