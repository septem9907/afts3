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
# # 05.2 Volatility regimes
#
# ## Where this comes from
#
# Chapter 12 changed *how big* a forecast can get. Chapter 13 asks a different question:
# should the forecast depend on *how risky the market is right now compared with its own
# past*? The chapter's idea is to **attenuate** (shrink) a trend forecast when volatility
# is high relative to its history, and to boost it when volatility is low. In `afts3` that
# is the rule `ewmac_vol_regime`; the strategy is **recipe 13**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 13 (volatility regimes) |
# | Original file | `legacy/afts_original/chapter13.py` (`get_attenuation`, `calculate_normalised_vol`, `quantile_of_points_in_data_series`, `multiplier_function`, `apply_vol_regime_to_forecast`) |
# | `afts3` modules | `afts3.forecasts.rules.regime` (`normalised_vol`, `expanding_quantile`, `regime_multiplier`, `vol_attenuation`, `ewmac_vol_regime`, `carry_vol_regime`), `afts3.backtest.engine.run_backtest` |
# | Recipe id | `13` (config `examples/configs/ch13_vol_regime.yaml`) |
# | Bug-log entries | [BUG-016](../docs/bug-log.md) (and [BUG-004](../docs/bug-log.md), which also touches the carry rule used in this recipe) |
#
# Two details of the original's `__main__`, both read from the code. It switches the regime
# **on for the EWMAC rules** and **off for carry** (`APPLY_VOL_REGIME_TO_EWMAC = True`,
# `APPLY_VOL_REGIME_TO_CARRY = False`); recipe 13 follows that, so it has a plain `carry`
# rule plus three `ewmac_vol_regime` rules. The port also has a `carry_vol_regime` rule
# (the original's carry branch), which the recipe does not use.
#
# The other detail is the reason this notebook exists: the original's regime function
# **never looked at volatility**. It measured the "regime" of the *forecast* instead of
# the volatility (BUG-016). The numbers still came out and looked plausible. That makes it
# an excellent lesson in testing what code *means* rather than only what it *returns*.

# %% [markdown]
# ## Why this matters
#
# A risk-targeted strategy (Part I) already sizes positions by volatility: when vol is
# high, each contract is a bigger risk, so you hold fewer. The regime idea goes one step
# further and also *shrinks the forecast* when vol is unusually high for this market. Whether
# that is worth it is an empirical question, and a two-instrument backtest cannot settle it.
# What you can learn here is how such an adjustment is built, why it must not look into the
# future, and how a bug can hide inside a number that "looks fine".

# %% [markdown]
# ## Learning objectives
#
# - Explain what **normalised volatility** is (vol divided by its own long-run average).
# - Compute an **expanding quantile** and explain why it has no look-ahead, while a
#   full-sample percentile rank does.
# - Turn a quantile into a forecast **attenuation** (the multiplier $2 - 1.5q$, smoothed).
# - Build the attenuation yourself and check it against `vol_attenuation`.
# - Run recipe 13 and compare it with the same rules *without* the regime.
# - Describe BUG-016, show with evidence how it differs from the intent, and write a test
#   of **intent** that would have caught it.
#
# ## Prerequisites
#
# - Notebook 01.4 (volatility estimates, clustering), 03.4 (forecast, scalar, cap) and
#   04.2 (combining trend and carry).
# - Notebook 05.1 is helpful but not required.

# %% [markdown]
# ## Intuition first
#
# **Volatility clustering** (01.4) means calm periods and turbulent periods come in
# stretches. A market's volatility is therefore not just a number, it has *regimes*: a
# regime is a stretch in which volatility sits in a recognisable range, such as "unusually
# high for this market". Whether a trend rule should treat such regimes differently is
# the question chapter 13 poses; we will not assume the answer.
#
# Chapter 13 gives a mechanical recipe for "how unusual is today's vol?":
#
# 1. Divide today's volatility by its average over (up to) the last ten years. A value of
#    1 means "normal for this market"; 2 means "twice normal". This is **normalised
#    volatility**, and it lets markets with very different vol levels be compared.
# 2. Ask: of all the normalised vol values seen *so far*, what share were lower than
#    today's? That share is the **quantile**, a number between 0 and 1.
# 3. Turn the quantile into a multiplier: high quantile (vol high for its history) gives a
#    small multiplier, low quantile gives a big one.
#
# Let us look at the S&P 500 and gas data. We start with the volatility itself and its
# ten-year average (2500 business days).

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.registry import RuleInputs, register, rule_names
from afts3.forecasts.rules.regime import (
    expanding_quantile,
    normalised_vol,
    regime_multiplier,
    vol_attenuation,
)
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import EWMAC_SCALARS, cap
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
CODES = ["SP500_micro", "GAS_US"]
prices = {code: repo.daily_prices(code) for code in CODES}
vols = {code: blended_vol(p["adjusted"], p["current"]) for code, p in prices.items()}
inputs = {
    code: RuleInputs(p["adjusted"], p["current"], vols[code], None)
    for code, p in prices.items()
}

sp_vol = vols["SP500_micro"].values  # annualised vol, as a fraction of the price
sp_norm = normalised_vol(sp_vol)
sp_att = vol_attenuation(sp_vol)

fig, axes = plt.subplots(2, 1, sharex=True, figsize=(9, 6))
axes[0].plot(sp_vol, label="volatility (annualised)")
axes[0].plot(
    sp_vol.rolling(2500, min_periods=10).mean(), label="rolling 2500-day average"
)
axes[0].set_title("S&P 500: volatility and its ten-year average")
axes[0].legend()
axes[1].plot(sp_att, color="tab:green")
axes[1].axhline(1.0, color="grey", linestyle=":")
axes[1].set_title("The forecast attenuation chapter 13 derives from it")
axes[1].set_ylabel("multiplier")
plt.show()

peak = sp_norm.idxmax()
print(f"Highest normalised vol: {sp_norm.max():.2f} on {peak.date()}")
print(f"Attenuation that day:   {sp_att.loc[peak]:.2f}")

# %% [markdown]
# Notice how the attenuation (bottom panel) moves *against* volatility: it dips in the
# spikes of the top panel and recovers when vol falls. That opposite movement is the whole
# idea, and we will turn it into a test later. First, the maths.

# %% [markdown]
# ## The maths, explained
#
# ### Step 1: normalised volatility
#
# $$ n_t = \frac{\sigma_t}{\overline{\sigma}_t}, \qquad
#    \overline{\sigma}_t = \text{mean of } \sigma \text{ over the last 2500 days (at least 10)} $$
#
# - $\sigma_t$ is the day's volatility estimate (the blended vol of 01.4).
# - $\overline{\sigma}_t$ is its **rolling mean**: the average of the last 2500 business
#   days, about ten years. In the code, `vol.rolling(2500, min_periods=10).mean()`.
#   "`min_periods=10`" lets the average start after only ten observations; until then
#   $n_t$ is missing (NaN).
# - $n_t = 1$ means today is exactly average; the plot's top panel showed the numerator and
#   the denominator.
#
# ### Step 2: the expanding quantile
#
# For row $t$ (counting from 0) the code counts how many *earlier* rows had a smaller $n$,
# and divides by $t + 1$:
#
# $$ q_t = \frac{\#\{\,s < t : n_s < n_t\,\}}{t + 1} $$
#
# - "Expanding" means the set of rows being compared grows by one each day: row $t$ is
#   compared only with rows $0, \dots, t-1$. Nothing from the future enters.
# - "Strictly less" means ties do not count.
# - The denominator $t + 1$ includes today's row, so $q_t$ can never quite reach 1, even
#   for a new all-time high (the code follows the original here).
# - A missing $n_t$ counts nothing below it, so $q_t = 0$ for those rows (the printout
#   below shows what that does to the multiplier).
#
# Why does *no look-ahead* matter? Suppose you instead asked "where does today's vol rank
# among **all** the days in the dataset?" (`rank(pct=True)`). That uses days after today,
# which you cannot know in real time. A backtest that does so looks better than it could
# have been. Here is a tiny example of the expanding version:

# %%
demo = pd.Series([2.0, 7.0, 4.0, 4.0, 9.0, 1.0], name="n")
pd.DataFrame(
    {
        "n": demo,
        "expanding q": expanding_quantile(demo),
        "full-sample rank": demo.rank(pct=True),
    }
).round(3)

# %% [markdown]
# Read down the `expanding q` column. Row 0 has nothing earlier, so $q = 0$. Row 1 (value
# 7) beats the single earlier value 2: one row below, divided by 2 rows so far. Row 3 (value
# 4) ties with row 2, and a tie does not count as "below". Compare with the last column,
# which uses the whole series (including the future) for every row: it differs everywhere
# the future matters.
#
# On real data the two columns drift apart in the same way. We compare them for the S&P 500
# vol: the expanding quantile uses only the past.

# %%
full_rank = sp_norm.rank(pct=True)
sp_q = expanding_quantile(sp_norm)
gap = (sp_q - full_rank).abs()
fig, ax = plt.subplots()
ax.plot(sp_q, label="expanding quantile (past only)")
ax.plot(full_rank, label="full-sample rank (uses the future)", alpha=0.7)
ax.set_title("S&P 500 normalised vol: two ways to ask 'how unusual?'")
ax.legend()
plt.show()
print(f"Mean absolute gap between the two: {gap.mean():.3f}")
print(f"Largest quantile reached: {sp_q.max():.4f} (never quite 1)")
missing = sp_norm.isna()
print(
    f"Days with no normalised vol: {missing.sum()}; their quantile: "
    f"{sorted(set(sp_q[missing]))}, their multiplier: "
    f"{sorted(set(regime_multiplier(sp_q)[missing]))}"
)

# %% [markdown]
# ### Step 3: from quantile to multiplier
#
# $$ m_t = 2 - 1.5\, q_t $$
#
# This is a straight line: $q = 0$ (vol lower than anything seen) gives $m = 2$, $q = 1$
# (vol higher than anything seen) gives $m = 0.5$, and the middle $q = 0.5$ gives $m =
# 1.25$. If a quantile is missing (NaN) the function returns 1. Let us tabulate it.

# %%
q_grid = pd.Series([0.0, 0.25, 0.5, 0.75, 1.0], name="quantile q")
pd.DataFrame({"quantile q": q_grid, "multiplier m": regime_multiplier(q_grid)}).set_index(
    "quantile q"
).T

# %% [markdown]
# ### Step 4: smooth it
#
# A quantile can jump from day to day, so the multiplier is smoothed with an EWMA of span
# 10 (`ewm(span=10).mean()`, see 01.4 for spans). The result is the **attenuation** $a_t$:
#
# $$ a_t = \text{EWMA}_{10}(m_t) $$
#
# ### Step 5: apply it to the forecast
#
# For EWMAC the rule (`ewmac_vol_regime`) is, in words: take the risk-adjusted EWMAC (fast
# minus slow average divided by daily price vol, as in 03.4), multiply by the attenuation
# $a_t$, *then* multiply by the forecast scalar and cap at ±20:
#
# $$ f_t = \text{clip}_{\pm 20}\!\big( s \times a_t \times \text{risk-adjusted EWMAC}_t \big) $$
#
# The order matters: attenuation comes **before** the scalar and the cap. Now let us measure
# two properties of the attenuation on the two instruments.

# %%
att = {code: vol_attenuation(vols[code].values) for code in CODES}
norm = {code: normalised_vol(vols[code].values) for code in CODES}
print("Mean attenuation:")
print({code: round(float(a.mean()), 3) for code, a in att.items()})

# %% [markdown]
# The mean attenuation is **above 1**, not centred on 1. That follows from the shape of
# the maths: the quantile of a typical day is around one half, and $2 - 1.5 \times 0.5$ is
# 1.25. So on average the regime *boosts* the EWMAC forecast. The carry rule in the
# original's regime branch uses a scalar of 23 where plain carry uses 30. One reading
# (the code does not say why) is that the smaller carry scalar offsets this average boost.
# We can at least measure the ratio that reading rests on:

# %%
print(
    "30 / mean attenuation:",
    {code: round(30 / float(a.mean()), 1) for code, a in att.items()},
)

# %% [markdown]
# Gas lands close to 23 and the S&P 500 a little above it, so the ratio is
# of the same order as 23 but not an exact match; treat the link as a possible reading, not
# a fact.
#
# The attenuation should be small in the high-vol regime and large in the low-vol one. We
# group days by their normalised vol (low, middle, high thirds) and average the attenuation.

# %%
rows = {}
for code in CODES:
    terciles = pd.qcut(norm[code], 3, labels=["low vol", "middle", "high vol"])
    rows[code] = att[code].groupby(terciles, observed=True).mean()
pd.DataFrame(rows).round(3)

# %% [markdown]
# The table steps down from low to high vol for both instruments: the attenuation really
# is a decreasing function of how high vol is.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: a quantile by hand
#
# Take the toy series `toy = [5, 3, 8, 1, 9, 4, 4]`. For its *last* value (4), count by hand
# how many of the six earlier values are strictly below 4, and divide by 7 (the row count so
# far). Set `toy_q_last` to that number.

# %%
toy = pd.Series([5.0, 3.0, 8.0, 1.0, 9.0, 4.0, 4.0])
toy_q_last = None  # TODO: (earlier values strictly below 4) / 7

# %%
_checks.check_close(toy_q_last, float(expanding_quantile(toy).iloc[-1]), "toy_q_last")

# %% [markdown]
# ### Exercise 2: write the expanding quantile
#
# Write `my_quantile(values)`, taking a `pd.Series` and returning a `pd.Series` with the
# same index. Use a plain loop over the rows with NumPy comparisons: for row `i`, count
# how many of `data[:i]` are strictly less than `data[i]`, then divide by `i + 1`. (A NaN
# compares as False, so it needs no special case.) The check compares your function with
# the library's, on the toy series and on a random series with some NaN.

# %%
def my_quantile(values: pd.Series) -> pd.Series:
    # TODO: loop over rows; count strictly smaller earlier values; divide by i + 1
    return None


# %%
_rng = np.random.default_rng(11)
_noisy = pd.Series(_rng.normal(size=300))
_noisy.iloc[_rng.choice(300, 15, replace=False)] = np.nan
_mine = [my_quantile(toy), my_quantile(_noisy)]
_checks.check_true(
    None
    if _mine[0] is None
    else bool(
        np.allclose(np.asarray(_mine[0], dtype=float), expanding_quantile(toy))
        and np.allclose(np.asarray(_mine[1], dtype=float), expanding_quantile(_noisy))
    ),
    "my_quantile",
    "for row i: (data[:i] < data[i]).sum() / (i + 1); NaN rows count 0",
)

# %% [markdown]
# ### Exercise 3: is there look-ahead?
#
# Add fifty extra rows to the end of the toy series (`extended` below). How many of the
# *first seven* quantiles change when the future rows are added? Use your own
# `my_quantile` for the expanding quantile (`n_changed_expanding`) and
# `Series.rank(pct=True)` for the full-sample percentile rank (`n_changed_rank`). Compare
# with `np.isclose` and count the rows that differ.

# %%
extended = pd.concat([toy, pd.Series(np.full(50, 0.5))], ignore_index=True)
n_changed_expanding = None  # TODO: how many of the first 7 expanding quantiles change
n_changed_rank = None  # TODO: how many of the first 7 full-sample ranks change

# %%
_lib_exp = int(
    (~np.isclose(expanding_quantile(extended).iloc[:7], expanding_quantile(toy))).sum()
)
_lib_rank = int(
    (~np.isclose(extended.rank(pct=True).iloc[:7], toy.rank(pct=True))).sum()
)
_checks.check_true(
    None if n_changed_expanding is None else int(n_changed_expanding) == _lib_exp,
    "n_changed_expanding",
    "count the entries that differ between the short and the extended result",
)
_checks.check_true(
    None if n_changed_rank is None else int(n_changed_rank) == _lib_rank,
    "n_changed_rank",
    "count the entries that differ between the short and the extended result",
)

# %% [markdown]
# ### Exercise 4: build the attenuation
#
# Build `my_attenuation(vol)` for a vol series: normalise with the library's
# `normalised_vol`, take *your own* `my_quantile` of it, apply $2 - 1.5q$ with missing
# values replaced by 1, and smooth with `ewm(span=10).mean()`. Apply it to the gas
# volatility (`vols["GAS_US"].values`) and compare it with `vol_attenuation`.
#
# Your own quantile loops over every row of the gas series (the cell below prints how
# many), so it takes a moment.

# %%
def my_attenuation(vol: pd.Series) -> pd.Series:
    # TODO: normalised_vol -> my_quantile -> 2 - 1.5 q (NaN -> 1) -> ewm(span=10).mean()
    return None


# %%
gas_vol = vols["GAS_US"].values
print("rows in the gas volatility series:", len(gas_vol))
my_gas_att = my_attenuation(gas_vol)

# %%
_checks.check_true(
    None
    if my_gas_att is None
    else bool(
        np.allclose(
            np.asarray(my_gas_att, dtype=float),
            vol_attenuation(gas_vol),
            equal_nan=True,
        )
    ),
    "my_gas_att",
    "quantile first, then 2 - 1.5 q, then the span-10 EWMA",
)

# %% [markdown]
# ### Exercise 5: a test of intent
#
# A correct regime attenuation should move *against* volatility. Compute two things for the
# S&P 500 (`att["SP500_micro"]`, `norm["SP500_micro"]`):
#
# - `intent_corr`: the correlation between the attenuation and the normalised vol
#   (`Series.corr` ignores missing values);
# - `high_minus_low`: the mean attenuation on the days when normalised vol is in its
#   highest tenth minus the mean on the days when it is in its lowest tenth (use
#   `norm.quantile(0.9)` and `norm.quantile(0.1)` as cut-offs).
#
# Before you run it, decide what sign and rough size the intent demands: the multiplier can
# only range between 0.5 and 2.

# %%
intent_corr = None  # TODO: correlation of attenuation with normalised vol
high_minus_low = None  # TODO: mean attenuation in top-tenth vol days minus bottom tenth

# %%
_checks.check_true(
    None if intent_corr is None else bool(-1.0 <= intent_corr < -0.3),
    "intent_corr",
    "compare the sign and size of your correlation with the intent: should the multiplier "
    "be higher or lower when normalised vol is high, and how strongly?",
)
_checks.check_true(
    None if high_minus_low is None else bool(-1.5 <= high_minus_low < -0.2),
    "high_minus_low",
    "the multiplier lies between 0.5 and 2, so the difference lies between -1.5 and 1.5",
)

# %% [markdown]
# Keep the idea of Exercise 5 in mind: it is the test that BUG-016 fails. We come to it
# after running the recipe.

# %% [markdown]
# ## The library way
#
# Recipe 13 is a normal backtest (`examples/configs/ch13_vol_regime.yaml`):
#
# ```yaml
# instruments:
#   SP500_micro: {weight: 0.5}
#   GAS_US: {weight: 0.5}
# rules:
#   - {rule: carry, span: 60}
#   - {rule: ewmac_vol_regime, fast_span: 16}
#   - {rule: ewmac_vol_regime, fast_span: 32}
#   - {rule: ewmac_vol_regime, fast_span: 64}
# fdm: auto
# position_management: {method: buffering, buffer_fraction: 0.1}
# ```
#
# `ewmac_vol_regime(inputs, fast_span)` computes the risk-adjusted EWMAC, multiplies it by
# `vol_attenuation(inputs.vol.values)`, then applies the scalar and the cap. The engine
# combines the four forecasts with equal weights and an automatic FDM, sizes positions with
# a 20% risk target and buffers them (03.5).
#
# ### A fair comparison
#
# Does the regime help? The fair comparison is the **same four rules on the same
# instruments without the regime**: `ewmac_vol_regime` replaced by `ewmac`. We build it with
# `config.with_updates`.

# %%
result13 = run_recipe("13")
config13 = load_config(CONFIG_DIR / "ch13_vol_regime.yaml")
plain_config = config13.with_updates(
    name="plain_carry_ewmac",
    rules=[{"rule": "carry", "span": 60}]
    + [{"rule": "ewmac", "fast_span": n} for n in (16, 32, 64)],
)
plain = run_backtest(plain_config, repo)
regime = run_backtest(config13, repo)  # the same backtest as recipe 13

print("stats keys:", list(regime.stats))
_helpers.show_stats(
    {
        "recipe 13 (regime)": regime.stats["aggregate"],
        "same rules, no regime": plain.stats["aggregate"],
    }
)

# %%
_helpers.show_stats(
    {
        **{f"regime, {code}": regime.stats[code] for code in CODES},
        **{f"no regime, {code}": plain.stats[code] for code in CODES},
    }
)

# %% [markdown]
# And what does the regime do to the forecasts and to trading? Below: the mean absolute
# combined forecast (03.4 targets about 10 for a well-scaled forecast) and the contracts
# traded per year, summed over both instruments (each contract costs money to trade, 03.2).

# %%
years = len(plain.portfolio_returns) / 256
summary = pd.DataFrame(
    {
        "mean |forecast| regime": regime.forecasts.abs().mean(),
        "mean |forecast| no regime": plain.forecasts.abs().mean(),
    }
)
summary.round(2)

# %%
pd.Series(
    {
        "recipe 13 (regime)": float(
            regime.traded_positions.diff().abs().sum().sum() / years
        ),
        "same rules, no regime": float(
            plain.traded_positions.diff().abs().sum().sum() / years
        ),
    },
    name="contracts traded per year",
).round(1)

# %% [markdown]
# Reading the tables honestly:
#
# - Compare the two aggregate Sharpe ratios in the first table, then the per-instrument
#   rows. The regime does not lift both instruments: look at which one gains and which
#   loses. With two instruments and one history, a gap of this size is well within the
#   noise (04.2); it neither shows that the regime "works" nor that it does not.
# - The regime version has the larger mean absolute forecast for both instruments (as the
#   mean attenuation above, which is greater than 1, led us to expect), a higher
#   volatility of returns (`ann_std`) and more contracts traded per year. An adjustment
#   that raises the average forecast also raises the average risk taken, so part of any
#   difference in return is a difference in leverage, not in timing. More trading also
#   means more cost.
# - The comparison has one run of history for each; it is a demonstration, not evidence.

# %% [markdown]
# ## A lesson in testing intent: BUG-016
#
# The original's function is
# `apply_vol_regime_to_forecast(scaled_forecast, stdev_ann_perc)`. It receives the
# volatility as its second argument and then **never uses it**:
#
# ```python
# smoothed_vol_attenuation = get_attenuation(scaled_forecast)   # BUG-016: not stdev_ann_perc
# ```
#
# So the "normalised vol" was the *forecast* divided by its 2500-day rolling mean, and the
# attenuation was the expanding quantile of that. A forecast crosses zero, so dividing by
# its rolling mean gives a number with no meaning as a volatility regime. The bug log (see
# BUG-016) cites the evidence for the intended behaviour: the parameter is named for a vol
# series and never used, and the functions it calls are typed to take a volatility.
#
# Why was it not noticed? Because the code ran, returned numbers in the right range
# (the quantile is always between 0 and 1, so the multiplier is between 0.5 and 2), and
# produced a backtest. **A test that only checks "does it run and give a sane range" passes
# on the buggy code.** A test of *intent* asks what the output must do, such as "high vol
# means a smaller attenuation" (Exercise 5).
#
# We can reproduce the bug without touching the package: register a rule that computes the
# attenuation from the risk-adjusted forecast instead of the vol. (It feeds the
# risk-adjusted EWMAC because that is what the original passes in.) Three things to know:
# the registration lives only in this notebook's kernel memory and the package is
# unchanged; the `if` stops a re-run of this cell from registering it twice; and because of
# that guard, an edited version of the cell takes effect only after a kernel restart.

# %%
if "ewmac_regime_on_forecast" not in rule_names():

    @register("ewmac_regime_on_forecast", choices={"fast_span": EWMAC_SCALARS.keys()})
    def ewmac_regime_on_forecast(inputs: RuleInputs, fast_span: int = 64) -> pd.Series:
        """The BUG-016 mistake: the regime is measured on the forecast."""
        raw = ewmac(inputs.adjusted_price, fast_span, 4 * fast_span)
        risk_adjusted = raw / inputs.vol.daily_price_terms()
        return cap(vol_attenuation(risk_adjusted) * risk_adjusted * EWMAC_SCALARS[fast_span])


# %% [markdown]
# First the *intent* test on the S&P 500 (span 32): the correlation between each version's
# attenuation and the true normalised vol, plus a look at what the "normalised vol" of a
# forecast looks like.

# %%
risk_adj = (
    ewmac(prices["SP500_micro"]["adjusted"], 32, 128)
    / vols["SP500_micro"].daily_price_terms()
)
att_right = vol_attenuation(vols["SP500_micro"].values)
att_bug = vol_attenuation(risk_adj)
fake_norm = normalised_vol(risk_adj)

print("correlation with the real normalised vol")
print(f"  intended (from vol):      {att_right.corr(norm['SP500_micro']):+.3f}")
print(f"  BUG-016 (from forecast):  {att_bug.corr(norm['SP500_micro']):+.3f}")
print(
    "the 'normalised vol' of a forecast: "
    f"min {fake_norm.min():,.0f}, max {fake_norm.max():,.0f}, "
    f"{(fake_norm < 0).mean():.0%} of days negative"
)

# %% [markdown]
# The intended version is clearly negative, as Exercise 5 predicted. The buggy version
# fails the test: its attenuation does not fall as vol rises (here it even has the opposite
# sign; what it does depends on whatever the forecast happens to do). And its "normalised
# vol" is negative on a large share of days and reaches enormous values, which no
# volatility ratio can be. Either observation alone would have caught the bug.
#
# Now the backtest. The buggy rule differs only in what the attenuation looks at.

# %%
bug_config = config13.with_updates(
    name="bug016",
    rules=[{"rule": "carry", "span": 60}]
    + [{"rule": "ewmac_regime_on_forecast", "fast_span": n} for n in (16, 32, 64)],
)
buggy = run_backtest(bug_config, repo)
_helpers.show_stats(
    {
        **{f"intended, {k}": regime.stats[k] for k in ["aggregate", *CODES]},
        **{f"BUG-016 mistake, {k}": buggy.stats[k] for k in ["aggregate", *CODES]},
    }
)

# %% [markdown]
# The two aggregates are close, and the instruments differ in different directions. **That
# is the danger:** a bug like this does not announce itself in the performance table. The
# bug log (BUG-016) records the effect against the original script's own output, which
# also contains the BUG-004 carry smoothing issue; our single-bug reproduction here
# isolates only the regime mistake. In `afts3` the fix is that
# `vol_attenuation` takes only a volatility series, and `test_attenuation_uses_vol`
# (`tests/unit/test_regime.py`) guards it.

# %% [markdown]
# ## Experiment
#
# - Put the regime on carry as well: replace the `carry` rule by
#   `{rule: carry_vol_regime, span: 60}`. Does the aggregate change?
# - Change the smoothing span from 10 to 2 and to 50 in a copy of `vol_attenuation` (use
#   your own `my_attenuation` from Exercise 4). How does the attenuation plot change?
# - Replace `rolling(2500)` by `rolling(500)` in your own copy of `normalised_vol` (never
#   edit the package). A shorter memory means
#   today's vol is compared with only the last two years. Which days change regime?
# - Plot `att["GAS_US"]` and `norm["GAS_US"]`. Do the regimes of gas and the S&P 500
#   coincide?
# - Reproduce Exercise 5 for the buggy attenuation of the gas forecast. Is the
#   correlation negative there too?

# %% [markdown]
# ## Pitfalls
#
# - **Passing the wrong variable (BUG-016).** An argument that is accepted and ignored is a
#   warning sign. Write at least one test that fails if the function does not depend on the
#   input it is supposed to use.
# - **Tests that only check ranges.** Output in the right range does not mean the right
#   output. Test direction ("more vol, less attenuation") as well as size.
# - **Look-ahead in a percentile.** A full-sample rank uses future data. Use an expanding
#   quantile (strictly earlier rows only) and check by appending rows to see whether the
#   past changes (Exercise 3).
# - **Early history is noisy.** The first rows are compared with only a handful of earlier
#   days, so the quantile in the first years is not a reliable regime measure.
# - **Missing values are not neutral.** The quantile gives a missing row the value 0, which
#   the multiplier turns into 2 (see the printout in the maths section); the "NaN gives 1"
#   branch of `regime_multiplier` is only reached if a quantile itself is NaN. Those early
#   rows have no vol-based forecast anyway, so it is harmless here, but know which of your
#   edge cases actually runs.
# - **One backtest proves nothing.** Two instruments, one history, small differences.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - **Normalised volatility** is vol divided by its rolling 2500-day mean; its
#   **expanding quantile** is the share of earlier rows with lower values.
# - The multiplier $2 - 1.5q$ runs from 2 (calm) to 0.5 (turbulent); smoothed with an EWMA
#   of span 10 it is the **vol attenuation**, applied before the scalar and the cap.
# - Its mean is above 1, so on average it enlarges EWMAC forecasts; the recipe compared
#   with no regime changes both the forecast size and the amount of trading.
# - A full-sample rank has look-ahead; the expanding quantile has none (appending future
#   rows leaves the past unchanged).
# - BUG-016: the original measured the regime on the forecast instead of on vol. The
#   output still looked fine; only a test of intent (attenuation must fall as vol rises)
#   exposes it.
# - A two-instrument backtest cannot say whether the regime is worth it.
#
# ## Glossary terms
#
# - **Normalised volatility**, **Expanding quantile**, **Volatility regime**,
#   **Vol attenuation (regime multiplier)**, **Test of intent**.
# - **Look-ahead (bias)** (extended).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 13 (Strategy 13).
# - Robert Carver, *Systematic Trading* (2015), on volatility and position sizing.
# - Next: 05.3, *Spot trend* (Chapter 14).
