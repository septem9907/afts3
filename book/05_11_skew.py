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
# # 05.11 Skew
#
# ## Where this comes from
#
# Every rule so far has looked at the *direction* or the *level* of prices (trend, carry,
# value) or at the relative position of an instrument (05.6, 05.7). Chapter 24 looks at
# the **shape** of recent returns: are the big moves mostly up or mostly down? That shape is
# called **skew**, and the rule `skew` (**recipe 24**) takes positions according to it.
# This is also the last notebook of Part V, so at the end we put the recipes of the part side
# by side.
#
# | | |
# |---|---|
# | AFTS chapter | 24 (skew) |
# | Original file | `legacy/afts_original/chapter24.py` (`skew`, `calculate_forecast_for_skew`, and the rule list in `__main__`), with the runner of `chapter20.py` |
# | `afts3` modules | `afts3.forecasts.rules.skew` (`skew`, `skew_raw`, `SKEW_SCALARS`), `afts3.forecasts.scaling` (`cap`), `afts3.backtest.engine`, `afts3.chapters` |
# | Recipe id | `24` (`examples/configs/ch24_skew.yaml`) |
# | Bug-log entries | [BUG-017](../docs/bug-log.md) (the runner drops the rule's `scalar`, so the original scales twice; fixed) |
#
# What the original does, read from the code: for a horizon of $h$ days it takes the daily
# **percentage returns** (the adjusted price change divided by the previous day's current
# price), computes their rolling skew over $h$ days, **flips its sign**, smooths the result with
# an exponentially weighted average of span $h/4$, multiplies by a scalar and caps at ±20. The
# recipe uses three horizons, 60, 120 and 240 days, with scalars 33.3, 37.2 and 39.2.

# %% [markdown]
# ## Why this matters
#
# Three reasons.
#
# 1. **Skew is a different kind of information.** Trend and carry look at where the price
#    went; skew looks at how it got there. It is a candidate for a signal that is not a
#    copy of trend. (Whether it is, on this data, we measure.)
# 2. **A skew rule is a very noisy measurement.** The skew of 60 daily returns is dominated by
#    a handful of days. This notebook shows how much of its movement is plain
#    estimation noise, which is the main practical lesson.
# 3. **BUG-017 is far more dramatic here than in 05.10.** The original's forecast was
#    many times too big, so the rule was close to a pure sign. We rebuild the original, measure
#    it, and compare it with the original script's saved output.

# %% [markdown]
# ## Learning objectives
#
# - Define **skew** and compute a rolling skew by hand.
# - Explain why the rule uses *minus* the skew, and what sign the forecast has after a large
#   fall or a large rise.
# - Measure how noisy a rolling skew is, from simulated data where the true skew is known.
# - Explain BUG-017 for this rule and measure its effect.
# - Run recipe 24 and look at how it relates to a trend portfolio on the same instruments.
# - Compare the Part V recipes 12 to 24, net of costs, and say why they are *not* a ranking.
#
# ## Prerequisites
#
# - 01.1 (returns and statistics, the idea of skew), 03.4 (scaling and capping), 05.10
#   (the same bug, milder), 04.2 (why a Sharpe ratio from a few instruments is noisy).

# %% [markdown]
# ## Intuition first
#
# ### Two strategies with the same average and the same wiggle
#
# **Skew** (skewness) measures lopsidedness. Imagine two strategies. One earns a small gain on
# most days and, rarely, suffers a large loss: its returns have **negative skew** (the long tail
# is on the loss side). The other loses a little on most days and, rarely, makes a large gain:
# **positive skew**. Both can have the same average return and the same volatility (01.1).
# Here are two simulated examples built to have the same average and volatility; skew is the
# only thing that differs:

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats as sps

rng = np.random.default_rng(42)
n = 20_000
rare = rng.random(n) < 0.02
base = rng.normal(0.0, 1.0, n)
negative = np.where(rare, -9.0 + rng.normal(0, 1.0, n), 0.5 + 0.1 * base)
positive = 2 * negative.mean() - negative  # mirror image around the same average
toy = pd.DataFrame({"many small gains, rare large loss": negative, "mirror image": positive})
pd.DataFrame(
    {
        "average": toy.mean(),
        "volatility": toy.std(),
        "skew": toy.apply(lambda s: sps.skew(s, bias=False)),
    }
).round(3)

# %% [markdown]
# The two have the same average and the same volatility (the second is the first mirrored around
# its average) and opposite skews: negative for the first, positive for the second. Skew is
# the only thing that tells them apart.
#
# ### The idea behind the rule: skew as a risk premium
#
# The first strategy is the kind of thing that feels safe until it is not; most people dislike
# losing a lot at once. A standard argument in finance is that investors who hold assets with
# negative skew should be paid for bearing that risk, the way an insurer is paid premiums for
# the rare large claim. That would be a **risk premium**: a return that exists as payment for
# a risk, not because of a market inefficiency. The skew rule bets on the idea in a simple way:
# *an instrument whose recent returns have been more negatively skewed gets a more positive
# forecast.* We state it as the idea behind the rule, not as a fact; this notebook does
# not test whether a skew premium exists, and a 2–4 instrument backtest could not.
#
# We load the four instruments of recipe 24 through `prepare_inputs` and look at the skew of
# each instrument's daily returns over the whole history:

# %%
from afts3.backtest.engine import prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, RECIPES, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs, register, rule_names
from afts3.forecasts.rules.skew import SKEW_SCALARS, skew, skew_raw
from afts3.forecasts.rules.trend import ewmac_forecast
from afts3.forecasts.scaling import cap

repo = ParquetRepository()
config24 = load_config(CONFIG_DIR / "ch24_skew.yaml")
inputs = prepare_inputs(config24, repo)
CODES = list(inputs)
rule_inputs = {c: RuleInputs(i.adjusted, i.current, i.vol) for c, i in inputs.items()}
HORIZONS = [r.params["horizon"] for r in config24.rules]
print("instruments:", CODES)
print("recipe 24 horizons:", HORIZONS, "| scalars:", {h: SKEW_SCALARS[h] for h in HORIZONS})
print("risk target of the config:", config24.risk_target)


def perc_returns(code: str) -> pd.Series:
    """Daily percentage returns: adjusted price change over yesterday's current price."""
    return inputs[code].adjusted.diff() / inputs[code].current.shift(1)


pd.DataFrame(
    {
        "days": {c: int(perc_returns(c).notna().sum()) for c in CODES},
        "average daily return": {c: perc_returns(c).mean() for c in CODES},
        "volatility of daily return": {c: perc_returns(c).std() for c in CODES},
        "skew of daily returns": {c: perc_returns(c).skew() for c in CODES},
    }
).round(4)

# %% [markdown]
# Read the last column with care: it is one number per instrument over the whole history,
# so it says which instruments *have been* lopsided in one direction, not which will be. The
# rule asks the question again every day, over only the last 60, 120 or 240 days.

# %% [markdown]
# ## The maths, explained
#
# ### Rolling skew by hand
#
# For $n$ returns $x_1,\dots,x_n$ with average $\bar x$ and sample standard deviation $s$
# (dividing by $n-1$), the skew is
#
# $$ g = \frac{n}{(n-1)(n-2)} \sum_{i=1}^{n} \left(\frac{x_i - \bar x}{s}\right)^3 . $$
#
# - $(x_i - \bar x)/s$ measures how many standard deviations return $i$ is from the average.
# - Cubing keeps the sign (a fall below the average stays negative) and makes big moves count
#   far more than small ones: 3 standard deviations cubed is 27, 1 cubed is 1. That is why
#   one big day can dominate the skew.
# - The factor $n/((n-1)(n-2))$ corrects for using a small sample; it is what `pandas` uses.
#
# *Rolling* skew means we repeat that over the last $h$ days, every day. Exercise 1 asks
# you to compute one value by hand and compare it with `pandas`.
#
# ### The forecast
#
# $$ r_t = -\,g_t(h), \qquad f_t = \operatorname{EWMA}_{h/4}(r_t), \qquad F_t = \operatorname{cap}_{\pm 20}\big(s_h \, f_t\big) $$
#
# - $g_t(h)$ is the rolling skew of the last $h$ daily percentage returns.
# - The **minus** sign: negative skew gives a positive forecast (long), as in the idea of the
#   risk premium above.
# - The EWMA of span $h/4$ (an exponentially weighted moving average, 03.1) smooths the day-to-
#   day noise. `afts3` uses `min_periods=1`, so the smoothing starts as soon as there is
#   a first rolling skew.
# - $s_h$ is the scalar (33.3, 37.2, 39.2): it brings the average absolute forecast to about
#   the book's target of 10. The cap is ±20.
#
# The first $h$ returns give no skew (the rolling window is not full), so the first forecast
# comes after about $h$ days.
#
# Let us compute the forecast for the S&P 500 and measure how big each stage is:

# %%
code = "SP500_micro"
rows = {}
for h in HORIZONS:
    raw = skew_raw(inputs[code].adjusted, inputs[code].current, h)
    rows[f"horizon {h}"] = {
        "first forecast": raw.first_valid_index().date(),
        "mean |smoothed -skew|": raw.abs().mean(),
        "scalar": SKEW_SCALARS[h],
        "mean |scalar x smoothed -skew| (before cap)": (SKEW_SCALARS[h] * raw).abs().mean(),
        "mean |final forecast| (capped)": skew(rule_inputs[code], h).abs().mean(),
    }
pd.DataFrame(rows).T

# %% [markdown]
# The scalars bring the average absolute value to the same order as the book's target of 10;
# the last column (after the cap) sits a little below the one before it, as capping removes the
# extremes. Now the forecasts over a few years:

# %%
fig, ax = plt.subplots()
window = slice("2018", "2022")
for h in HORIZONS:
    ax.plot(skew(rule_inputs[code], h).loc[window], label=f"horizon {h}")
ax.axhline(0, color="grey", linewidth=0.8)
ax.set_title("S&P 500: skew forecast at three horizons")
ax.legend()
plt.show()

# %% [markdown]
# ### What happens after a big day
#
# One large fall in a window of otherwise quiet returns makes the skew strongly negative, so
# the forecast turns positive; one large rise does the reverse. Here is a toy window of 60
# days of tiny noise with one move in the middle:

# %%
quiet = pd.Series(np.random.default_rng(1).normal(0, 0.001, 60))
after_fall = quiet.copy()
after_fall.iloc[30] = -0.08
after_rise = quiet.copy()
after_rise.iloc[30] = 0.08
after_small_fall = quiet.copy()
after_small_fall.iloc[30] = -0.04
pd.DataFrame(
    {
        "skew of the window": {
            "quiet": quiet.skew(),
            "one -8% day": after_fall.skew(),
            "one +8% day": after_rise.skew(),
            "one -4% day": after_small_fall.skew(),
        },
        "rule's raw forecast (minus skew)": {
            "quiet": -quiet.skew(),
            "one -8% day": -after_fall.skew(),
            "one +8% day": -after_rise.skew(),
            "one -4% day": -after_small_fall.skew(),
        },
    }
).round(3)

# %% [markdown]
# A single big fall gives a large positive raw forecast, a single big rise a large negative
# one, and the window with no outlier gives something near zero. Note two things. First, the
# *size* is not proportional to the size of the move: compare the -8% and -4% rows: one
# extreme day among 60 pushes the skew most of the way to its largest possible value either way. Second, it is the rare
# big day that drives the forecast, and it **leaves the window** exactly $h$ days later,
# when the forecast changes abruptly (before smoothing). Exercise 2 asks for the numbers.

# %% [markdown]
# ## Rolling skew is noisy
#
# How much of a rolling skew is signal, and how much is the luck of which days fell in the
# window? We can answer that on simulated returns where the true skew is exactly zero (normal
# draws) and where it is not (fat-tailed draws). For normal data with $n$ observations, the
# standard deviation of the sample skew is approximately $\sqrt{6/n}$ (a standard result; we
# check it against the simulation):

# %%
sim = np.random.default_rng(0)
normal_draws = pd.Series(sim.standard_normal(200_000))
fat_draws = pd.Series(sim.standard_t(5, 200_000))
rows = {}
for h in HORIZONS:
    rows[f"horizon {h}"] = {
        "std of rolling skew, normal draws": normal_draws.rolling(h).skew().std(),
        "sqrt(6/h)": float(np.sqrt(6 / h)),
        "std of rolling skew, fat-tailed draws (t, 5 d.f.)": fat_draws.rolling(h).skew().std(),
        "std of rolling skew, S&P 500 returns": perc_returns(code).rolling(h).skew().std(),
    }
noise = pd.DataFrame(rows).T
noise.round(3)

# %% [markdown]
# Read the table row by row.
#
# - For normal draws (true skew zero) the rolling skew still wanders with a standard
#   deviation close to $\sqrt{6/h}$ (first two columns): that wandering is pure noise, and
#   it shrinks only slowly as the horizon grows.
# - With fat-tailed draws (third column; the true skew is still zero) it is larger.
# - The real S&P 500 (last column) is larger than the normal case. Part of that is fat
#   tails, and part may be real changes in the skew over time; the table cannot separate them.
#
# The smoothing and the longer horizons are the rule's defences against this noise. One
# sign of it in the real forecasts is how often the forecast changes sign:

# %%
rows = {}
for h in HORIZONS:
    f = skew_raw(inputs[code].adjusted, inputs[code].current, h).dropna()
    changes = int((np.sign(f) != np.sign(f).shift()).iloc[1:].sum())
    rows[f"horizon {h}"] = {
        "rows with a forecast": len(f),
        "sign changes of the smoothed forecast": changes,
        "sign changes per 1000 rows": 1000 * changes / len(f),
    }
pd.DataFrame(rows).T.round(1)

# %% [markdown]
# A short horizon flips sign far more often than a long one. Every flip means trading, and
# trading costs money (03.2); the cost shows up in the backtests below.

# %% [markdown]
# ## BUG-017: scaling twice, for the skew rule
#
# The original `skew` function has `scalar=33.3` as a default and applies it inside
# `calculate_forecast_for_skew`, then caps at ±20. The recipe's list passes `scalar=33.3`,
# `37.2`, `39.2`, but the runner of chapter 20 pops that key and never hands it to the rule
# (see 05.7 and 05.10). So the original capped the forecast with the *default* 33.3 and then
# multiplied by the list's scalar, uncapped. In `afts3` the scalar is applied exactly once (the
# default `scalar=None` takes the table value for the horizon).
#
# We rebuild the original with a rule registered in this notebook (it lives only in the
# notebook's memory; the `if` stops a re-run of the cell from registering it twice, so an edited
# version only takes effect after a kernel restart):

# %%
if "skew_original" not in rule_names():

    @register("skew_original")
    def skew_original(inputs: RuleInputs, horizon: int, scalar: float) -> pd.Series:
        """BUG-017: the rule scales by its default 33.3 and caps, the runner scales again."""
        return skew(inputs, horizon, 33.3) * scalar


original_rules = [
    {"rule": "skew_original", "horizon": h, "scalar": SKEW_SCALARS[h]} for h in HORIZONS
]
rows = {}
for h in HORIZONS:
    for c in CODES:
        fixed = skew(rule_inputs[c], h)
        original = skew(rule_inputs[c], h, 33.3) * SKEW_SCALARS[h]
        rows[(f"horizon {h}", c)] = {
            "fixed: mean |F|": fixed.abs().mean(),
            "original: mean |F|": original.abs().mean(),
            "original: share of days at +-(20 x scalar)": float(
                (original.dropna().abs() >= 20 * SKEW_SCALARS[h] - 1e-9).mean()
            ),
        }
pd.DataFrame(rows).T.round(2)

# %% [markdown]
# The fixed forecasts average near the book's target of 10; the original rule's output
# averages in the hundreds, and on a sizeable share of days (last column) it sits exactly at
# $\pm 20$ times the scalar. In the original, the rule's own cap came *before* the second
# scaling, so the extreme value is $20 \times$ scalar. The final combined forecast is capped
# again at ±20 by the engine, and the printed share of final-forecast days at ±20 (below) shows
# the original spends nearly all its time there: it is close to a **sign rule**, long or short
# at the maximum size, whatever the strength of the skew.
#
# Now the backtests (costs included) of the original, our rebuilt version, and the original
# script's own saved output (the golden master `tests/fixtures/golden/24/stats.json`, the
# output of the original script saved by this project). The file is found from where
# `afts3` is installed, so the next cell needs the repository checkout (an editable install),
# not a copy of the package from an index:

# %%
import json
from pathlib import Path

import afts3

GOLDEN = Path(afts3.__file__).resolve().parents[2] / "tests" / "fixtures" / "golden"
original_golden = json.loads((GOLDEN / "24" / "stats.json").read_text())["aggregate"]

bt_original = run_backtest(config24.with_updates(name="skew_original", rules=original_rules), repo)
result24 = run_recipe("24")
bt24 = result24.backtest
print("original (rebuilt here): aggregate Sharpe", round(bt_original.stats["aggregate"]["sharpe_ratio"], 4))
print("original script's saved output:  aggregate Sharpe", round(original_golden["sharpe_ratio"], 4))
print("port (recipe 24):                aggregate Sharpe", round(result24.stats["aggregate"]["sharpe_ratio"], 4))
print("rebuilt original matches the saved output:",
      bool(np.isclose(bt_original.stats["aggregate"]["sharpe_ratio"], original_golden["sharpe_ratio"])))
share_cap = {
    name: float(pd.concat([bt.forecasts[c].dropna() for c in CODES]).abs().ge(20 - 1e-9).mean())
    for name, bt in {"original": bt_original, "port": bt24}.items()
}
print("share of final-forecast days at +-20:", {k: round(v, 3) for k, v in share_cap.items()})

# %% [markdown]
# The rebuilt original matches the saved output, so it is the original's behaviour. The
# original's Sharpe ratio is higher than the port's in this table, and it would be easy to
# read that as "the bug was better". Do not. The two differ in how the forecast is
# built (one is nearly a sign rule, the other a smooth forecast), the sample is four
# instruments over one history, and a difference of this size is within what noise
# produces (04.2). The fix is justified by the rule's meaning (a forecast scaled once to
# the book's target of 10), not by a Sharpe ratio, and the notebook does not show that either
# version has an edge.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: a rolling skew by hand
#
# On `day`, set `skew_by_hand` to the skew of the S&P 500's last 60 daily percentage returns
# (the window ending on `day`, which is `perc_returns("SP500_micro")` on those 60 rows),
# using the formula of the maths section: the average, the sample standard deviation
# (`ddof=1`), the sum of cubed standardised returns, and the factor $n/((n-1)(n-2))$.

# %%
day = pd.Timestamp("2020-03-31")
window60 = perc_returns("SP500_micro").loc[:day].iloc[-60:]
skew_by_hand = None  # TODO: n/((n-1)(n-2)) * sum(((x - mean)/std)**3) over window60

# %%
_checks.check_close(
    skew_by_hand,
    float(sps.skew(window60.to_numpy(), bias=False)),
    "skew_by_hand",
)

# %% [markdown]
# ### Exercise 2: after a big fall, after a big rise
#
# Using `quiet` from the toy window above, set `raw_after_fall` and `raw_after_rise` to the
# rule's raw (unsmoothed, unscaled) value, *minus the skew*, of the window with one −8% day
# (`after_fall`) and of the window with one +8% day (`after_rise`), and `raw_quiet` to the same
# value for the window with no big day (`quiet`). Before running: which one is positive, and
# are the first two equal in size?

# %%
raw_after_fall = None  # TODO: minus the skew of after_fall
raw_after_rise = None  # TODO: minus the skew of after_rise
raw_quiet = None  # TODO: minus the skew of quiet

# %%
_n_obs = len(after_fall)
_ok = (
    None
    if raw_after_fall is None or raw_after_rise is None or raw_quiet is None
    else bool(
        0.9 * np.sqrt(_n_obs) < raw_after_fall < np.sqrt(_n_obs)
        and 0.9 * np.sqrt(_n_obs) < -raw_after_rise < np.sqrt(_n_obs)
    )
)
_checks.check_true(
    _ok,
    "raw_after_fall, raw_after_rise",
    "check the sign of each, and the size of one extreme day among 60",
)
_checks.check_close(raw_quiet, -float(sps.skew(quiet.to_numpy(), bias=False)), "raw_quiet")

# %% [markdown]
# (The window in the check uses a fact: with $n$ returns the adjusted skew can never be
# larger than $\sqrt{n}$ in size, and one extreme day among quiet ones gets close to that
# limit. Here $n = 60$.)
#
# ### Exercise 3: noise and horizon
#
# For the S&P 500, count the sign changes of the smoothed raw forecast `skew_raw(...)` at
# horizon 60 (`flips_60`) and at horizon 240 (`flips_240`): the number of rows whose sign is
# different from the previous row's, among the rows with a forecast. Before running: which
# horizon flips more, and roughly by what factor?

# %%
flips_60 = None  # TODO: sign changes of skew_raw at horizon 60
flips_240 = None  # TODO: sign changes of skew_raw at horizon 240

# %%
def _flips(h: int) -> int:
    f = skew_raw(inputs["SP500_micro"].adjusted, inputs["SP500_micro"].current, h).dropna()
    s = np.signbit(f.to_numpy())
    return int((s[1:] != s[:-1]).sum())


_checks.check_close(flips_60, _flips(60), "flips_60")
_checks.check_close(flips_240, _flips(240), "flips_240")

# %% [markdown]
# ### Exercise 4: the saturated original
#
# For the S&P 500 at horizon 240, the original's rule caps `skew_raw` times the default scalar
# 33.3 at ±20 (then multiplies by the list's scalar), while the port multiplies by the table's
# scalar for the horizon (`SKEW_SCALARS[240]`). Set `share_default` to the share of rows (with
# a forecast) on which the scaled forecast `33.3 * skew_raw` is at or beyond ±20, and
# `share_table` to the same share for `SKEW_SCALARS[240] * skew_raw` (use `>= 20 - 1e-9` on
# the absolute value). Which is larger, and why?

# %%
share_default = None  # TODO: share of rows with |33.3 * skew_raw(.., 240)| >= 20 - 1e-9
share_table = None  # TODO: the same with SKEW_SCALARS[240]

# %%
_at_cap = lambda scalar: float(  # noqa: E731
    skew(rule_inputs["SP500_micro"], horizon=240, scalar=scalar).dropna().abs().ge(20 - 1e-9).mean()
)
_checks.check_close(share_default, _at_cap(33.3), "share_default")
_checks.check_close(share_table, _at_cap(SKEW_SCALARS[240]), "share_table")

# %% [markdown]
# ## The library way
#
# Recipe 24 (`ch24_skew.yaml`): four instruments, the three skew rules at horizons 60, 120
# and 240 (scalars from the table), equal rule weights, forecast diversification multiplier,
# buffering. Costs are included (03.2). The comparison is plain trend on the same
# instruments (EWMAC 16, 32, 64), made with `config.with_updates`:

# %%
plain_trend = run_backtest(
    config24.with_updates(
        name="plain_trend", rules=[{"rule": "ewmac", "fast_span": s} for s in (16, 32, 64)]
    ),
    repo,
)
_helpers.show_stats(
    {
        "recipe 24 skew": result24.stats["aggregate"],
        "plain trend (EWMAC 16, 32, 64), same instruments": plain_trend.stats["aggregate"],
    }
)

# %%
both = pd.concat(
    [bt24.portfolio_returns, plain_trend.portfolio_returns], axis=1, keys=["skew", "trend"]
).dropna()
print("correlation of daily portfolio returns, skew vs plain trend:",
      round(float(both["skew"].corr(both["trend"])), 3))
_helpers.show_stats(
    {
        code: {
            "recipe 24 Sharpe": bt24.stats[code]["sharpe_ratio"],
            "plain trend Sharpe": plain_trend.stats[code]["sharpe_ratio"],
        }
        for code in CODES
    }
)

# %% [markdown]
# Reading these honestly:
#
# - Four instruments over one history make Sharpe ratios noisy (04.2). The rows differ, but
#   this is not evidence that skew is better or worse than trend in general.
# - The correlation printed above says how alike the two strategies' returns are on this
#   data. A low correlation would mean skew adds something different to trend; it does not
#   mean it adds something *profitable*.
# - `skew` in the stats table is the skew of the strategy's own returns (the same word, applied
#   to a different thing); compare the two rows.
# - The rule is expensive to run if it flips often (the sign-change table above); costs are
#   included here.

# %% [markdown]
# ## Experiment
#
# - Run a single horizon at a time, with `config24.with_updates(rules=[{"rule": "skew",
#   "horizon": 240}])`. Which horizon trades the least? (Check with the cost: run again with
#   `costs_enabled=False` and compare the Sharpe ratios.)
# - Pick a horizon outside the table, such as 90. The rule then needs an explicit `scalar`; what
#   scalar would you choose, and what does the average absolute forecast tell you?
# - Plot `skew_raw` next to the S&P 500 price around March 2020. What happens to the forecast
#   when the large fall leaves the window, $h$ days later?

# %% [markdown]
# ## Part V wrap-up: recipes 12 to 24 side by side
#
# Part V changed one thing about the forecast in each notebook. Now we run all the recipes
# of the part and tabulate **aggregate Sharpe ratio net of costs** (03.2) as the engine
# reports it. Before the table, the reasons not to read it as a ranking:
#
# - **The universes differ.** Recipes use two to four instruments, and not the same ones
#   (the table lists them). A recipe with the S&P 500 and natural gas faces a different
#   history from one with two bond futures.
# - **The histories differ.** The first and last dates in the table are not the same.
# - **Small samples.** With two to four instruments, the Sharpe ratio's noise (04.2) is
#   larger than most differences in the table.
# - **Two recipes are special.** Recipe 15 has **no portfolio**: it is a single instrument's
#   carry forecast (05.4), so it has no Sharpe ratio. Recipe 16 is an *allocation* (04.3), so we
#   report the Sharpe ratio of its `allocated` portfolio.
# - **Several recipes keep quirks of the original** that are in the bug log. The last column
#   is a hand-typed excerpt of `docs/bug-log.md`'s summary table: the entries marked open or
#   kept whose location names that recipe's chapter. Fixed bugs such as BUG-017 are not listed.
#
# We run each recipe once, time the whole thing, and for the recipes that are backtest
# configs also run the same config with costs switched off to show what costs take
# (`costs_enabled=False` via `config.with_updates`).

# %%
import time

# A hand-typed excerpt of the summary table in docs/bug-log.md: the open or kept entries whose
# location names that recipe's chapter (or, for 18 and 19, the chapter-17 chain and NOTE-011).
# Fixed bugs (BUG-017 and the others) are not listed, nor are general entries such as NOTE-001
# (costs) and NOTE-002 (carry calendar) that touch many recipes. Typed by hand, not computed.
OPEN_ENTRIES = {
    "12": "NOTE-008, NOTE-010",
    "14": "NOTE-012",
    "15": "BUG-006, BUG-007",
    "16": "NOTE-009",
    "17": "BUG-021",
    "18": "BUG-021, NOTE-011",
    "19": "BUG-021, NOTE-011",
    "20": "BUG-018",
    "23": "BUG-022",
}
leg_instruments = list(
    load_config(CONFIG_DIR / "ch16_trend_leg.yaml").instruments
)  # recipe 16's legs: read from their config files
start = time.perf_counter()
rows = {}
for rid in [str(i) for i in range(12, 25)]:
    recipe = RECIPES[rid]
    res = run_recipe(rid)
    row = {
        "recipe": recipe.title,
        "instruments": "",
        "first date": None,
        "last date": None,
        "Sharpe net of costs": np.nan,
        "Sharpe without costs": np.nan,
        "ann_std": np.nan,
        "share of forecast days at +-20": np.nan,
        "open or kept entries": OPEN_ENTRIES.get(rid, "-"),
    }
    if rid == "15":
        row["instruments"] = "EUROSTX (carry forecast only; no portfolio)"
    elif rid == "16":
        allocated = res.outputs["perc_return_allocated"].dropna()
        row["instruments"] = "trend + carry legs of " + ", ".join(leg_instruments)
        row["first date"], row["last date"] = allocated.index[0].date(), allocated.index[-1].date()
        row["Sharpe net of costs"] = res.stats["allocated"]["sharpe_ratio"]
        row["ann_std"] = res.stats["allocated"]["ann_std"]
    else:
        bt = res.backtest
        returns = bt.portfolio_returns.dropna()
        row["instruments"] = ", ".join(bt.config.instruments)
        row["first date"], row["last date"] = returns.index[0].date(), returns.index[-1].date()
        row["Sharpe net of costs"] = res.stats["aggregate"]["sharpe_ratio"]
        row["ann_std"] = res.stats["aggregate"]["ann_std"]
        final = pd.concat([bt.forecasts[c].dropna() for c in bt.forecasts.columns])
        row["share of forecast days at +-20"] = float((final.abs() >= 20 - 1e-9).mean())
        gross = run_backtest(bt.config.with_updates(costs_enabled=False), repo)
        row["Sharpe without costs"] = gross.stats["aggregate"]["sharpe_ratio"]
    rows[rid] = row
elapsed = time.perf_counter() - start
summary = pd.DataFrame(rows).T
print(f"running recipes 12 to 24 and the cost-free comparisons took {elapsed:.1f} seconds")
summary

# %% [markdown]
# How to read the table:
#
# - The `Sharpe net of costs` column is the one the engine reports (costs included, 03.2).
#   `Sharpe without costs` is the same configuration with costs switched off, so the gap
#   between the two columns is what trading costs took in that recipe. It is empty for recipe
#   15 (no portfolio) and for recipe 16: its gross figure would need both legs re-run with
#   costs off and then re-allocated, which this table does not do.
# - Recipes 12 to 14 and 17, 21 and 22 differ from each other in both the rule and the
#   instruments, so differences between their rows mix the two effects.
# - The `share of forecast days at +-20` column pools the final combined forecasts of all the
#   recipe's instruments (03.4: a forecast at the cap carries a sign but no strength). It is
#   largest for recipes 17, 18 and 20, somewhat lower for 19, and small for the others. The bug log ties 17 to 19 to BUG-021 and 20 to BUG-018 (see 05.5 to
#   05.7), but this column only shows *that* the cap is hit, not why. Pooling also hides
#   differences between instruments: for recipes 17 to 19 the bug log's BUG-021 entry lists the
#   mean absolute forecast per instrument before the cap, which differs a lot
#   between instruments.
# - Recipes 22 to 24 are the ones for which BUG-017 mattered (the port scales once, the
#   original twice); their Sharpe ratios here are the ports'.
# - A recipe that did "better" in the table has not been shown to be a better *idea*:
#   few instruments, one history, different universes. And a recipe that did "worse" may
#   simply have drawn a bad sample. The table gives no recommendation, and nothing in
#   it is financial advice.
#
# Chart of the same column, for a quick look (not a ranking):

# %%
plot_data = summary["Sharpe net of costs"].dropna().astype(float)
fig, ax = plt.subplots()
ax.bar(plot_data.index, plot_data.values)
ax.axhline(0, color="grey", linewidth=0.8)
ax.set_xlabel("recipe")
ax.set_ylabel("aggregate Sharpe ratio, net of costs")
ax.set_title("Part V recipes: different instruments and histories, not a ranking")
plt.show()

# %% [markdown]
# ## Pitfalls
#
# - **Skew from a few returns is mostly noise.** One day can be the whole signal, and it
#   leaves the window $h$ days later.
# - **The risk-premium story is an idea, not a result.** This notebook does not show that a skew
#   premium exists.
# - **Scaling twice (BUG-017).** The original skew forecast was many times too big and close to
#   a sign rule. Always look at the average size of a forecast.
# - **A higher Sharpe ratio for the buggy version is not a reason to keep the bug.** Same
#   sample, few instruments; judge a fix by what the rule is meant to do.
# - **Do not rank recipes by the wrap-up table.** Different instruments, different histories,
#   tiny samples.
# - **Costs depend on how often the forecast flips.** Short horizons flip more.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - **Skew** is the lopsidedness of returns; the skew rule's raw forecast is *minus* the
#   rolling skew of daily percentage returns, smoothed with an EWMA of span $h/4$, times a
#   scalar (33.3, 37.2, 39.2 for horizons 60, 120, 240), capped at ±20.
# - After one big fall the forecast turns positive; after one big rise, negative; the big day
#   leaves the window $h$ days later.
# - A **rolling skew** is noisy: even for returns with zero true skew it wanders with a
#   standard deviation near $\sqrt{6/h}$.
# - The idea of a **skew risk premium** is that holders of negative skew are paid for the
#   risk; the notebook states it as an idea only.
# - **BUG-017** (fixed): the original scaled by 33.3, capped, and then by the list's scalar,
#   which made the forecasts many times too big (close to a sign rule).
# - Part V's recipes 12 to 24 cannot be ranked by their Sharpe ratios: different instruments,
#   histories and tiny samples.
#
# ## Glossary terms
#
# - **Skew rule**, **Rolling skew**, **Risk premium**, **Sign rule**.
# - **Skew**, **Forecast at the cap**, **Mean absolute forecast** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 24 (Strategy 24).
# - Previous: 05.10, *Acceleration*.
# - Next: Part VI, 06.1 *Why integer contracts break small portfolios*.
