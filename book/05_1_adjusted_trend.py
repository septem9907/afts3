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
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 05.1 Adjusted trend
#
# ## Where this comes from
#
# Part V of AFTS is about *improving forecasts*. Chapter 12 starts with trend following
# itself. In 03.6 we used three speeds (EWMAC 16, 32, 64). Carver's chapter 12 adds the
# three faster speeds, 2, 4 and 8, for six in all, and treats the fastest and the
# slowest differently from the middle ones (the code does not say why; this notebook
# offers a reading of the evidence, not Carver's reasoning):
#
# - **span 2**: a **double-V** transform that *reduces* very large forecasts;
# - **spans 4 and 64**: a **×1.25 rescale** with a lower cap of ±18.75;
# - **spans 8, 16, 32**: the usual cap at ±20.
#
# The six forecasts are averaged with the **trend FDM table** (1.26 for six rules). In
# `afts3` the rule is `adjusted_trend` (with helpers `double_v` and `scale_and_cap`) and
# the strategy is **recipe 12**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 12 (adjusted trend) |
# | Original file | `legacy/afts_original/chapter12.py` (`calculate_forecast_for_ewmac_and_adjustment`, `double_v`, `scale_and_cap`) |
# | `afts3` modules | `afts3.forecasts.rules.trend` (`adjusted_trend`, `double_v`, `scale_and_cap`, `ewmac`), `afts3.forecasts.scaling` (`FDM_TABLES`, `get_fdm`, `EWMAC_SCALARS`), `afts3.backtest.engine.run_backtest` |
# | Recipe id | `12` (config `examples/configs/ch12_adjusted_trend.yaml`) |
# | Bug-log entries | [BUG-003](../docs/bug-log.md), [NOTE-008](../docs/bug-log.md), [NOTE-010](../docs/bug-log.md) |
#
# One thing to know: the original `chapter12.py` **did not run** as published. Three calls
# passed a keyword argument (`current_prices=`) that the functions do not accept (BUG-003).
# We fixed that by dropping the unused arguments; it changes no result. It is a reminder
# that code from a book is not guaranteed to run, and that ported code needs its own
# tests.

# %% [markdown]
# ## Why this matters
#
# A trend rule's forecast is a *signal strength*. We have been treating "more is better":
# the bigger the forecast, the bigger the position. That is the right default, but it
# need not be true at every size and for every speed. A very fast rule, after a big price
# jump, may be signalling that the jump is about to be given back. This notebook shows
# how to look at that question, how one transform deals with it, and how to be honest about
# how much a two-instrument backtest can tell us.

# %% [markdown]
# ## Learning objectives
#
# - Group forecasts by size and look at what price moves follow each group.
# - Explain what a **double-V** does, and why it zeroes extreme forecasts of the
#   fastest rule.
# - Explain the **×1.25 rescale** with an 18.75 cap, and measure its effect on
#   the average forecast size.
# - Implement `double_v` yourself and spot the boundary quirk at exactly +20 (NOTE-008).
# - Look up the **trend FDM table** and compare it with the combined table (NOTE-010).
# - Compare recipe 12 with the same six plain EWMAC rules.
#
# ## Prerequisites
#
# - Notebook 03.4 (EWMAC forecast, scalars, capping) and 03.6 (multiple speeds, FDM).
# - Notebook 04.2 (combining forecasts, Sharpe ratio).

# %% [markdown]
# ## Intuition first
#
# ### What does a big forecast really predict?
#
# For a rule to be useful, bigger forecasts should be followed by *better* subsequent
# moves. Let us test that. For each day we take the uncapped EWMAC forecast (scaled
# but not clipped), and record what the price did over the **next five days**, measured
# in units of the instrument's daily volatility (so the S&P 500 and bonds are
# comparable). We put forecasts into buckets (below −20, −20 to −10, ..., above +20) and
# average the following five-day move in each bucket. A trend rule wants this average to
# rise from left to right.
#
# Two honest warnings. The 5-day windows overlap, so the observations are not
# independent; and we only have two instruments. Treat the table as an illustration.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.trend import (
    adjusted_trend,
    double_v,
    ewmac,
    ewmac_forecast,
    scale_and_cap,
)
from afts3.forecasts.scaling import EWMAC_SCALARS, FDM_TABLES, cap, get_fdm
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
CODES = ["SP500_micro", "US10"]
SPANS = [2, 4, 8, 16, 32, 64]
prices = {code: repo.daily_prices(code) for code in CODES}
vols = {
    code: blended_vol(p["adjusted"], p["current"]) for code, p in prices.items()
}
inputs = {
    code: RuleInputs(p["adjusted"], p["current"], vols[code], None)
    for code, p in prices.items()
}


def scaled_forecast(code: str, span: int) -> pd.Series:
    """EWMAC forecast scaled by the book's scalar but not capped or adjusted."""
    raw = ewmac(prices[code]["adjusted"], span, 4 * span)
    return raw / vols[code].daily_price_terms() * EWMAC_SCALARS[span]


def forward_move(code: str, days: int = 5) -> pd.Series:
    """Price change over the next `days` days, in units of daily price volatility."""
    adjusted = prices[code]["adjusted"]
    return (adjusted.shift(-days) - adjusted) / vols[code].daily_price_terms()


BINS = [-np.inf, -20, -10, 0, 10, 20, np.inf]
LABELS = ["below -20", "-20 to -10", "-10 to 0", "0 to 10", "10 to 20", "above 20"]
pieces = []
for code in CODES:
    for span in (2, 16):
        frame = pd.DataFrame(
            {"forecast": scaled_forecast(code, span), "next5": forward_move(code)}
        ).dropna()
        frame["span"] = span
        pieces.append(frame)
pooled = pd.concat(pieces)
pooled["bucket"] = pd.cut(pooled["forecast"], BINS, labels=LABELS)
by_bucket = pooled.groupby(["span", "bucket"], observed=True)["next5"].agg(
    ["mean", "count"]
)
by_bucket.unstack("span").round(3)

# %% [markdown]
# Read the table down each column. (All the averages tend to be positive because both
# markets drifted upwards over the sample; what matters is how they change with the
# forecast.) For span 16 the middle buckets rise with the
# forecast as a trend rule hopes, but the most extreme bucket ("above 20") falls back:
# the very biggest forecasts are not followed by the biggest moves, and the most negative
# bucket is followed by the highest average of all. For span 2 the
# picture is even less friendly: the average following move is *not* higher for
# bigger positive forecasts (it is lower for "10 to 20" than for "0 to 10"), and the most negative bucket ("below -20") is followed by a
# higher average than the neighbouring ones. In other words, at extreme readings the
# fastest rule looks more like a *reversal* signal than a trend signal. (Remember, the
# counts are in the table: some buckets have only a few hundred observations, and
# the 5-day windows overlap, so the pattern is suggestive, not proven.)
#
# What we measured: in this sample, at extreme readings the fastest rule's forecasts are
# not followed by the biggest moves in the same direction. One plausible reading (an
# inference; the code and the bug log do not document the reason) is that a huge 2-day
# forecast means the price has just jumped, and short-term jumps often partly reverse. The
# chapter's adjustment is consistent with that reading: it stops leaning on the extreme
# forecast.

# %% [markdown]
# ## The maths, explained
#
# ### The raw forecast again
#
# For span $n$ the raw EWMAC is the fast average (span $n$) minus the slow average (span
# $4n$), divided by the daily price volatility $\sigma_p$, then multiplied by the book's
# **forecast scalar** $s_n$ (03.4). In the code: `ewmac(price, n, 4n) / daily_price_vol *
# EWMAC_SCALARS[n]`. For span 2 the scalar is 12.1: the fast and slow averages with spans
# 2 and 8 are so close that their gap is tiny and needs a big multiplier to average a
# forecast size of about 10.

# %%
print(EWMAC_SCALARS)

# %% [markdown]
# ### The double-V (span 2)
#
# Call the scaled span-2 forecast $f$. The **double-V** transform $g(f)$ is piecewise
# linear:
#
# $$g(f) = \begin{cases}
# 0 & f < -20 \\
# -2f - 40 & -20 \le f < -10 \\
# 2f & -10 \le f < 10 \\
# -2f + 40 & 10 \le f < 20 \\
# 0 & f > 20
# \end{cases}$$
#
# - Between −10 and +10 it *doubles* the forecast: the fastest rule is made twice as
#   sensitive near zero.
# - At $f = 10$ it reaches 20 (the full cap), then *comes back down* with slope −2 and
#   reaches 0 at $f = 20$. Beyond $|f| = 20$ the forecast is zeroed.
# - The same on the negative side, so the picture is two V shapes joined: a "W" or
#   "double V" (hence the name).
# - What it does: a moderate reading of 10 gives the largest forecast (20), and an
#   extreme reading gives nothing. One reading of this (the code does not state the
#   reason) is: act on *moderate* very-fast signals, and stand aside when the fast signal
#   is extreme, which may be a spike.
#
# Let us look at the function.

# %%
grid = pd.Series(np.arange(-30, 30.01, 0.25))
fig, ax = plt.subplots()
ax.plot(grid, double_v(grid), label="double-V of the span-2 forecast")
ax.plot(grid, grid.clip(-20, 20), linestyle="--", label="plain cap at ±20")
ax.set_xlabel("scaled span-2 forecast f")
ax.set_ylabel("adjusted forecast")
ax.set_title("The double-V transform")
ax.legend()
plt.show()

# %%
samples = pd.Series([-30, -20, -15, -10, -5, 0, 5, 10, 15, 19.99, 20, 25], dtype=float)
pd.DataFrame({"f": samples, "double_v(f)": double_v(samples)}).set_index("f").T

# %% [markdown]
# Notice the sample at exactly $f = 20$: the original's conditions leave it **unchanged
# at 20** rather than mapping it to 0, while $f = -20$ does map to 0 (**NOTE-008**). The
# intervals are half-open on the upper side: $f < 20$ is covered, $f > 20$ is covered,
# but exactly 20 falls through the gaps and keeps its value. For a continuous forecast
# the chance of being exactly 20 is essentially nil, so the effect is negligible; the
# port keeps the original behaviour. It is nonetheless a useful reminder to check the
# **boundaries** of every piecewise function you write.
#
# ### Rescaling by 1.25 (spans 4 and 64)
#
# For spans 4 and 64 the transform is
#
# $$g(f) = \text{clip}_{\pm 18.75}(1.25\, f), \qquad 18.75 = 1.25 \times 15 .$$
#
# This multiplies the forecast by 1.25 and then caps it at ±18.75, i.e. at the point
# where the unscaled forecast reaches ±15. It does two things: moderate forecasts become
# 25% larger, and forecasts saturate earlier (at 15 instead of 20) than usual. The code
# does not document why. What we can measure is its effect on the average absolute
# forecast, which the usual cap pulls below the target of 10:

# %%
rows = {}
for span in (4, 64):
    for code in CODES:
        f = scaled_forecast(code, span)
        rows[(span, code)] = {
            "plain cap ±20": cap(f).abs().mean(),
            "scale_and_cap": scale_and_cap(f).abs().mean(),
        }
pd.DataFrame(rows).T.round(2)

# %% [markdown]
# The target average absolute forecast is 10 (03.4). The plain-cap column is below it
# for these spans; `scale_and_cap` lifts the average to about 10 or a little above
# (compare the two columns). That is the kind of effect the rescale has. We cannot say from two
# instruments whether the *capping at 18.75* is better than capping at 20: that choice
# is Carver's, based on a much larger dataset, and we simply implement it.
#
# ### The FDM for six trend rules
#
# As in 03.6, six rules averaged together are less volatile than one, because they are
# not perfectly correlated, so the **forecast diversification multiplier** (FDM) scales
# the average back up. With forecast weights $w_k$ and correlations $\rho$,
#
# $$\text{FDM} = \frac{1}{\sqrt{w^\top \rho\, w}} .$$
#
# Carver's book gives the answer as a table by number of rules. Chapter 12 uses the
# **trend** table, for six rules 1.26. From chapter 11 we used the **combined** table (for
# mixed rule sets). Do they differ?

# %%
print("trend table:   ", FDM_TABLES["trend"])
print("get_fdm(6, 'trend'):", get_fdm(6, "trend"), "| get_fdm(6):", get_fdm(6))

# %% [markdown]
# Six rules give 1.26 from the trend table and 1.27 from the combined table: a tiny
# difference (**NOTE-010**). The original defines the trend values locally in
# `chapter12.py`; in `afts3` they are `FDM_TABLES["trend"]` and the recipe's config says
# `fdm_table: trend`. Nothing is wrong: it is simply a table by a different name.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: implement `double_v`
#
# Write `my_double_v(f)`, taking a `pd.Series` and returning a `pd.Series` following the
# formula above (zero for $|f| > 20$; $-2f - 40$, $2f$, $-2f + 40$ on the pieces). Do it
# the **clean** way: no special case, so exactly +20 should map to 0. The check below
# compares you with `double_v` everywhere except at exactly +20.
#
# Hint: `np.select(conditions, choices, default=np.nan)` keeps a missing forecast (NaN)
# missing, which the real rule needs because a rule has no forecast in its first days.

# %%
def my_double_v(f: pd.Series) -> pd.Series:
    # TODO: return the double-V transform of f (a Series)
    return None


# %%
test_values = pd.Series(np.arange(-30, 30.01, 0.5))
test_values = test_values[test_values != 20.0]
_result = my_double_v(test_values)
_checks.check_true(
    None
    if _result is None
    else np.allclose(np.asarray(_result, dtype=float), double_v(test_values)),
    "my_double_v",
    "pieces: -2f-40 on [-20,-10), 2f on [-10,10), -2f+40 on [10,20), 0 outside [-20, 20]",
)

# %% [markdown]
# ### Exercise 2: the quirk at +20
#
# What does *your* function give at exactly 20, and what does `double_v` give? Set
# `mine_at_20` and `library_at_20` to the two numbers (floats).

# %%
mine_at_20 = None  # TODO: my_double_v(pd.Series([20.0])).iloc[0]
library_at_20 = None  # TODO: double_v(pd.Series([20.0])).iloc[0]

# %%
_checks.check_close(library_at_20, 20.0, "library_at_20")
_checks.check_close(mine_at_20, 0.0, "mine_at_20")

# %% [markdown]
# ### Exercise 3: the span-2 forecast of the S&P 500
#
# Build `my_span2`: the scaled span-2 forecast of `SP500_micro` (`scaled_forecast(
# "SP500_micro", 2)`) run through your `my_double_v`. Compare it with
# `adjusted_trend(inputs["SP500_micro"], 2)`.

# %%
my_span2 = None  # TODO: my_double_v(scaled_forecast("SP500_micro", 2))

# %%
_checks.check_true(
    None
    if my_span2 is None
    else np.allclose(
        np.asarray(my_span2, dtype=float),
        adjusted_trend(inputs["SP500_micro"], 2),
        equal_nan=True,
    ),
    "my_span2",
    "scale, then double-V; adjusted_trend(..., 2) does exactly that",
)

# %% [markdown]
# ### Exercise 4: how often is the plain forecast beyond ±20?
#
# For the plain scaled span-2 forecast of `SP500_micro`, what fraction of days has
# $|f| > 20$ (the days the double-V sets to zero)? Set `share_beyond_20`.

# %%
share_beyond_20 = None  # TODO: fraction of days with abs(f) > 20 for scaled_forecast("SP500_micro", 2)

# %%
_f2 = scaled_forecast("SP500_micro", 2).dropna()
_checks.check_close(share_beyond_20, float((_f2.abs() > 20).mean()), "share_beyond_20")

# %% [markdown]
# ### Exercise 5: the FDM from the data
#
# Stack the six `adjusted_trend` forecasts of both instruments into one frame (one column
# per span; `pd.concat` the two instruments' frames), take the 6 × 6 correlation matrix
# and compute $1/\sqrt{w^\top \rho\, w}$ with equal weights $w_k = 1/6$.

# %%
adjusted = {
    code: pd.DataFrame({n: adjusted_trend(inputs[code], n) for n in SPANS})
    for code in CODES
}
fdm_six = None  # TODO: 1 / sqrt(w @ rho @ w) with equal weights on the stacked forecasts

# %%
_rho = pd.concat(adjusted.values()).corr().to_numpy()
_w = np.full(6, 1 / 6)
_checks.check_close(fdm_six, 1 / np.sqrt(_w @ _rho @ _w), "fdm_six")

# %%
if fdm_six is not None:
    print(f"estimated: {fdm_six:.3f}  | trend table: {get_fdm(6, 'trend')}")

# %% [markdown]
# Your estimate should be of the same order as the table value (as in 03.6, it comes from
# two instruments in sample, so do not expect an exact match). The table is Carver's
# published constant; we use it rather than our own estimate.

# %% [markdown]
# ### Is an in-sample estimate above the table?
#
# Is your estimate above the table value by accident of this pair of markets? The cell below
# repeats the calculation on several samples: both instruments together, each instrument alone,
# and each half of each instrument's history. It does the same for five rules (without span 2)
# against `get_fdm(5, "trend")`.

# %%
def fdm_estimate(frame: pd.DataFrame) -> float:
    rho = frame.corr().to_numpy()
    w = np.full(len(rho), 1 / len(rho))
    return float(1 / np.sqrt(w @ rho @ w))


samples = {"both instruments": pd.concat(adjusted.values())}
for code, frame in adjusted.items():
    valid = frame.dropna()
    half = len(valid) // 2
    samples[f"{code}, all"] = frame
    samples[f"{code}, first half"] = valid.iloc[:half]
    samples[f"{code}, second half"] = valid.iloc[half:]
in_sample = pd.DataFrame(
    {
        "six rules": {name: fdm_estimate(f) for name, f in samples.items()},
        "five rules (no span 2)": {
            name: fdm_estimate(f.drop(columns=2)) for name, f in samples.items()
        },
    }
)
in_sample["six rules, minus table"] = in_sample["six rules"] - get_fdm(6, "trend")
in_sample["five rules, minus table"] = in_sample["five rules (no span 2)"] - get_fdm(5, "trend")
print("table values: six rules", get_fdm(6, "trend"), "| five rules", get_fdm(5, "trend"))
print("samples above the table value (of", len(in_sample), "):")
print("  six rules:", int((in_sample["six rules, minus table"] > 0).sum()))
print("  five rules:", int((in_sample["five rules, minus table"] > 0).sum()))
in_sample.round(3)

# %% [markdown]
# Read the last two columns: a positive number means our estimate is above the table. The counts
# above say how many of the samples are. The estimates also move from sample to sample, because
# a correlation measured on a finite history is itself noisy. The FDM is a multiplier on
# position size, so an estimate that is too high sizes every position up. One plausible reading
# is that the table, a constant meant for many instruments and years, is deliberately more
# cautious than what a short in-sample fit gives. We have not tested that reading here. This is why the
# notebook uses the table rather than its own estimate.

# %% [markdown]
# ## The library way
#
# Recipe 12 is a normal backtest with six `adjusted_trend` rules
# (`examples/configs/ch12_adjusted_trend.yaml`):
#
# ```yaml
# instruments:
#   SP500_micro: {weight: 0.5}
#   US10: {weight: 0.5, cost_per_contract: 5}
# rules:
#   - {rule: adjusted_trend, fast_span: 2}
#   - {rule: adjusted_trend, fast_span: 4}
#   # ... 8, 16, 32 ...
#   - {rule: adjusted_trend, fast_span: 64}
# fdm: auto
# fdm_table: trend
# ```
#
# `adjusted_trend(inputs, fast_span)` computes the raw EWMAC, applies the scalar and then
# `double_v` (span 2), `scale_and_cap` (spans 4 and 64) or the usual cap (spans 8, 16,
# 32). The engine charges costs and buffers positions as before (03.2, 03.5).
#
# ### A fair comparison
#
# Does the adjustment help? The fair comparison is the **same six speeds on the same
# instruments** with the plain forecast (`ewmac`, capped at ±20) and the same FDM table.
# We build it with `config.with_updates`.

# %%
result12 = run_recipe("12")
config12 = load_config(CONFIG_DIR / "ch12_adjusted_trend.yaml")
plain_config = config12.with_updates(
    name="plain_ewmac_2_to_64",
    rules=[{"rule": "ewmac", "fast_span": n} for n in SPANS],
)
plain = run_backtest(plain_config, repo)
adjusted_bt = run_backtest(config12, repo)  # the same backtest as recipe 12

comparison = {
    "recipe 12 (adjusted)": result12.stats["aggregate"],
    "plain EWMAC 2 to 64": plain.stats["aggregate"],
}
_helpers.show_stats(comparison)

# %%
print("stats keys:", list(adjusted_bt.stats))
_helpers.show_stats(
    {
        **{f"adjusted, {code}": adjusted_bt.stats[code] for code in CODES},
        **{f"plain, {code}": plain.stats[code] for code in CODES},
    }
)

# %% [markdown]
# And what do the two versions cost in trading? Contracts traded per year (summed over
# both instruments) is a crude but useful proxy: each contract costs money to trade (the
# `cost_per_contract` in the config).

# %%
years = len(plain.portfolio_returns) / 256
turnover = {
    "recipe 12 (adjusted)": float(
        adjusted_bt.traded_positions.diff().abs().sum().sum() / years
    ),
    "plain EWMAC 2 to 64": float(
        plain.traded_positions.diff().abs().sum().sum() / years
    ),
}
pd.Series(turnover, name="contracts traded per year").round(1)

# %% [markdown]
# Reading the two tables honestly:
#
# - The two aggregates are in the first table. Compare their Sharpe ratios, but keep in
#   mind that the difference between two backtests of two instruments is small relative to
#   its noise (04.2). It does not show that the adjustment "works" and it does not show
#   that it does not.
# - The adjustment changes the forecast for spans 2 (forecasts beyond 20 are removed),
#   4 and 64 (rescaled) only; spans 8, 16 and 32 are the same in both versions, so part of
#   each aggregate is common.
# - Costs: the turnover row shows how many contracts the portfolio trades each year; the
#   adjusted rules trade more contracts than the plain ones here (compare the two
#   numbers), and a rule set that trades more pays more. Fast rules are the expensive ones (03.2). Chapter
#   12's own comment says that "in reality we would need to check costs and turnover"
#   before using all six spans for every instrument.

# %% [markdown]
# ## Experiment
#
# - Redo the bucket table for spans 4, 8 and 64. Which ones look like trend rules at
#   extremes, and which like reversal rules?
# - Change the forward window from 5 to 1, and then to 20 days. Does the picture at
#   extremes change? Why might a very fast rule reverse over days but not over months?
# - Apply `double_v` to span 8 instead of span 2 (use your own function on
#   `scaled_forecast`). Does the portfolio change much?
# - Remove span 2 entirely: five `ewmac` rules with `fdm_table="trend"`. The table
#   has `get_fdm(5, "trend")` for five rules. Does the Sharpe ratio change, and how much of the
#   difference is within noise?
# - Fix NOTE-008 yourself: put `<=` where the original has `<` so that +20 maps to 0.
#   How many days of data does it affect?

# %% [markdown]
# ## Pitfalls
#
# - **Piecewise functions with gaps at the boundaries (NOTE-008).** Exactly +20 is
#   treated differently from exactly −20. Test the edges of every `if`/mask chain.
# - **Assuming a bigger signal is always better.** Look at the bucket table before you
#   decide. Many signals are least reliable when they are at their most extreme.
# - **Adjustments chosen on one history.** The double-V and 1.25 / 18.75 choices come from
#   Carver's research on a broad dataset; refitting them to two instruments would be
#   overfitting (00.4).
# - **Using the wrong FDM table.** Six trend rules: trend table 1.26; the combined table
#   gives 1.27 (NOTE-010). Not a bug, but know which one a config uses.
# - **Running published code unchanged (BUG-003).** The original chapter 12 script
#   raised `TypeError` on three calls; always run code before you trust it.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The fastest trend rule (span 2) can behave like a reversal signal at extreme
#   forecasts. The double-V doubles moderate readings and sets forecasts
#   beyond ±20 to zero (a plausible reading: stand aside from spikes).
# - Spans 4 and 64 are multiplied by 1.25 and capped at 18.75, which (measured above)
#   lifts their average forecast size to about 10 or a little above.
# - Six trend rules are averaged with the trend FDM table (1.26; the combined table gives
#   1.27, NOTE-010).
# - Exactly +20 is left at 20 by the original's masks (NOTE-008), kept in `afts3`.
# - The original chapter 12 script did not run as published (BUG-003); `afts3` runs it.
# - A two-instrument backtest cannot tell us whether these adjustments are worth it;
#   treat the comparison as an illustration.
#
# ## Glossary terms
#
# - **Double-V**, **rescale and cap (×1.25 / 18.75)**, **trend FDM table**.
# - **Forward move (bucket analysis)**, **mean reversion**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 12 (Strategy 12).
# - Robert Carver, *Systematic Trading* (2015), on forecast scaling and capping.
# - Next: 05.2, *Volatility regimes* (Chapter 13).
