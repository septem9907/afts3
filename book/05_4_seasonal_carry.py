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
# # 05.4 Seasonal carry, and look-ahead bias
#
# ## Where this comes from
#
# Carry (04.1) is the gain or loss from holding a futures contract while it rolls down the
# futures curve. For some markets it follows the **calendar**: it is high at the same time
# every year and low at another time. Chapter 15 asks whether a carry forecast would be
# cleaner if that predictable calendar swing were taken out first. The method is to
# estimate the **seasonal component** of carry, subtract it, and trade the rest. In `afts3`
# the rule is `seasonal_carry`, built on `seasonally_adjusted_carry`; the strategy is
# **recipe 15**, which runs on the euro stock index (EUROSTX) alone.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 15 (seasonally adjusted carry) |
# | Original file | `legacy/afts_original/chapter15.py` (`calculate_average_seasonal`, `calculate_shifted_avg_seasonal`, `calculate_seasonally_adjusted_carry`) |
# | `afts3` modules | `afts3.forecasts.rules.carry` (`average_seasonal`, `shifted_average_seasonal`, `seasonal_component_on_index`, `seasonally_adjusted_carry`, `seasonal_carry`), `afts3.chapters.run_recipe` |
# | Recipe id | `15` (a small Python runner, not a YAML config) |
# | Bug-log entries | [BUG-007](../docs/bug-log.md) (look-ahead, kept as a teaching example, with a causal option), [BUG-006](../docs/bug-log.md) (`ewm(5)` is a centre of mass; **open**), [BUG-004](../docs/bug-log.md) (`ewm(span)`, fixed) |
#
# What the original does, read from the code: it takes the volatility-adjusted carry (04.1),
# estimates the average seasonal pattern **over the whole data set**, subtracts it from the
# carry, adds back a version of the pattern shifted forward in time, smooths the result and
# scales it. The words "over the whole data set" are the important ones: this notebook is
# about what that does to a backtest.

# %% [markdown]
# ## Why this matters
#
# Two reasons.
#
# 1. **Seasonal carry is a real thing in some markets.** If the carry of a market is high
#    every spring for reasons that have nothing to do with how attractive the market is
#    *this* year, a forecast built from raw carry is partly a calendar. Removing the
#    calendar is a reasonable idea.
# 2. **Look-ahead bias is the classic way a backtest flatters itself.** **Look-ahead
#    bias** means using information in a backtest that was not yet available on the date you
#    pretend to have used it. The original chapter does exactly this, openly, as an
#    illustration of the method. We keep it (BUG-007) so you can *see* the bias, measure
#    it, and then switch it off. Learning to spot it is worth more than the strategy.

# %% [markdown]
# ## Learning objectives
#
# - Explain what a **seasonal component** is and how it is estimated from several years of
#   data (detrend, lay out by year, average).
# - Build the steps with pandas and check them against `average_seasonal`.
# - Explain what the **shift** does and the reason the original's own code comment gives
#   for it.
# - Define **look-ahead bias**, demonstrate it with `lookahead=True` against
#   `lookahead=False`, and test a calculation for it by editing the future.
# - Explain BUG-006 (`ewm(com=5)`) and say why it is still open.
# - Run recipe 15 and the `seasonal_carry` rule with and without look-ahead.
#
# ## Prerequisites
#
# - Notebook 04.1 (carry, vol-adjusted carry) and 04.2.
# - Notebook 03.4 (scaling and capping a forecast).

# %% [markdown]
# ## Intuition first
#
# ### A calendar inside the carry
#
# Imagine a market where the carry is, say, always a little higher in spring and lower in
# autumn, year after year. A forecast made from carry would then say "buy" every spring and
# "don't" every autumn. That is not information about this year; it is the calendar. The
# **seasonal component** is the part of carry that repeats at the same time every year.
#
# We load the volatility-adjusted carry of EUROSTX (recipe 15's first output) and look at it.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import StrategyConfig, load_config
from afts3.data.parquet import ParquetRepository
from afts3.analytics.stats import calculate_stats
from afts3.forecasts.rules.carry import (
    average_seasonal,
    seasonal_component_on_index,
    seasonally_adjusted_carry,
    shifted_average_seasonal,
)

repo = ParquetRepository()
result15 = run_recipe("15")
vac = result15.outputs["vol_adjusted_carry"]  # vol-adjusted carry of EUROSTX
print("daily rows:", len(vac), "| rows with a value:", int(vac.notna().sum()))
print("from", vac.index[0].date(), "to", vac.index[-1].date())
print("calendar years touched:", vac.index.year.nunique())

fig, ax = plt.subplots()
ax.plot(vac.loc["2015":"2020"])
ax.set_title("EUROSTX: vol-adjusted carry (Sharpe-like units)")
ax.set_ylabel("annualised carry / annual vol")
plt.show()

# %% [markdown]
# The line wobbles, and the wobble looks as if it repeats from one year to the next. How
# much of it is the calendar? To answer that we need an estimate of the seasonal component,
# and to make that estimate we need several years of data. The data set above has only a
# few years (see the printout), so every estimate in this notebook is rough.
#
# ### The trap in one sentence
#
# To estimate a seasonal pattern you average across years. If you then **subtract it from
# those same years**, the pattern has "seen" every year it is removed from, including years
# that lie in the future of the date being corrected. A trader on 1 March 2017 does not
# know the March carry of later years, yet the original method's March-2017 value
# contains it. That is look-ahead bias, and the next sections measure it.

# %% [markdown]
# ## The maths, explained
#
# Let $x_t$ be the vol-adjusted carry on day $t$. The original method has five steps; we do
# them one at a time in pandas and finish by checking against `average_seasonal`.
#
# ### Step 1: daily calendar
#
# Carry is only recorded on trading days. `resample("1D")` puts it on **every calendar day**
# and `ffill()` carries the last value forward over weekends and holidays, so that "day 100
# of the year" exists in every year.
#
# ### Step 2: detrend
#
# $$ d_t = x_t - \frac{1}{365}\sum_{j=0}^{364} x_{t-j} . $$
#
# Subtract the average of the last 365 calendar days. This removes the slow-moving *level*
# of carry (the carry could be generally higher in one year than another) and leaves the
# up-and-down within the year. The first 364 days have no full window and are NaN.
#
# ### Step 3: lay it out by year
#
# Put the detrended series in a table with one row per day of the year and one column per
# calendar year. 29 February is dropped so that every year has the same 365 rows (the
# library lays them out as the days of a notional non-leap year, 2001).
#
# ### Step 4: average across years
#
# For each day of the year, average the columns with an **exponentially weighted** mean
# (03.4 and 01.4 use the same idea over days; here it runs over *years*), and take the value
# at the latest year. That row of 365 numbers is the **average seasonal component**
# $s_\text{day}$. Recent years count more than old ones. The weights are set by
# `ewm(com=5)`, where `com` is a *centre of mass*; BUG-006 is about this setting and has
# its own section below.
#
# ### Step 5: shift, then subtract and add back
#
# The shifted seasonal is $s^\text{shift}_d = s_{d - L}$ where $L$ is the number of days
# between rolls, `int(365.25 / rolls_per_year)`, wrapping round the end of the year. The
# adjusted carry is then
#
# $$ a_t = x_t - s_{\text{day}(t)} + s^\text{shift}_{\text{day}(t)} . $$
#
# In words: take the seasonal swing out of today's carry and put in the swing from $L$
# days earlier in the notional year. The original's code comment in `shift_seasonal_series`
# gives the reason: "We want to shift forward, because eg quarterly roll, holding MARCH;
# will measure carry MARCH-JUNE from DEC to MARCH, have MARCH-JUNE carry". In other words,
# the contract you hold is not the one whose carry you measure, so the seasonal is moved to
# line up with the carry actually measured (the library's docstring says the same in its own
# words). We take the comment as the author's stated intent and do not test it further here.
# What the shift *does* is measurable, and we measure it below.
#
# Let us run steps 1 to 4 by hand.

# %%
calendar = vac.resample("1D").mean().ffill()  # step 1: every calendar day
detrended = calendar - calendar.rolling(365).mean()  # step 2
print("calendar days:", len(calendar), "| detrended days with a value:", int(detrended.notna().sum()))

no_leap = detrended[~((detrended.index.month == 2) & (detrended.index.day == 29))]
table = pd.DataFrame(
    {
        "year": no_leap.index.year,
        "day": no_leap.index.strftime("%m-%d"),
        "value": no_leap.to_numpy(),
    }
).pivot(index="day", columns="year", values="value")  # step 3
print("table shape (days x years):", table.shape)
table.loc[["01-02", "04-15", "10-01"]].round(3)

# %% [markdown]
# Each row is a day of the year and each column a year; the early columns are NaN (the
# first columns lack the 365-day window, and the first year starts part-way through). Now
# step 4, and a check against the library.

# %%
my_seasonal = table.transpose().ewm(com=5).mean().iloc[-1]  # step 4
seasonal = result15.outputs["average_seasonal"]
print(
    "same values as the library's average_seasonal:",
    bool(np.allclose(my_seasonal.to_numpy(), seasonal.to_numpy())),
)
print("calendar days in the seasonal:", len(seasonal), "| first and last:", seasonal.index[0].date(), seasonal.index[-1].date())

# %% [markdown]
# The library indexes the seasonal by the days of 2001 (a year chosen only because it is not
# a leap year). Here is the estimated pattern, with the shifted version next to it.

# %%
shifted = shifted_average_seasonal(seasonal, 4)
fig, ax = plt.subplots()
ax.plot(seasonal, label="average seasonal")
ax.plot(shifted, label="shifted seasonal (4 rolls a year)")
ax.axhline(0, color="grey", linewidth=0.8)
ax.set_title("EUROSTX: the seasonal component of vol-adjusted carry")
ax.set_xlabel("day of the (notional) year")
ax.legend()
plt.show()
print("highest day of the seasonal:", seasonal.idxmax().strftime("%d %b"), "| lowest:", seasonal.idxmin().strftime("%d %b"))
print("highest minus lowest:", round(float(seasonal.max() - seasonal.min()), 3), "| std of vol-adjusted carry:", round(float(vac.std()), 3))

# %% [markdown]
# The second printed line puts the size of the seasonal swing next to the typical size of
# carry itself, so you can see that this is not a small effect in this data set. (We do not
# claim *why* EUROSTX carry has this pattern; the data do not say.)
#
# Two edge cases of the shift and of the way the seasonal is mapped back onto real dates,
# each checked on the data rather than assumed:

# %%
shift_days = int(365.25 / 4)
print("shift_days for 4 rolls a year:", shift_days)
d = pd.Timestamp("2001-06-15")
print(
    "shifted on 15 Jun equals the seasonal",
    shift_days,
    "days earlier:",
    bool(np.isclose(shifted.loc[d], seasonal.loc[d - pd.Timedelta(days=shift_days)])),
)
d = pd.Timestamp("2001-01-10")
print(
    "wrap: shifted on 10 Jan equals the seasonal on",
    (seasonal.index[(seasonal.index.get_loc(d) - shift_days) % 365]).strftime("%d %b"),
    ":",
    bool(
        np.isclose(
            shifted.loc[d], seasonal.iloc[(seasonal.index.get_loc(d) - shift_days) % 365]
        )
    ),
)
leap = pd.DatetimeIndex(["2020-02-28", "2020-02-29", "2020-03-01"])
on_dates = seasonal_component_on_index(seasonal, leap)
print("29 Feb takes the value of 28 Feb:", bool(on_dates.iloc[1] == on_dates.iloc[0]))
print(on_dates.round(4).to_dict())

# %% [markdown]
# So the shifted series on a given day holds the seasonal from `shift_days` earlier, wrapping
# round the new year, and 29 February (which is not in the notional year) gets the value of
# the day before it.

# %% [markdown]
# ## Look-ahead bias: measuring it
#
# `seasonally_adjusted_carry(vol_adjusted_carry, rolls_per_year, lookahead=True)` follows
# the original: **one** seasonal, estimated from the whole sample, is subtracted from the
# whole history. With `lookahead=False` it is causal: for calendar year $Y$ the seasonal is
# estimated **only from data before 1 January of $Y$**, a new estimate each year.
#
# That has a price. A seasonal needs a complete notional year of detrended data (365 days
# after the 365-day window). The causal seasonal is also re-estimated only once a year, on
# 1 January, so the first causal value comes on the first 1 January after a complete notional
# year of detrended data exists: more than two years after the data start, and in practice up
# to three. Let us see where each series starts (the printout gives the first dates).

# %%
with_la = seasonally_adjusted_carry(vac, 4, lookahead=True)
causal = seasonally_adjusted_carry(vac, 4, lookahead=False)
coverage = pd.DataFrame(
    {
        "look-ahead: days with a value": with_la.groupby(with_la.index.year).count(),
        "causal: days with a value": causal.groupby(causal.index.year).count(),
        "rows": vac.groupby(vac.index.year).size(),
    }
)
print("first causal value:", causal.first_valid_index().date(), "| first look-ahead value:", with_la.first_valid_index().date())
coverage

# %% [markdown]
# Before the causal series begins there is simply no seasonal that could have been known;
# the look-ahead version "knows" one from day one, because it uses all years. (Note
# that the look-ahead result is NaN only where the carry itself is missing: it applies the
# seasonal to every date.) Everything after the first causal date is comparable, so from
# now on we compare the two over that common window.
#
# ### Test 1: how much of the calendar does each one "explain"?
#
# A fair test of a seasonal estimate: on the common window, take the detrended carry
# (step 2) and subtract each version of the seasonal; compute what share of the variance
# of the detrended carry is explained, $1 - \mathrm{Var}(\text{residual}) / \mathrm{Var}(\text{detrended})$.
# A share near 1 means the calendar pattern explains nearly everything; near 0, nothing; a
# *negative* share means subtracting the seasonal made things worse.
#
# We do this for the real carry, and for a **placebo**: a series of random numbers
# smoothed to look similar in style (span 20) and scaled to the same standard deviation as
# the real carry. It has no calendar pattern at all, by construction. Whatever a method
# "finds" in the placebo is pure overfitting.

# %%
rng = np.random.default_rng(0)
placebo = pd.Series(rng.normal(size=len(vac)), vac.index).ewm(span=20).mean()
placebo = placebo * (vac.std() / placebo.std())


def explained_share(x: pd.Series, causal: bool, start: str = "2017-01-02") -> float:
    """Share of the variance of detrended x explained by the seasonal (year by year)."""
    cal = x.resample("1D").mean().ffill()
    detr = (cal - cal.rolling(365).mean()).dropna()
    detr = detr[detr.index >= start]
    pieces = []
    for year, in_year in detr.groupby(detr.index.year):
        history = x[x.index < pd.Timestamp(year, 1, 1)] if causal else x
        pieces.append(in_year - seasonal_component_on_index(average_seasonal(history), in_year.index))
    residual = pd.concat(pieces)
    return float(1 - residual.var() / detr.var())


fit = pd.DataFrame(
    {
        "whole-sample seasonal (look-ahead)": {
            "real EUROSTX carry": explained_share(vac, causal=False),
            "placebo (no calendar)": explained_share(placebo, causal=False),
        },
        "seasonal from the past only (causal)": {
            "real EUROSTX carry": explained_share(vac, causal=True),
            "placebo (no calendar)": explained_share(placebo, causal=True),
        },
    }
)
fit.round(3)

# %% [markdown]
# Read the table in two steps.
#
# - **The placebo** has no seasonality, yet the whole-sample seasonal "explains" a positive
#   share of its variance (first column), while the causal seasonal does *not*: its share is
#   negative, meaning the estimate from past years made the placebo worse. The placebo has
#   nothing to find, so the positive share in the first cell is the part of the fit that comes
#   from the target year being inside the average (look-ahead). It is one random draw, and
#   its size depends on how many years there are: with few years, the target year is a large
#   part of the average (roughly its weight in step 4).
# - **The real carry**: the whole-sample seasonal explains a larger share than the causal
#   one. Both are well above the placebo, which says the calendar pattern in EUROSTX carry is
#   not just an artefact. The gap between the two real-data cells has two parts that this
#   table cannot separate: look-ahead (the target year is in the average) and the plain fact
#   that an estimate from more years is a better estimate. Only the placebo isolates the
#   first part. This is a single instrument and a handful of years, so do not read the
#   third decimal.
#
# ### Test 2: edit the future and see whether the past moves
#
# There is a general way to test any backtest calculation for look-ahead, without reading
# its code. **Change the data after a given date and recompute; any value before that date
# should not change.** If it does, the calculation used the future. Let us double the
# carry during 2021 and recompute the values of 2019.

# %%
vac_edited = vac.copy()
vac_edited.loc["2021"] *= 2
y2019 = slice("2019-01-01", "2019-12-31")
sensitivity = {}
for name, flag in [("look-ahead", True), ("causal", False)]:
    before = seasonally_adjusted_carry(vac, 4, lookahead=flag).loc[y2019]
    after = seasonally_adjusted_carry(vac_edited, 4, lookahead=flag).loc[y2019]
    sensitivity[name] = {
        "days of 2019 compared": int(before.notna().sum()),
        "largest change in a 2019 value": float((after - before).abs().max()),
    }
pd.DataFrame(sensitivity).T

# %% [markdown]
# Doubling the carry of 2021 changes the 2019 values of the look-ahead version and leaves
# the causal version exactly as it was. That is what "uses the future" means in practice,
# and it is a test worth running on any rule you write or borrow.

# %% [markdown]
# ## BUG-006: what does `ewm(com=5)` mean here?
#
# Step 4 averages across *years* with `ewm(com=5)`. In the original the code reads
# `ewm(5)`, and pandas takes a bare number as the **centre of mass** (01.4), not as the
# span: $\alpha = 1/(1+5)$. Compare the weight each year gets under `com=5` and under the
# reading `span=5`, for the number of years in this data set (printed earlier).

# %%
n_years = table.shape[1]


def year_weights(**kwargs) -> list[float]:
    """Weight of each year (oldest first) in the last value of an ewm over n_years."""
    return [
        float(pd.Series(np.eye(n_years)[i]).ewm(**kwargs).mean().iloc[-1])
        for i in range(n_years)
    ]


weights = pd.DataFrame(
    {"com=5 (as ported)": year_weights(com=5), "span=5 (the other reading)": year_weights(span=5)},
    index=table.columns,
)
weights.index.name = "year (oldest first)"
print("non-missing days per year column of the layout table (365 = complete):")
print(table.notna().sum().to_dict())
print("weights sum to:", weights.sum().round(6).to_dict())
weights.round(3)

# %% [markdown]
# With `com=5` the weights decline slowly from the newest year to the oldest, close to a
# plain average; with `span=5` the newest years dominate. The years in the early columns
# are empty or partly empty (step 3; the printout above says which), and the exponentially
# weighted mean skips missing values, so in practice the weights of the usable years are
# renormalised.
#
# Which one did the author intend? The bug log records it as **open**: there is no comment or
# book text that settles it. `afts3` keeps `com=5` so that recipe 15 reproduces the original's
# numbers, and writes it with the keyword so that the behaviour is explicit. Do not take
# either as "right".

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: the shift
#
# Write `my_shifted`: the shifted seasonal for `rolls_per_year = 4`, from the array
# `seasonal.to_numpy()`, as a numpy array. You have seen what it should do: each day takes
# the value from `int(365.25 / rolls_per_year)` days earlier, wrapping round the new year.
# `np.roll(array, k)` moves values `k` places forward with wrap-around. The shift is
# `int(365.25 / rolls_per_year)` places; check the direction on one date in the shift cell above.

# %%
my_shifted = None  # TODO: shift seasonal.to_numpy() by the number of days between rolls

# %%
_checks.check_true(
    None
    if my_shifted is None
    else bool(
        np.allclose(np.asarray(my_shifted, dtype=float), shifted_average_seasonal(seasonal, 4))
    ),
    "my_shifted",
    "compare your array with the library's shifted values, date by date",
)

# %% [markdown]
# ### Exercise 2: how much do the years weigh?
#
# With `com=5` and the number of years in `n_years`, how many times larger is the weight of the
# **newest** year than the weight of the **oldest**? Each year back multiplies the weight by
# $1-\alpha$, where $\alpha = 1/(1+\text{com})$. Set `newest_over_oldest`.

# %%
newest_over_oldest = None  # TODO: ratio of newest to oldest weight over n_years years

# %%
_ones = np.eye(n_years)
_oldest = float(pd.Series(_ones[0]).ewm(com=5).mean().iloc[-1])
_newest = float(pd.Series(_ones[-1]).ewm(com=5).mean().iloc[-1])
_checks.check_close(newest_over_oldest, _newest / _oldest, "newest_over_oldest")

# %% [markdown]
# ### Exercise 3: a causal seasonal for one year
#
# Compute `adj_2019`: the seasonally adjusted carry for the days of **2019**, using only the
# vol-adjusted carry **before 1 January 2019**. Steps: take `history = vac` before that date;
# estimate its `average_seasonal`; shift it (`rolls_per_year = 4`); then for the 2019 values
# `target = vac.loc["2019"]` compute `target - seasonal on target.index + shifted on
# target.index`, using `seasonal_component_on_index(series, index)`.

# %%
target = vac.loc["2019"]
adj_2019 = None  # TODO: causal adjusted carry for 2019 using only history before 2019

# %%
_checks.check_close(
    None if adj_2019 is None else np.asarray(adj_2019, dtype=float),
    causal.loc["2019"].to_numpy(),
    "adj_2019",
)

# %% [markdown]
# ### Exercise 4: your own look-ahead test
#
# Use the edit-the-future idea. In the edited data `vac_edited` (2021 doubled) compute
# `change_causal` and `change_lookahead`: the largest absolute change in the 2019 values of
# `seasonally_adjusted_carry(..., 4, lookahead=...)` when you switch from `vac` to
# `vac_edited`. One of them has a value you can know without running anything; think about
# which, and why: which years of data does each estimate use for 2019?

# %%
change_causal = None  # TODO: max abs change of the 2019 values, lookahead=False
change_lookahead = None  # TODO: max abs change of the 2019 values, lookahead=True

# %%
_checks.check_true(
    None
    if change_causal is None or change_lookahead is None
    else bool(change_causal == 0.0 and 0.01 < change_lookahead < 1.0),
    "change_causal and change_lookahead",
    "one of the two values is known from how each estimate is built; the other is a number to compute",
)

# %% [markdown]
# ## The library way
#
# The rule `seasonal_carry(inputs, span=20, rolls_per_year=None, lookahead=True,
# scalar=None)` does the whole chain: vol-adjusted carry, seasonal adjustment, an EWMA of
# span 20 (BUG-004: `span=`, not the original's `com`), the carry scalar 30 (04.1) and the
# cap at ±20. Recipe 15 is exactly this chain for EUROSTX with `rolls_per_year=4`; its last
# output is the capped carry. The catalogue has no `rolls_per_year` for EUROSTX, so the
# rule needs it as a parameter.
#
# To see the effect in a backtest, we run EUROSTX alone with three variants of the
# strategy, built from the config of recipe 10 (the plain carry strategy) and edited: the
# seasonal rule with `lookahead=True`, the same with `lookahead=False`, and the plain carry
# rule at the same span. Costs are on (03.2).

# %%
base = load_config(CONFIG_DIR / "ch10_carry.yaml").model_dump()
base["instruments"] = {"EUROSTX": {"weight": 1.0}}
base["idm"] = 1.0  # one instrument: no diversification
variants = {
    "seasonal carry, look-ahead": {"rule": "seasonal_carry", "span": 20, "rolls_per_year": 4, "lookahead": True},
    "seasonal carry, causal": {"rule": "seasonal_carry", "span": 20, "rolls_per_year": 4, "lookahead": False},
    "plain carry": {"rule": "carry", "span": 20},
}
runs = {}
for name, rule in variants.items():
    runs[name] = run_backtest(StrategyConfig.model_validate({**base, "rules": [rule]}), repo)

# The recipe's own chain and the rule give the same carry forecast:
rule_forecast = runs["seasonal carry, look-ahead"].forecasts["EUROSTX"]
print(
    "rule agrees with recipe 15's capped carry on shared dates:",
    bool(np.allclose(rule_forecast.reindex(result15.outputs["capped_carry"].index).to_numpy(), result15.outputs["capped_carry"].to_numpy(), equal_nan=True)),
)

# %% [markdown]
# That check compares two routes to the same forecast (the rule and the recipe's runner);
# they should agree, and the printout says whether they do. Now the comparison. The causal
# variant has no forecast before its first date, so we measure all three variants on the
# same window, **from the first causal date onwards**.

# %%
start = runs["seasonal carry, causal"].forecasts["EUROSTX"].first_valid_index()
print("window starts:", start.date())
window_stats = {
    name: calculate_stats(run.portfolio_returns.loc[start:]) for name, run in runs.items()
}
print(
    "portfolio return before the window, causal variant (sum of absolute daily returns):",
    float(runs["seasonal carry, causal"].portfolio_returns.loc[:start].iloc[:-1].abs().sum()),
)
_helpers.show_stats(window_stats)

# %%
forecasts = pd.DataFrame(
    {name: run.forecasts["EUROSTX"].loc[start:] for name, run in runs.items()}
)
print("correlation of the daily forecasts over the window:")
forecasts.corr().round(3)

# %%
fig, ax = plt.subplots()
ax.plot(forecasts["seasonal carry, look-ahead"].loc["2018":"2020"], label="look-ahead")
ax.plot(forecasts["seasonal carry, causal"].loc["2018":"2020"], label="causal")
ax.axhline(0, color="grey", linewidth=0.8)
ax.set_title("EUROSTX seasonal carry forecast: look-ahead versus causal")
ax.legend()
plt.show()

# %% [markdown]
# Reading this honestly:
#
# - The two seasonal forecasts are closely related (correlation table) because the
#   seasonal pattern is real in this data and both estimates find it. They do not
#   agree exactly: the differences are the part that depends on information the causal
#   version did not have.
# - Look at the Sharpe ratios in the stats table. The look-ahead version's Sharpe ratio is
#   lower than the causal one's in this window, not higher. Look-ahead bias is not a guarantee of a
#   better-looking backtest: it makes the *in-sample fit* better (test 1), and what that does
#   to returns is noisy. One instrument and a few years of returns cannot rank the three
#   variants. What the numbers do tell you is that nothing here is established; they are an
#   illustration, and the look-ahead column must not be read as something to rely on.
# - The plain carry forecast is only weakly related to the seasonal ones (correlation
#   table): subtracting a calendar pattern of this size changes the signal a great deal.
#   Whether the result is better or worse is a different question from whether it is
#   different, and this notebook does not answer it.

# %% [markdown]
# ## Experiment
#
# - Run `seasonally_adjusted_carry` with `rolls_per_year` of 1, 2 and 12. With 1 roll a year
#   the shift is `int(365.25)` days: what does the adjustment do to the carry then? (Compare
#   `adjusted - vac` with `shifted - seasonal` for that case.)
# - Estimate the seasonal from only the first half of the data and test it on the second
#   half (a simple **out-of-sample** test): how much of the second half's detrended carry
#   does it explain, using the share in test 1?
# - Test 1 on a second placebo, with a different random seed and with white noise instead of
#   the smoothed one. Does the whole-sample seasonal still find a "pattern"?
# - In your own copy of `average_seasonal`, replace `com=5` by `span=5`, and compare the
#   forecast of recipe 15 (BUG-006). How much does the choice matter with this few years?
# - Add the 2021 doubling of test 2 to a *different* year range and find the first date at
#   which the causal series first notices it.

# %% [markdown]
# ## Pitfalls
#
# - **Look-ahead bias (BUG-007).** A seasonal estimated on the whole history and applied
#   to that history is not available to a trader at the time. Test any rule by editing
#   the future (test 2), and prefer the `lookahead=False` estimate for anything you want to
#   take seriously.
# - **The causal version needs history.** It is NaN until the first 1 January after a complete
#   notional year of detrended data exists (the coverage table shows the first date). A recently listed instrument has none.
# - **Few years, so few samples per calendar day.** Each day of the seasonal averages one
#   value per year. With a short history the estimate is noisy, and the placebo test shows
#   what noise looks like when it is fitted.
# - **`ewm(5)` is not a span (BUG-006, open).** The setting is kept as `com=5`; the bug log
#   does not say the author intended it, and nor do we.
# - **Detrending removes level changes too.** A 365-day detrend treats any slow change in
#   carry as non-seasonal; only the within-year pattern is estimated.
# - **Leap days.** 29 February is dropped from the estimate and takes the previous day's
#   value when the seasonal is mapped back to dates.
# - **One instrument.** Recipe 15 is EUROSTX only. The comparison illustrates a method; it
#   does not say the method works.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - A **seasonal component** is the part of carry that repeats every year; it is estimated by
#   detrending, laying out by year, and averaging across years with an exponential
#   weighting.
# - Seasonally adjusted carry is carry minus the seasonal plus the **shifted seasonal**, the
#   seasonal from one roll interval earlier.
# - **Look-ahead bias** means using later data to compute an earlier value. The original's
#   whole-sample seasonal has it (BUG-007); `lookahead=False` estimates each year's seasonal
#   from earlier years only, at the cost of the first years of history (see the first causal date).
# - A placebo with no seasonality shows how much of a fit is overfitting; editing the future
#   and recomputing is a general test for look-ahead.
# - `ewm(com=5)` over years is a centre-of-mass setting kept from the original; whether it was
#   intended is an open question (BUG-006).
#
# ## Glossary terms
#
# - **Seasonal component**, **Seasonally adjusted carry**, **Shifted seasonal**,
#   **Look-ahead (bias)**, **Causal (no look-ahead)**, **Placebo test**,
#   **Detrending**.
# - **Centre of mass** (existing term, extended).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 15 (Strategy 15).
# - Next: 05.5, *Normalised and asset-class trend* (Chapters 17 and 18).
