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
# # 05.7 Cross-sectional carry
#
# ## Where this comes from
#
# 05.6 asked of a *trend*: is this instrument doing better than its peers? Chapter 20
# asks the same question of **carry** (04.1): is this instrument's carry higher than the
# carry of the other instruments in its asset class? An instrument whose carry forecast is
# above its class's typical (median) carry gets a positive forecast; one below it gets a
# negative forecast. The rule is `cross_sectional_carry` (**recipe 20**).
#
# | | |
# |---|---|
# | AFTS chapter | 20 (cross-sectional carry, "relative carry") |
# | Original file | `legacy/afts_original/chapter20.py` (`relative_carry`, `median_carry_for_instrument_in_asset_class`, `median_carry_for_asset_class`, and the runner `calculate_forecast_from_function`), with the carry forecast of `chapter10.py` |
# | `afts3` modules | `afts3.forecasts.rules.cross_sectional` (`cross_sectional_carry`, `median_class_carry`), `afts3.forecasts.rules.carry` (`carry_forecast`, `smoothed_carry`), `afts3.backtest.engine` |
# | Recipe id | `20` (`examples/configs/ch20_cross_sectional_carry.yaml`) |
# | Bug-log entries | [BUG-018](../docs/bug-log.md) (**open**: the scalar 50 is applied on top of already-scaled, capped forecasts; a candidate fix was tested and rejected), [BUG-017](../docs/bug-log.md) (the runner drops the rule's `scalar`; fixed, it matters for later chapters), [BUG-004](../docs/bug-log.md) (`ewm(span)`, fixed) |
#
# What the original does, read from the code: for each instrument it computes the ordinary
# carry forecast of chapter 10 (smoothed volatility-adjusted carry, times 30, capped at ±20),
# computes the same forecast for every member of the instrument's asset class and takes their
# **median**, subtracts the median from the instrument's forecast, turns exact zeros into missing
# values, and multiplies by 50. The runner `calculate_forecast_from_function` does that
# last multiplication (the 50 is written in the recipe as `scalar=50`). The combined forecast
# is then capped at ±20 as in every other recipe. The words "already scaled and capped" are
# where this notebook's main lesson is.

# %% [markdown]
# ## Why this matters
#
# Two reasons.
#
# 1. **Carry is a market-by-market number that is hard to compare across markets**, and
#    relative carry is a way to compare. As with relative momentum (05.6), taking an
#    instrument's carry *relative to its class* removes the class-wide part, so the rule
#    bets on the difference between instruments.
# 2. **BUG-018 is a lesson in deciding on evidence.** The original multiplies a forecast that
#    is already scaled and capped by 50. That looks wrong. The obvious fix was tried against
#    a **scale test** whose decision rule had been written down *before* looking at the
#    result, and the fix failed it. So the original behaviour stays, and the entry is still
#    **open**. We rebuild the test in this notebook from its building blocks, run it, and
#    read the result. A candidate that fails a pre-agreed test is rejected even if it
#    "feels right"; and rejecting the fix does not mean the original is right.

# %% [markdown]
# ## Learning objectives
#
# - Compute a **median class carry** step by step and check it against `median_class_carry`.
# - Explain why, for a class of exactly two, the median is the mean and the two relative
#   forecasts are exact opposites.
# - Explain what happens when a class has one member, and when both members sit at the cap.
# - Measure the size of the original relative carry forecast before the cap, and the share of
#   days the final forecast is at ±20.
# - Rebuild the candidate fix of BUG-018 and the **scale test**, and read its verdict.
# - Explain BUG-017 (the runner and the `scalar` parameter).
# - Run recipe 20 and compare it with plain carry on the same instruments.
#
# ## Prerequisites
#
# - Notebook 04.1 (carry, vol-adjusted carry, the carry forecast), 05.6 (relative prices,
#   classes of two), 03.4 (scaling and capping, a target average absolute forecast of 10).

# %% [markdown]
# ## Intuition first
#
# ### Carry, compared with the neighbours
#
# Imagine a bond future with an unremarkable carry forecast of +8. Is that high or low? If
# the other bond future in its class has +15, it is low *for that class*: the class pays
# more carry elsewhere. A relative carry rule says "prefer the instrument that pays more
# than its neighbours, and avoid the one that pays less".
#
# The comparison point is the **median** of the class: the middle value of the forecasts when
# you line them up (for two values, the middle is their average; for three, the second).
# Unlike the average, the median is not pulled around by one extreme member. The class
# **includes the instrument itself**.
#
# We load the four instruments of recipe 20 (with their carry data) through the same stage
# the engine uses, and compute each instrument's ordinary carry forecast (04.1): smoothed
# vol-adjusted carry (span 90) times 30, capped at ±20.

# %%
import dataclasses

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.backtest.engine import build_universe, prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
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
print("asset classes:", dict(universe.asset_classes))

carry_f = {code: carry_forecast(universe.members[code], SPAN) for code in CODES}
pd.DataFrame(
    {
        "first carry forecast": {c: carry_f[c].first_valid_index().date() for c in CODES},
        "rows with a value": {c: int(carry_f[c].notna().sum()) for c in CODES},
        "mean |forecast|": {c: carry_f[c].abs().mean() for c in CODES},
        "share of days at +-20": {
            c: float((carry_f[c].dropna().abs() >= 20 - 1e-9).mean()) for c in CODES
        },
    }
).round(3)

# %% [markdown]
# The ordinary carry forecasts differ a lot in size: they are bigger for the bonds (US2 above
# all) than for the equity indices, and the bond forecasts sit at the cap on some days (last
# column; for US2 on many). The book's
# scalar 30 aims for an average absolute forecast of 10. Now look at the pair of bonds and
# the median line.

# %%
fig, ax = plt.subplots()
window = slice("2012", "2022")
ax.plot(carry_f["US10"].loc[window], label="US10 carry forecast")
ax.plot(carry_f["US2"].loc[window], label="US2 carry forecast")
ax.plot(
    median_class_carry(universe, "US10", SPAN).loc[window],
    color="black",
    linestyle="--",
    label="class median (bonds)",
)
ax.axhline(0, color="grey", linewidth=0.8)
ax.set_title("Carry forecasts of the two bond futures, and their median")
ax.legend()
plt.show()

# %% [markdown]
# With two members the dashed median runs exactly halfway between the two lines. The
# relative carry of each bond is its distance from that line, and the two distances are equal
# and opposite.

# %% [markdown]
# ## The maths, explained
#
# ### Relative carry
#
# Let $F^{(i)}_t$ be the carry forecast of instrument $i$ (capped at ±20) and
# $M_t$ the median of $F^{(j)}_t$ over the members $j$ of $i$'s asset class, $i$ included.
# The rule's output is
#
# $$ G^{(i)}_t = 50 \times \left( F^{(i)}_t - M_t \right) . $$
#
# In words: how far the instrument's carry forecast is above the class's middle forecast,
# times 50. The class forecasts live on the union of the members' dates; a member without a
# value on a date is skipped in the median; the median is then lined up on the instrument's own
# dates (forward-filled); and a difference that is exactly zero becomes `NaN`. The number 50 is
# what the original recipe writes as `scalar=50`; the code does not say why it is 50.
#
# Step by step for the median, checked against `median_class_carry`:

# %%
code = "US10"
peers = universe.peers(code)
side_by_side = pd.concat([carry_f[p] for p in peers], axis=1, keys=peers, sort=True)
my_median = side_by_side.median(axis=1)
library_median = median_class_carry(universe, code, SPAN)
print("class members:", peers)
print("same as the library:", bool(np.allclose(my_median, library_median, equal_nan=True)))
side_by_side.assign(median=my_median).dropna().iloc[[0, 1, 2, 500, 5000]].round(3)

# %% [markdown]
# ### A class of two: the median is the mean
#
# For two members $a$ and $b$ the middle value is their average, $M = (F^a + F^b)/2$, so
#
# $$ G^a = 50\left(F^a - \frac{F^a + F^b}{2}\right) = 25\,(F^a - F^b) = -G^b . $$
#
# Every symbol on the right is a carry forecast; the factor 25 is half of 50. For a trader:
# in a class of two there is a single bet, "carry of $a$ minus carry of $b$", and the two
# instruments take its opposite sides, at exactly the same size. We check it on the real
# forecasts, on the dates where both members have a value:

# %%
rule_out = {}
for code in CODES:
    inputs_c = dataclasses.replace(universe.members[code], universe=universe, code=code)
    rule_out[code] = cross_sectional_carry(inputs_c, SPAN)
for a, b in [("SP500_micro", "EUROSTX"), ("US10", "US2")]:
    pair = pd.concat([rule_out[a], rule_out[b]], axis=1, keys=[a, b], sort=True).dropna()
    shortcut = 25 * (carry_f[a].reindex(pair.index) - carry_f[b].reindex(pair.index))
    print(
        f"{a} / {b}: dates {len(pair)}, largest |G_a + G_b| = {(pair[a] + pair[b]).abs().max():.2e}, "
        f"largest |G_a - 25 (F_a - F_b)| = {(pair[a] - shortcut).abs().max():.2e}"
    )

# %% [markdown]
# Both are zero up to rounding error. (A caution about vocabulary: with two members, "median
# class carry" is the plain average. It starts to differ from the mean as soon as there are
# three or more members.) Why a median at all? A toy class of three:

# %%
toy = pd.Series({"A": 2.0, "B": 4.0, "C": 18.0})
print("mean:", toy.mean(), "| median:", toy.median())
print("A relative to the mean:", toy["A"] - toy.mean(), "| A relative to the median:", toy["A"] - toy.median())

# %% [markdown]
# One extreme member (C) drags the mean towards itself, so the other two both look "low" to
# it; the median stays with the middle of the group.
#
# ### When there is nothing to compare with, or nothing to tell apart
#
# Two data edges, and both change how many days the rule gives a forecast. Count them from
# the data:
#
# 1. **One member on that date.** SP500 has a peer only from the day EUROSTX has a carry
#    forecast, and US10 only from the day US2 does; and on any later date on which a peer has
#    no value (for example a holiday in one market only), the peer is skipped. With one
#    member the median *is* the instrument's own forecast, the difference is exactly zero, and
#    it becomes `NaN`.
# 2. **Both members at the cap.** For the two bonds, on days when *both* carry forecasts sit at
#    the same cap (+20 or −20), the two forecasts are identical, so the difference is exactly
#    zero and, again, `NaN`. The rule gives no forecast on those days, however strongly carry
#    points one way.

# %%
rows = {}
for a, b in [("SP500_micro", "EUROSTX"), ("US10", "US2")]:
    both = carry_f[a].dropna().index.intersection(carry_f[b].dropna().index)
    rows[f"{a} / {b}"] = {
        "first instrument: carry forecast rows": int(carry_f[a].notna().sum()),
        "first instrument: rule output rows": int(rule_out[a].notna().sum()),
        "dates with both carry forecasts": len(both),
    }
pd.DataFrame(rows)

# %% [markdown]
# (The first instrument of each pair is the first one named in its column heading.)
# For the equity pair there are no days with both at a cap (equity carry forecasts are
# small), so the rule's rows are the days with both forecasts. For the bonds, the rule has
# fewer rows than there are dates with both carry forecasts, and the gap is exactly the days on
# which both sit at the same cap (Exercise 4 asks for their share). A relative rule built on capped forecasts loses information precisely where
# carry is most extreme.
#
# ### The rule output is not capped, and it is big
#
# The rule returns $G$ as it stands (the combined forecast is capped later, by the engine,
# at ±20). Each $F$ is within ±20, so a difference is within ±40 and $G$ is within
# ±2000, against a final cap of ±20. How big is $G$ in practice? Mean absolute value before any
# cap, and the share of days the final forecast sits at ±20 (recipe 20's forecast):

# %%
result20 = run_recipe("20")
bt20 = result20.backtest
rows = {}
for code in CODES:
    final = bt20.forecasts[code].dropna()
    rows[code] = {
        "carry forecast: mean |F|": carry_f[code].abs().mean(),
        "rule output: mean |G| (before any cap)": rule_out[code].abs().mean(),
        "rule output rows": int(rule_out[code].notna().sum()),
        "final forecast: share of days at +-20": float((final.abs() >= 20 - 1e-9).mean()),
    }
original_scale = pd.DataFrame(rows).T
original_scale.round(2)

# %% [markdown]
# The book's scalars target an average absolute forecast of 10. The ordinary carry forecasts
# are of that order (first column), but the rule's output is many times bigger (second
# column), and the final forecast is at the cap on most days (last column). That is not a
# forecast that fades as carry fades (03.4): it is almost a **sign** (long or short at the
# maximum size). That is the observation behind BUG-018.

# %% [markdown]
# ## BUG-018: a decision made on evidence
#
# **The symptom.** `relative_carry` starts from a forecast that is already multiplied by 30
# and capped at ±20 (so within ±20), subtracts another such forecast, and the runner then
# multiplies by 50. The target of the book's scalars is an average absolute forecast of 10;
# the table above shows how far from it the result is.
#
# **The candidate fix.** Work with the *smoothed vol-adjusted carry* (04.1) itself instead of
# the scaled and capped forecast: take 50 × (own smoothed carry − class median of smoothed
# carry), with the zeros mapped to `NaN` as before. This is the candidate recorded in the
# bug log, which also caps it at ±20; the scale test below is measured *before* any cap, so
# the cap does not enter it. We can build it from the building blocks:

# %%
def relative_carry_candidate(code: str, span: int = SPAN, scalar: float = 50.0) -> pd.Series:
    """50 x (own smoothed vol-adjusted carry - class median of the same), zeros -> NaN."""

    def smoothed(peer: str) -> pd.Series:
        member = universe.members[peer]
        return smoothed_carry(member.carry, member.vol, span)

    own = smoothed(code)
    median = pd.concat([smoothed(p) for p in universe.peers(code)], axis=1).median(axis=1)
    relative = own - median.reindex(own.index).ffill()
    return scalar * relative.mask(relative == 0, np.nan)


candidate = {code: relative_carry_candidate(code) for code in CODES}

# %% [markdown]
# **The decision rule, fixed in advance.** Whether to adopt a change should not depend on
# whether we *like* its result after looking at it. The decision rule recorded in the
# M3 plan and the bug log (written before the test was run) is the **scale test**:
#
# > Adopt the candidate only if the mean absolute rule forecast before any cap lies in
# > [5, 20] for *every* instrument, **while** the original lies outside that window for at
# > least one instrument.
#
# One reading of the window is "within a factor of two of the book's target of 10"; the bug
# log does not say how it was chosen. Here is the test as code, and its result.

# %%
WINDOW = (5.0, 20.0)


def in_window(means: pd.Series) -> bool:
    """True if every instrument's mean |forecast| lies inside the window."""
    return bool(((means >= WINDOW[0]) & (means <= WINDOW[1])).all())


scale_table = pd.DataFrame(
    {
        "original": {c: rule_out[c].abs().mean() for c in CODES},
        "candidate": {c: candidate[c].abs().mean() for c in CODES},
        "rows: original": {c: int(rule_out[c].notna().sum()) for c in CODES},
        "rows: candidate": {c: int(candidate[c].notna().sum()) for c in CODES},
    }
)
print("mean absolute rule forecast before any cap, per instrument:")
print(scale_table.round(2))
original_ok, candidate_ok = in_window(scale_table["original"]), in_window(scale_table["candidate"])
print("original inside the window for every instrument:", original_ok)
print("candidate inside the window for every instrument:", candidate_ok)
print("adopt the candidate?", candidate_ok and not original_ok)

# %% [markdown]
# **Reading the result.**
#
# - The original is far outside the window for every instrument.
# - The candidate is inside the window for the bonds but below it for the two equity indices
#   (compare the printed numbers with the lower edge), so it fails the "every instrument"
#   condition. It is **not adopted**, and `afts3` keeps the original behaviour: recipe 20
#   matches the original script *with BUG-004 fixed* (the bug log records the Sharpe ratios of
#   the original, of the original with BUG-004 fixed, which is the port, and of the candidate).
#   The bug-log entry stays **open**.
# - A candidate that is *closer* is still a candidate that failed. The rule was set before the
#   numbers were seen, which is the point: the alternative is moving the goalposts until the
#   answer is the one you wanted.
# - Equally, failing the test does not show that the original is *right*: the printed table
#   shows it is far from the book's target of 10, and the final forecast sits at the cap on most days.
#   What the test says is that *this* fix did not meet the bar. The intended behaviour is
#   still unknown (the bug-log entry says "unclear").
# - The two instruments of a class have the same numbers (the two forecasts are opposites),
#   and the candidate has more rows for the bonds than the original (the candidate's
#   difference of uncapped values is not zero on days when the capped forecasts are both at a
#   cap).
#
# One reading of why the equity indices fail: their ordinary carry forecasts are small (the
# first table), so even half their difference, times 50, stays small. We do not need the
# explanation to apply the test, and it should not change the verdict.

# %% [markdown]
# ## BUG-017: the runner that drops the rule's scalar
#
# The original rule `relative_carry` has no scalar parameter. Its 50 is applied by the runner
# `calculate_forecast_from_function`, which *pops* `scalar` from the rule's dictionary, calls
# the rule with the remaining arguments, and multiplies the result by the popped `scalar`. For
# chapter 20 that is harmless: the rule has no scalar of its own, so the 50 is applied once.
# For rules that have their own scalar parameter (chapters 22 to 24) the popped value never
# reaches them: they scale with their default *and* the runner scales again, which is
# BUG-017 (fixed in `afts3`: every rule takes `scalar` and applies it once). Here we only
# check that the port's `scalar` parameter does what its name says:

# %%
inputs_us10 = dataclasses.replace(universe.members["US10"], universe=universe, code="US10")
default = cross_sectional_carry(inputs_us10)
explicit_50 = cross_sectional_carry(inputs_us10, scalar=50)
half = cross_sectional_carry(inputs_us10, scalar=25)
print("default equals scalar=50:", bool(np.allclose(default, explicit_50, equal_nan=True)))
print("scalar=25 is half of the default:", bool(np.allclose(half, default / 2, equal_nan=True)))

# %% [markdown]
# ### The `span` detail
#
# The original's median helpers (`median_carry_for_instrument_in_asset_class` and
# `median_carry_for_asset_class`) take a `span` but the caller does not pass it on, so they
# always use their default of 90. At the recipe's span of 90 that changes nothing. `afts3`
# forwards the span. To see that it matters in principle, compare the class median at span 30
# and span 90 for the bonds:

# %%
m30, m90 = median_class_carry(universe, "US10", 30), median_class_carry(universe, "US10", 90)
print("mean |median at span 30 - median at span 90|:", float((m30 - m90).abs().mean()))

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: a median class carry by hand
#
# On 2020-03-16, set `median_by_hand` to the median of the carry forecasts of the two equity
# instruments (SP500_micro and EUROSTX), using the forecasts in `carry_f` (`np.median` of a
# list of the two values).

# %%
day = pd.Timestamp("2020-03-16")
median_by_hand = None  # TODO: np.median of carry_f["SP500_micro"] and carry_f["EUROSTX"] on `day`

# %%
_checks.check_close(
    median_by_hand,
    float(median_class_carry(universe, "SP500_micro", SPAN).loc[day]),
    "median_by_hand",
)

# %% [markdown]
# ### Exercise 2: the two-member shortcut
#
# Use the shortcut of the maths section, $G^a = 25\,(F^a - F^b)$, to set `shortcut_value`:
# the rule's output for **SP500_micro** on `day`, from the two equity carry forecasts.

# %%
shortcut_value = None  # TODO: 25 times (SP500 carry forecast minus EUROSTX carry forecast) on `day`

# %%
_checks.check_close(shortcut_value, float(rule_out["SP500_micro"].loc[day]), "shortcut_value")

# %% [markdown]
# ### Exercise 3: the candidate's scale
#
# Without the helper above, work out the candidate fix for **US2**: 50 times the difference of
# its smoothed vol-adjusted carry (`smoothed_carry(member.carry, member.vol, 90)`, where
# `member = universe.members["US2"]`) and the class median of the same, with the median taken
# as for the two bonds. Take its mean absolute value over the dates with a value (zeros become
# `NaN`), and divide by the mean absolute value of the original rule's output for US2
# (`rule_out["US2"]`). Set `candidate_to_original_us2` to that ratio. Before computing it, is
# it above or below 1, and by roughly how much? The scale-test table
# shows the answer, so decide before you look at it.

# %%
candidate_to_original_us2 = None  # TODO: candidate mean |G| for US2 divided by the original rule's mean |G|

# %%
_checks.check_close(
    candidate_to_original_us2,
    float(scale_table.loc["US2", "candidate"] / scale_table.loc["US2", "original"]),
    "candidate_to_original_us2",
)

# %% [markdown]
# ### Exercise 4: days lost to the cap
#
# Set `share_both_capped` to the *share* of the dates on which both bond carry forecasts have a
# value (**US10** and **US2**) on which they are *both* at +20 or *both* at −20 (compare with
# `>= 20 - 1e-9`). Those are the dates the rule gives no forecast.

# %%
share_both_capped = None  # TODO: share of dates with both forecasts where both are at the same cap

# %%
_dates = carry_f["US10"].dropna().index.intersection(carry_f["US2"].dropna().index)
_checks.check_close(
    share_both_capped,
    1 - int(rule_out["US10"].reindex(_dates).notna().sum()) / len(_dates),
    "share_both_capped",
)

# %% [markdown]
# ## The library way
#
# Recipe 20 (`ch20_cross_sectional_carry.yaml`): the four instruments, one rule
# `cross_sectional_carry` with span 90 (scalar left at its default of 50), FDM, buffering. The
# rule needs the carry data and the **universe**. The comparison is the same instruments with
# the ordinary `carry` rule at span 90, made with `config.with_updates`.

# %%
plain_carry = run_backtest(
    config20.with_updates(name="plain20", rules=[{"rule": "carry", "span": SPAN}]), repo
)
print("risk target of the config:", config20.risk_target)
_helpers.show_stats(
    {
        "recipe 20 cross-sectional carry": result20.stats["aggregate"],
        "plain carry (span 90), same instruments": plain_carry.stats["aggregate"],
    }
)

# %%
_helpers.show_stats(
    {
        code: {
            "recipe 20 Sharpe": bt20.stats[code]["sharpe_ratio"],
            "plain carry Sharpe": plain_carry.stats[code]["sharpe_ratio"],
        }
        for code in CODES
    }
)

# %% [markdown]
# Reading these honestly:
#
# - Compare the realised `ann_std` of each row with the risk target printed above. A realised
#   risk far from the target is consistent with a forecast that sits at the cap and is
#   not the forecast the sizing assumed, but these tables do not prove that cause.
# - A maximum drawdown above 1 can happen because losses are added up rather than
#   compounded (01.1); do not read it as "lost more than one's money".
# - Two or four instruments over one history make Sharpe ratios noisy (04.2). Differences between
#   the rows are not evidence that relative carry is better or worse than carry in general. They
#   describe this implementation (BUG-018, open) on this data. Recipe 20 matches the original
#   with BUG-004 fixed, not the unmodified original; the bug log records both aggregate Sharpe
#   ratios, so compare this table with the BUG-004-fixed one.
# - Costs are included (03.2). Because the combined forecast jumps between the caps, positions
#   trade more than a smooth forecast would.

# %% [markdown]
# ## Experiment
#
# - Change `relative_carry_candidate` to use a different `span` (30 or 180) and see how the
#   scale test numbers move. The test is about the scalar 50; does the verdict depend on the
#   span?
# - Plot `rule_out["US10"]` clipped to ±20 over a few years next to the bond carry forecasts.
#   How often does the clipped forecast flip sign?
# - Look at the diagnostic below, then read the note after it.

# %%
# POST-HOC diagnostic: run after seeing the candidate fail; not part of the pre-agreed test.
print("post-hoc diagnostic, run after seeing the failure (not a decision):")
base = {code: float(relative_carry_candidate(code, scalar=1.0).abs().mean()) for code in CODES}
grid = np.arange(10, 205, 5)
passing = [
    float(s)
    for s in grid
    if all(WINDOW[0] <= s * m <= WINDOW[1] for m in base.values())
]
print("candidate mean |forecast| per unit of scalar:", {c: round(v, 4) for c, v in base.items()})
print(
    "scalars on the grid for which the candidate would be inside the window everywhere:",
    (min(passing), max(passing)) if passing else "none",
)

# %% [markdown]
# Some scalars would pass the scale test for the candidate. The passing range follows
# arithmetically from the window edges and the instruments' per-unit means (the mean absolute
# forecast is proportional to the scalar); it does not make those scalars better for trading.
# Do not read that as a fix. We
# looked for it *after* seeing the failure, with the answer in view, which is exactly what a
# pre-agreed rule exists to prevent. A new candidate (a different scalar) would be a new
# decision and would need its own rule, fixed beforehand, and evidence beyond the scale of
# the forecast (a forecast of the right size is not the same as a forecast with value). The
# scale test checks one thing only.

# %% [markdown]
# ## Pitfalls
#
# - **Scaling twice.** The original scales a forecast that is already scaled and capped.
#   Always check the average size of a forecast before reading a profit (BUG-018).
# - **Capped forecasts hide differences.** When both members are at the same cap the
#   difference is exactly zero, and the rule outputs nothing there.
# - **A median of two is a mean.** The "median" machinery only matters for classes of three or
#   more; with two members there is one bet and its mirror image.
# - **One member.** An instrument alone in its class has no relative carry.
# - **A pre-agreed test is only pre-agreed once.** Re-running the test with a different
#   candidate chosen *after* the result is tuning (experiment section).
# - **Open means open.** The candidate failed, the original is kept, and the intended
#   behaviour is unknown.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - **Cross-sectional carry** (relative carry) is the instrument's carry forecast minus the
#   **median class carry** (the class includes the instrument), times 50, with zeros mapped to
#   missing values.
# - With two members the median is the mean, and the two relative forecasts are exact
#   opposites, $25\,(F^a - F^b)$ and its negative.
# - Because the inputs are already scaled and capped, the rule's output is many times the
#   book's target size and the final forecast is at the cap on most days (BUG-018, open).
# - A candidate fix was tested with a **pre-registered decision rule** (the **scale test**:
#   mean absolute forecast in [5, 20] for every instrument) and rejected; the original
#   behaviour is kept. Decide on evidence with a rule fixed in advance.
# - BUG-017: the original runner drops the rule's `scalar`; irrelevant for chapter 20, fixed in `afts3`
#   for the later chapters.
#
# ## Glossary terms
#
# - **Cross-sectional carry**, **Median class carry**, **Scale test**,
#   **Pre-registered decision rule**.
# - **Carry forecast**, **Forecast at the cap**, **Mean absolute forecast**,
#   **Antisymmetric** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 20 (Strategy 20).
# - Previous: 05.6, *Cross-sectional momentum*.
# - Next: 05.8, *Breakout* (Chapter 21).
