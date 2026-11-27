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
# # 05.10 Acceleration
#
# ## Where this comes from
#
# A trend rule (03.3, 03.4) says *how strong* the trend is: a big positive forecast means the
# price has been rising firmly. Chapter 23 asks a different question: is the trend getting
# stronger or weaker? That is the **change in trend**, which the book calls **acceleration**.
# The rule is `accel` (**recipe 23**).
#
# | | |
# |---|---|
# | AFTS chapter | 23 (acceleration) |
# | Original file | `legacy/afts_original/chapter23.py` (`accel`, `calculate_forecast_for_accel`, and the rule list in `__main__`), with the EWMAC forecast of `chapter7.py` and the runner of `chapter20.py` |
# | `afts3` modules | `afts3.forecasts.rules.accel` (`accel`), `afts3.forecasts.rules.trend` (`ewmac`), `afts3.forecasts.scaling` (`EWMAC_SCALARS`, `cap`), `afts3.backtest.engine` |
# | Recipe id | `23` (`examples/configs/ch23_acceleration.yaml`) |
# | Bug-log entries | [BUG-022](../docs/bug-log.md) (**open**: two rules with the same fast span 16; the first may have been meant to be 8, which is not evidenced), [BUG-017](../docs/bug-log.md) (the runner drops the rule's `scalar`, so the original scales twice; fixed) |
#
# What the original does, read from the code: it computes the **scaled but uncapped** EWMAC
# forecast of 03.4 for one fast span (the slow span is four times the fast span), subtracts
# the same forecast from `fast_span` rows earlier (its own comment on the EWMAC input reads
# "this returns a scaled forecast, but not capped", `chapter23.py` line 66), multiplies by a scalar and caps at
# ±20. The recipe uses four rules, one per entry of a list: spans 16, 16, 32 and 64 with
# scalars 1.87, 1.90, 1.98 and 2.05. The list has a span repeated, and we will meet that
# (BUG-022) as an open question, not a settled one.

# %% [markdown]
# ## Why this matters
#
# Two reasons.
#
# 1. **It is a good example of building a new rule out of an old one.** Acceleration is a
#    difference of a forecast you already understand. The pieces (a scaled EWMAC, a lag, a
#    scalar, a cap) are all from earlier notebooks, so the whole rule fits in a few lines.
# 2. **Two bugs, with different standing.** BUG-017 is *fixed*: the original scaled the forecast
#    twice. BUG-022 is *open*: a probable typo in the recipe's rule list that we keep, because
#    the intended list is not evidenced. Learning to tell "we are sure it is wrong and we know
#    the fix" from "it looks odd and we do not know" is as useful as the maths.

# %% [markdown]
# ## Learning objectives
#
# - Explain acceleration as the *change* in a trend forecast, and how it differs from the
#   trend forecast itself.
# - Build an acceleration forecast from a scaled EWMAC and check it against the library.
# - Measure how often acceleration and trend disagree in sign.
# - Explain BUG-017 for this rule, and measure its effect on forecast size and on the backtest.
# - Explain BUG-022 and measure how much extra information the duplicated rule adds.
# - Run recipe 23 and compare it with plain trend on the same instruments.
#
# ## Prerequisites
#
# - Notebooks 03.4 (scaling and capping, the target of 10 for the average absolute
#   forecast), 03.6 (several speeds, the forecast diversification multiplier), 05.9 (an earlier
#   bug that scaled twice).

# %% [markdown]
# ## Intuition first
#
# ### Speed versus acceleration
#
# A car's speed tells you how fast it is going; its acceleration tells you whether it is
# speeding up or slowing down. A trend forecast is like the speed: positive means the price has
# been climbing. Acceleration is the *change* in that forecast over a period. Take two
# moments: the trend forecast now and the trend forecast some days ago. If the forecast is
# bigger now, the trend has strengthened and the acceleration is positive. If it has faded,
# acceleration is negative, even when the trend is still positive.
#
# That means acceleration can disagree with the trend: a market in a long, tiring uptrend has a
# positive trend forecast and a negative acceleration. (How often that happens is
# Exercise 2.)
#
# We load the four instruments of recipe 23 through the same stage the engine uses
# (`prepare_inputs`), and make each instrument's rule inputs, as in 05.8.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.backtest.engine import prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs, register, rule_names
from afts3.forecasts.rules.accel import accel
from afts3.forecasts.rules.trend import ewmac, ewmac_forecast
from afts3.forecasts.scaling import EWMAC_SCALARS, cap

repo = ParquetRepository()
config23 = load_config(CONFIG_DIR / "ch23_acceleration.yaml")
inputs = prepare_inputs(config23, repo)
CODES = list(inputs)
rule_inputs = {c: RuleInputs(i.adjusted, i.current, i.vol) for c, i in inputs.items()}
RULES = [(r.params["fast_span"], r.params["scalar"]) for r in config23.rules]
print("instruments:", CODES)
print("recipe 23 rules (fast span, scalar):", RULES)
print("risk target of the config:", config23.risk_target)

# %% [markdown]
# ## The maths, explained
#
# ### Step 1: the scaled EWMAC, not capped
#
# From 03.1 and 03.4: the EWMAC is the fast exponentially weighted moving average of the
# adjusted price minus the slow one (slow span = 4 × fast span). We divide by the instrument's
# daily volatility in price points (so that a quiet market and a wild market give comparable
# numbers) and multiply by the book's EWMAC scalar for that fast span. Write that
# **scaled EWMAC** as $E_t$. Normally we cap it at ±20; here we do **not**, because we want
# its changes in full.
#
# Let us build it for the S&P 500 with fast span 32, the span used in the exercises.

# %%
SPAN32 = 32
price = inputs["SP500_micro"].adjusted
vol = inputs["SP500_micro"].vol
scaled32 = ewmac(price, SPAN32, 4 * SPAN32) / vol.daily_price_terms() * EWMAC_SCALARS[SPAN32]
print("EWMAC scalar for span", SPAN32, ":", EWMAC_SCALARS[SPAN32])
print("first row with a value:", scaled32.first_valid_index().date())
print("share of days beyond +-20 (where the ordinary forecast would be capped):",
      round(float((scaled32.abs() > 20).mean()), 4))

# %% [markdown]
# ### Step 2: the change over `fast_span` rows, times a scalar, capped
#
# $$ A_t = \operatorname{cap}_{\pm 20}\Big( s \times \big(E_t - E_{t-N}\big) \Big) $$
#
# - $E_t - E_{t-N}$ is the scaled EWMAC today minus its value $N$ rows earlier. A **row** is
#   one line of the data table; for daily prices that is one trading day, so $N$ rows is about
#   $N$ trading days (holidays are not rows). In the original and in `afts3`,
#   $N$ is the **fast span** of the EWMAC, so the faster the trend rule, the shorter the
#   period over which its change is measured.
# - $s$ is the rule's scalar (1.87, 1.90, 1.98 or 2.05 in the recipe). A *difference* of
#   forecasts is not the same size as a forecast, so it needs its own scalar to bring its
#   average absolute value to the book's target of 10. We measure that in a moment.
# - The cap keeps the result within ±20, as for every other forecast (03.4).
#
# For a trader: acceleration is positive when the trend forecast has risen over the last
# $N$ rows, whether the trend itself is positive or not. The first $N$ rows after the
# EWMAC begins have no acceleration (nothing to subtract).
#
# Here is the S&P 500's scaled EWMAC (span 32) beside its acceleration, over a few years:

# %%
rule32 = accel(rule_inputs["SP500_micro"], SPAN32, 1.98)
fig, ax = plt.subplots()
window = slice("2018", "2021")
ax.plot(cap(scaled32).loc[window], label="trend forecast (EWMAC 32, capped)")
ax.plot(rule32.loc[window], label="acceleration forecast (span 32, scalar 1.98)")
ax.axhline(0, color="grey", linewidth=0.8)
ax.set_title("S&P 500: trend forecast and acceleration forecast")
ax.legend()
plt.show()

# %% [markdown]
# Notice that the acceleration line turns *before* the trend line does: when the trend peaks,
# its change has already turned negative. That is also why acceleration is noisier: it is a
# difference, and differences amplify small wiggles.
#
# ### Where the scalar comes from: the average size of the forecast
#
# A forecast's scalar is set so that its average absolute value is about 10 (03.4). The
# scalars of this rule are the book's published constants. We can see what they do by measuring
# the average absolute value of the **unscaled difference** $E_t - E_{t-N}$ (that is, the
# rule with a scalar of 1) and of the result with the published scalar, before the cap:

# %%
rows = {}
for span, scalar in RULES:
    row = {}
    for code in CODES:
        e = (
            ewmac(inputs[code].adjusted, span, 4 * span)
            / inputs[code].vol.daily_price_terms()
            * EWMAC_SCALARS[span]
        )
        diff = e - e.shift(span)
        row[f"{code}: |diff|"] = diff.abs().mean()
        row[f"{code}: |s x diff|"] = (scalar * diff).abs().mean()
    rows[f"span {span}, scalar {scalar:.2f}"] = row
size_table = pd.DataFrame(rows).T
size_table.round(2)

# %% [markdown]
# The `|diff|` columns are roughly half the target of 10, and multiplying by a scalar near 2
# brings the result to about 10 for each instrument (somewhat above it for some). So the
# published scalars do what the 03.4 scalars do. The `|s x diff|` columns are before the cap, so
# they slightly overstate the average of the final forecast (capping cuts the extremes).

# %% [markdown]
# ## BUG-017: scaling twice
#
# The original `accel` function has `scalar=7.27` as a *default* and applies it inside
# `calculate_forecast_for_accel` (the line `scaled_accel_forecast = accel_raw_forecast * scalar`,
# then the cap at ±20). The recipe's rule list also writes `scalar=1.87` and so on, but the
# runner of chapter 20 **pops** that key and never hands it to the rule. So the rule always
# used its default 7.27, capped, and then the runner multiplied by the list's scalar, uncapped.
# That is BUG-017 (the log entry covers chapters 22 to 24). In `afts3` every rule takes its
# scalar as a parameter and applies it exactly once; `accel` even *requires* it, so it cannot
# be forgotten.
#
# We can rebuild the original without touching the package, by registering a rule of our own in
# this notebook: the library's `accel` with the scalar 7.27 (capped), times the list's scalar.
# (The registration lives only in this notebook's memory; the `if` stops a re-run of the cell
# from registering it twice; and, because of that guard, an edited version of the cell only
# takes effect after a kernel restart.)

# %%
if "accel_original" not in rule_names():

    @register("accel_original")
    def accel_original(inputs: RuleInputs, fast_span: int, scalar: float) -> pd.Series:
        """BUG-017: the rule scales by its default 7.27 and caps, the runner scales again."""
        return accel(inputs, fast_span, 7.27) * scalar


original_rules = [{"rule": "accel_original", "fast_span": s, "scalar": k} for s, k in RULES]

# %% [markdown]
# First, how big is each rule's output, before the combined forecast's cap? Fixed (`afts3`)
# against original, for every instrument and rule:

# %%
rows = {}
for span, scalar in RULES:
    for code in CODES:
        fixed = accel(rule_inputs[code], span, scalar)
        original = accel(rule_inputs[code], span, 7.27) * scalar
        rows[(f"span {span}, scalar {scalar:.2f}", code)] = {
            "fixed: mean |F|": fixed.abs().mean(),
            "original: mean |F|": original.abs().mean(),
            "ratio": original.abs().mean() / fixed.abs().mean(),
            "original: share of days at +-(20 x scalar)": float(
                (original.dropna().abs() >= 20 * scalar - 1e-9).mean()
            ),
        }
bug17_table = pd.DataFrame(rows).T
bug17_table.round(2)

# %% [markdown]
# The fixed rules average close to the book's target of 10; the original rules average about
# three times that (the ratio column). The code does not say why the default is 7.27; one
# reading is that it was carried over from another rule (the value rule of 05.9 also has 7.27
# as its default), but that is a reading. The share of
# days at the extreme (last column) is large: the capped forecast is multiplied by the
# list's scalar, so on most days the rule's value is exactly $\pm 20 \times$ scalar. The
# forecast has become a sign. A sign carries no information about strength (03.4), and the
# final combined forecast is capped again at ±20 by the engine.
#
# Now the effect on a backtest. We run the original (our registered rule), the port (recipe
# 23), and compare the original with the original script's own saved output, the golden
# master `tests/fixtures/golden/23/stats.json` (the original script's output, saved by this
# project). The file is found from where `afts3` is installed, so this cell needs the
# repository checkout (an editable install, as set up in the README), not a copy of the
# package from an index:

# %%
import json
from pathlib import Path

import afts3

GOLDEN = Path(afts3.__file__).resolve().parents[2] / "tests" / "fixtures" / "golden"
original_golden = json.loads((GOLDEN / "23" / "stats.json").read_text())["aggregate"]

bt_original = run_backtest(config23.with_updates(name="accel_original", rules=original_rules), repo)
result23 = run_recipe("23")
bt23 = result23.backtest
print("original (rebuilt here): aggregate Sharpe", round(bt_original.stats["aggregate"]["sharpe_ratio"], 4))
print("original script's saved output:  aggregate Sharpe", round(original_golden["sharpe_ratio"], 4))
print("port (recipe 23):                aggregate Sharpe", round(result23.stats["aggregate"]["sharpe_ratio"], 4))
print("rebuilt original matches the saved output:",
      bool(np.isclose(bt_original.stats["aggregate"]["sharpe_ratio"], original_golden["sharpe_ratio"])))

# %% [markdown]
# Our rebuilt original reproduces the original script's output, so the rebuilt rule is the
# original behaviour, not an approximation. The port's Sharpe ratio differs from the
# original's by an amount we cannot distinguish from noise: a few instruments over a single
# history (04.2). **The notebook does not show that the fix makes the rule better.** What it
# shows is that the original was scaled in a way its own list of scalars did not intend, and
# that the fixed rule has the average size the scalars were meant to give.

# %% [markdown]
# ## BUG-022: the span that appears twice (open)
#
# The recipe's rule list is
#
# | fast span | scalar |
# |---|---|
# | 16 | 1.87 |
# | 16 | 1.90 |
# | 32 | 1.98 |
# | 64 | 2.05 |
#
# Span 16 is listed twice, with scalars that differ in the third digit. The bug log's reading
# is that the first entry was probably meant to be span 8 (the book's scalars are given for
# 8, 16, 32 and 64), but the book text was not checked and the intended list is **not
# evidenced**. So the entry stays **open** and the original list is kept in the recipe: recipe
# 23 reproduces the original as written. This is a lesson in humility: "probably a typo" is
# a hypothesis, and a hypothesis is not a fix.
#
# What does the duplicate do? The two rules share the same fast span, so they should be
# near-copies. Measure their similarity against rules of other spans, for the S&P 500:

# %%
rule_forecasts = {
    f"span {s}, scalar {k:.2f}": accel(rule_inputs["SP500_micro"], s, k) for s, k in RULES
}
corr = pd.DataFrame(rule_forecasts).corr()
corr.round(3)

# %% [markdown]
# The two span-16 rules are almost perfectly correlated, as expected: their only difference
# is a scalar that differs by a small amount. Averaging two near-identical forecasts adds
# nothing but weight: the equal-weight average of four rules gives the span-16 acceleration
# a vote of two out of four. For the instrument weights and the **forecast diversification
# multiplier** (03.6, the factor that restores the forecast's size after averaging imperfectly
# correlated rules), the config uses the table value for four rules, which assumes four
# genuinely different rules. The duplicate therefore makes the combined forecast depend more
# on one speed than the four-rule table assumes. The bug log records the effect on results
# as "none (kept)": it is a property of the recipe, not a change in the code.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the acceleration forecast by hand
#
# On `day` below, set `accel_by_hand` to the span-32 acceleration of the S&P 500: take
# `scaled32` (the scaled, uncapped EWMAC of the maths section) on `day` minus its value 32 rows
# earlier (`.shift(32)`), multiply by the scalar 1.98, and cap at ±20 (`np.clip`).

# %%
day = pd.Timestamp("2020-06-30")
accel_by_hand = None  # TODO: clip(1.98 * (scaled32 on `day` - scaled32 32 rows earlier), -20, 20)

# %%
_checks.check_close(
    accel_by_hand,
    float(accel(rule_inputs["SP500_micro"], 32, 1.98).loc[day]),
    "accel_by_hand",
)

# %% [markdown]
# ### Exercise 2: when acceleration and trend disagree
#
# The trend forecast for span 32 is `trend32` below (the library's `ewmac_forecast`).
# Set `disagree_share` to the share of days, among the days on which both forecasts have a
# value, on which one of `rule32` (the span-32 acceleration) and `trend32` is strictly
# positive and the other strictly negative. A day on which either is exactly zero counts as
# *not* disagreeing. Before computing it: would you expect it to be near 0, near 0.5 or
# near 1?

# %%
trend32 = ewmac_forecast(rule_inputs["SP500_micro"], 32)
disagree_share = None  # TODO: share of days where one forecast is strictly positive and the other strictly negative

# %%
_both = pd.concat([rule32, trend32], axis=1, keys=["a", "t"]).dropna()
_table = pd.crosstab(np.sign(_both["a"]), np.sign(_both["t"]))
_opposite = sum(int(_table.loc[i, j]) for i, j in [(1, -1), (-1, 1)] if i in _table.index and j in _table.columns)
_checks.check_close(disagree_share, _opposite / len(_both), "disagree_share")

# %% [markdown]
# ### Exercise 3: the saturated original
#
# For the S&P 500, span 32: the original's rule first caps `accel(..., 7.27)` at ±20 and then
# multiplies by 1.98; the port uses `accel(..., 1.98)` directly. Set `saturated_share` to the
# share of days (with a value) on which the capped output of `accel(..., 7.27)` sits at ±20,
# and `fixed_share` to the same share for `accel(..., 1.98)` (use `>= 20 - 1e-9`). Before
# computing: which is larger, and why? Compare with the table above.

# %%
saturated_share = None  # TODO: share of days where |accel(rule_inputs["SP500_micro"], 32, 7.27)| >= 20 - 1e-9
fixed_share = None  # TODO: the same share for accel(rule_inputs["SP500_micro"], 32, 1.98)

# %%
_d = (scaled32 - scaled32.shift(32)).dropna()
_checks.check_close(saturated_share, float((7.27 * _d).abs().ge(20 - 1e-9).mean()), "saturated_share")
_checks.check_close(fixed_share, float((1.98 * _d).abs().ge(20 - 1e-9).mean()), "fixed_share")

# %% [markdown]
# ### Exercise 4: how much does the duplicate add?
#
# Using the S&P 500 rule outputs in `rule_forecasts`, set `corr_duplicate` to the correlation
# between the two span-16 rules (scalars 1.87 and 1.90) and `corr_far` to the correlation
# between the span-16, scalar-1.90 rule and the span-64, scalar-2.05 rule. Read the two together:
# how much more alike are the duplicates than rules of two different speeds?

# %%
corr_duplicate = None  # TODO: corr(span 16 scalar 1.87, span 16 scalar 1.90)
corr_far = None  # TODO: corr(span 16 scalar 1.90, span 64 scalar 2.05)

# %%
def _pair_corr(x, y):
    joint = pd.concat([x, y], axis=1).dropna().to_numpy()
    return float(np.corrcoef(joint[:, 0], joint[:, 1])[0, 1])


_a = accel(rule_inputs["SP500_micro"], 16, 1.87)
_b = accel(rule_inputs["SP500_micro"], 16, 1.90)
_c = accel(rule_inputs["SP500_micro"], 64, 2.05)
_checks.check_close(corr_duplicate, _pair_corr(_a, _b), "corr_duplicate")
_checks.check_close(corr_far, _pair_corr(_b, _c), "corr_far")

# %% [markdown]
# ## The library way
#
# Recipe 23 (`ch23_acceleration.yaml`): four instruments, the four rules of the list (BUG-022
# kept), equal rule weights, the forecast diversification multiplier from the table, buffering.
# Costs are included (03.2). The comparison is plain trend on the same instruments: ordinary
# EWMAC rules at spans 16, 32 and 64, made with `config.with_updates` (the engine takes the
# table FDM for three rules).

# %%
plain_trend = run_backtest(
    config23.with_updates(
        name="plain_trend",
        rules=[{"rule": "ewmac", "fast_span": s} for s in (16, 32, 64)],
    ),
    repo,
)
_helpers.show_stats(
    {
        "recipe 23 acceleration": result23.stats["aggregate"],
        "plain trend (EWMAC 16, 32, 64), same instruments": plain_trend.stats["aggregate"],
    }
)

# %%
_helpers.show_stats(
    {
        code: {
            "recipe 23 Sharpe": bt23.stats[code]["sharpe_ratio"],
            "plain trend Sharpe": plain_trend.stats[code]["sharpe_ratio"],
        }
        for code in CODES
    }
)

# %% [markdown]
# Reading these honestly:
#
# - Four instruments over one history make Sharpe ratios very noisy (04.2). The rows differ,
#   but this table is not evidence that acceleration is better or worse than trend in general.
#   It describes this implementation (BUG-022 kept) on this data.
# - Compare `ann_std` with the risk target printed earlier. A maximum drawdown above 1 can
#   happen because losses are added up rather than compounded (01.1).
# - How alike are the two strategies' daily returns? That tells you whether acceleration would
#   add something new to a trend portfolio, or mostly the same bets. The correlation below
#   is for this data only.

# %%
both = pd.concat(
    [bt23.portfolio_returns, plain_trend.portfolio_returns], axis=1, keys=["accel", "trend"]
).dropna()
print("correlation of daily portfolio returns, acceleration vs plain trend:",
      round(float(both["accel"].corr(both["trend"])), 3))

# %% [markdown]
# ## Experiment
#
# Replace the duplicate by span 8, as the bug log suspects, and see what moves. We need a
# scalar for span 8, and the book's value is not in this repository, so we make our own: the
# scalar that brings the **average** of the mean absolute unscaled difference to the
# target of 10 across the four instruments (as in the size table above). This is *our*
# choice for the experiment, not the book's number, and not a fix: the experiment tells us
# how much the duplicate matters, nothing more.

# %%
span8 = 8
diffs = []
for code in CODES:
    e = (
        ewmac(inputs[code].adjusted, span8, 4 * span8)
        / inputs[code].vol.daily_price_terms()
        * EWMAC_SCALARS[span8]
    )
    diffs.append((e - e.shift(span8)).abs().mean())
scalar8 = 10 / float(np.mean(diffs))
print("our own scalar for span 8 (mean |s x diff| = 10 on average):", round(scalar8, 2))

distinct_rules = [{"rule": "accel", "fast_span": 8, "scalar": scalar8}] + [
    {"rule": "accel", "fast_span": s, "scalar": k} for s, k in RULES[1:]
]
bt_distinct = run_backtest(config23.with_updates(name="accel_distinct", rules=distinct_rules), repo)
_helpers.show_stats(
    {
        "recipe 23 (span 16 twice)": result23.stats["aggregate"],
        "spans 8, 16, 32, 64 (our scalar for 8)": bt_distinct.stats["aggregate"],
    }
)

# %% [markdown]
# Whatever the numbers say, the difference between the two rows is within what we would
# expect from noise on four instruments, so it would be a mistake to adopt one rule list over
# the other because of it. A pre-agreed decision rule (as in 05.7) would have to be written
# before looking. Other things to try:
#
# - Change the lag: subtract the scaled EWMAC from `2 * fast_span` rows earlier in your own
#   copy of the function, and watch the average size of the forecast.
# - Run acceleration on one speed at a time, using `config23.with_updates` with a single rule.
# - Look at the share of days on which the final combined forecast sits at ±20 for the port
#   and the original (use `bt23.forecasts` and `bt_original.forecasts`).

# %% [markdown]
# ## Pitfalls
#
# - **Scaling twice (BUG-017).** A rule with a default scalar, called by a runner that
#   multiplies again, saturates silently. Always look at the average size of a forecast.
# - **A near-copy is not diversification (BUG-022, open).** Two rules with the same span add
#   almost no new information, but still take up half the weight.
# - **A probable typo is not a fix.** The first span-16 rule may have been meant as 8; that is
#   a reading, not evidence. Keep the original, record the question.
# - **A difference of forecasts is noisy.** Acceleration amplifies wiggles in the trend.
# - **Acceleration can disagree with trend.** That is the point of it, but it also means a
#   strategy of both can partly cancel.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - **Acceleration** is the change in a trend forecast: the scaled, uncapped EWMAC today
#   minus its value `fast_span` rows earlier, times a scalar, capped at ±20.
# - The scalars (1.87 to 2.05) bring the average absolute forecast to about the target of
#   10; the size table in the notebook measures this.
# - **BUG-017** (fixed): the original scaled by 7.27, capped, and then multiplied by the list's
#   scalar, which made the per-rule forecasts about three times too large and saturated.
# - **BUG-022** (open): span 16 appears twice in the recipe; the first may have been meant as 8,
#   which is not evidenced. The recipe keeps the original list.
# - Acceleration and trend disagree in sign on a share of days that the notebook computes.
#
# ## Glossary terms
#
# - **Acceleration**, **Scaled EWMAC**.
# - **EWMAC**, **Forecast diversification multiplier (FDM)**, **Mean absolute forecast**,
#   **Forecast at the cap** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 23 (Strategy 23).
# - Previous: 05.9, *Value*.
# - Next: 05.11, *Skew* (Chapter 24), which closes Part V.
