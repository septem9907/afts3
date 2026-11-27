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
# # 09.2 Overfitting, look-ahead and how to trust a backtest
#
# ## Where this comes from
#
# Many notebooks of the book carry a warning of this kind: a Sharpe ratio from two to four instruments is noisy; a number that looks too good may contain look-ahead; do not rank recipes by a table. This notebook collects those warnings in one place and
# **measures** them. It has no chapter of its own: it draws on the whole book, and on the bug log, which is where the original scripts' look-ahead is recorded.
#
# It does three things. First, an **inventory of look-ahead** met in the book: five places where a calculation used information from after the moment it was supposed to be known, each shown with a few lines of code. Second, the **standard error of a Sharpe ratio**: how much of a
# backtest's headline number is noise. Third, **multiple testing and overfitting**: what happens when you try many ideas and keep the best one, with a seeded simulation of strategies that have no edge at all, and a small experiment that chooses a trend speed on half of one instrument's history and judges it on the other half.
#
# | | |
# |---|---|
# | AFTS chapter | none; the whole book (chapters 5, 15, 16, 25, 26 and 27 supply the look-ahead cases) |
# | Original file | `chapter15.py` (seasonal), `chapter5.py` (cost deflation), `chapter25objects_and_functions.py` (optimiser costs), `chapter16.py` (allocation), `chapter26.py` (daily values on hourly bars) |
# | `afts3` modules | `afts3.forecasts.rules.carry` (`seasonally_adjusted_carry`), `afts3.trading.costs` (`deflated_cost_per_contract`), `afts3.risk.volatility` (`blended_vol`), `afts3.portfolio.allocation` (`allocation_weight`), `afts3.timeseries` (`known_next_day`, `align_to_index`), `afts3.backtest.engine`, `afts3.analytics.stats` |
# | Recipe ids | `15` (seasonal), `16` (allocation), `25-costs-buffering` (optimiser config), `11`, `28`, `10`, `12` to `24` (the Sharpe ratios) |
# | Bug-log entries | [BUG-007](../docs/bug-log.md), [BUG-020](../docs/bug-log.md), [BUG-028](../docs/bug-log.md), [NOTE-001](../docs/bug-log.md), [NOTE-015](../docs/bug-log.md), [NOTE-024](../docs/bug-log.md); spec section 13, item C2 (cost deflation by the final volatility) |
#
# Everything here is a **description of this data**, not advice. Nothing in this notebook says that any strategy works.

# %% [markdown]
# ## Why this matters
#
# 1. **A backtest is the best case, not the typical case.** Look-ahead makes a result look better than anything you could have done at the time; trying many ideas and keeping the best makes the winner's number look better than its future. Both push in the same direction.
# 2. **The number you read hides its error.** A Sharpe ratio printed to three decimals has, for the portfolios of this book, an error bar several times the size of the differences people argue over. You should always carry the error bar with the number.
# 3. **You can test for look-ahead mechanically.** The tests of this notebook are a few lines each, and they are what you should run on anything you build or download.
# 4. **The only evidence that counts is out of sample.** Paper trading (a pretend account on live prices) is the first piece of it. A backtest is where you *find* an idea; it is not where you *prove* it.

# %% [markdown]
# ## Learning objectives
#
# - List the look-ahead cases of the book, say for each what is known too early, whether the package keeps it or removes it, and show it with a test.
# - Run two general tests for look-ahead: **edit the future** (change later data and see whether earlier results move) and **shift** (delay the signal and see whether the result collapses).
# - Compute the standard error of a Sharpe ratio, state the assumption behind it, and say what it means for a backtest of a few instruments.
# - Explain **multiple testing** and **selection bias** with a simulation of strategies that have no edge, and say how many look good by chance.
# - Judge a choice made on one part of a history on another part, and say what one such experiment can and cannot show.
#
# ## Prerequisites
#
# - 00.4 (honest expectations), 01.1 (Sharpe ratio), 04.2 (recipe 11), 05.4 (seasonal carry), 04.3 (allocation), 05.11 (the Part V wrap-up), 08.3 (the standard error first used).

# %% [markdown]
# ## Intuition first
#
# ### Two ways a backtest lies
#
# Imagine a friend who tells you the winning lottery numbers **after** the draw and asks you to judge his forecasting skill. That is **look-ahead**: information from after the decision leaked into it. His record is perfect and worthless.
#
# Now imagine a hundred friends each guessing the numbers; you praise the one who got the most right. That is **selection**: with enough guessers somebody looks skilled by luck. His record is real, but it tells you little about the next draw.
#
# A backtest can suffer from both. The first is a **bug** (a line of code that peeks) and can be found and removed. The second is a **property of how you use the backtest** (how many ideas you tried before you kept one) and can only be managed, by counting your tries, demanding more evidence for the best of many, and by looking at data the choice never saw.
#
# ### What "known at the time" means
#
# A daily bar is stamped at midnight of its date but its closing price exists only at the end of that day. A decision on day $t$ may use anything up to the close of day $t$, and its profit is earned on day $t+1$ and later; the packages' P&L lags positions
# by one day for exactly this reason (01.2). Look-ahead is any value that, at the moment of the decision, was not yet knowable. We now meet five, one at a time.
#
# First the set-up: imports, a helper that runs the "edit the future" test, and the data we reuse.

# %%
import time
from math import erfc, sqrt

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, RECIPES, recipe_ids, run_recipe
from afts3.config.models import StrategyConfig, load_config
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.carry import seasonally_adjusted_carry
from afts3.portfolio.allocation import allocate_between_strategies, allocation_weight
from afts3.risk.volatility import blended_vol
from afts3.timeseries import align_to_index, known_next_day
from afts3.trading.costs import deflated_cost_per_contract

repo = ParquetRepository()
T0 = time.perf_counter()
N_DAYS = BUSINESS_DAYS_IN_YEAR


def sharpe(returns: pd.Series) -> float:
    """Annualised Sharpe ratio of a daily return series (the package's statistic)."""
    return float(calculate_stats(returns.dropna())["sharpe_ratio"])


def edit_the_future(fn, series: pd.Series, cut: str, bump: float = 1.0) -> tuple[int, float]:
    """The edit-the-future test.

    Add `bump` to every value of `series` after the date `cut`, run `fn` on the original and on the edited
    series, and compare the results **on dates up to `cut`**. A calculation that only uses the past gives
    the same numbers there. Returns (how many of those dates changed, the largest change).
    """
    edited = series.copy()
    edited[edited.index > pd.Timestamp(cut)] += bump
    before, after = fn(series), fn(edited)
    gap = (before - after)[before.index <= pd.Timestamp(cut)].abs()
    return int((gap > 1e-12).sum()), float(gap.max())


print("set-up done; business days in a year (the package's constant):", N_DAYS)

# %% [markdown]
# ## An inventory of look-ahead
#
# ### 1. BUG-007: the seasonal estimated from the whole history
#
# 05.4 built a **seasonal** adjustment of the carry forecast: the average carry for each time of the year, subtracted from the carry. The original estimates that average from the **whole** sample and applies it to every date of the same sample, so the adjustment of 2015 knows about carry
# in 2021 ([BUG-007](../docs/bug-log.md)). The package keeps this as the default (`lookahead=True`, so recipe 15 reproduces the original) and offers `lookahead=False`, where the seasonal of calendar year $Y$ is estimated from data **before** 1 January of $Y$.
#
# The edit-the-future test: add one to the carry series **after** a cut date; earlier adjusted values must not move. A causal calculation passes; a calculation that looks ahead does not.

# %%
vol_adjusted_carry = run_recipe("15").outputs["vol_adjusted_carry"]  # EUROSTX, recipe 15's first output
CUT_SEASONAL = "2019-12-31"
rows = {}
for flag in (True, False):
    fn = lambda s, f=flag: seasonally_adjusted_carry(s, 4, lookahead=f)
    changed, largest = edit_the_future(fn, vol_adjusted_carry, CUT_SEASONAL)
    rows[f"lookahead={flag}"] = {
        "dates up to the cut with a value": int(fn(vol_adjusted_carry)[:CUT_SEASONAL].notna().sum()),
        "of them changed by editing the future": changed,
        "largest change": largest,
    }
seasonal_table = pd.DataFrame(rows).T
print(f"carry series: {vol_adjusted_carry.index[0].date()} to {vol_adjusted_carry.index[-1].date()} | one added to every value after {CUT_SEASONAL}")
seasonal_table

# %% [markdown]
# **Read the table.** With `lookahead=True` the values on dates up to the cut **do** change when only later data change (the middle column): the adjustment of a past day depends on the future. With `lookahead=False` none change.
# The cost of the causal version is also visible: it has fewer dates with a value, because the first causal seasonal needs a 365-day detrend followed by 365 complete days of earlier data, so it starts two to three years into the data (05.4, BUG-007). Removing look-ahead removes both bias and some data.
#
# ### 2. Cost deflation by the final volatility (spec section 13, item C2; NOTE-001)
#
# 03.2 scaled the cost per contract back through history in proportion to volatility: the cost on day $t$ is the cost today times $\sigma_t/\sigma_{\text{last}}$. The step divides by $\sigma_{\text{last}}$, the **last** volatility in the series.
# So the cost charged on a day in 2008 depends on the volatility at the very end of the data. This is Carver's deliberate method (costs assumed proportional to volatility), recorded as kept ([NOTE-001](../docs/bug-log.md)), but it **is** future information.
# We test it by **truncating**: compute the cost per contract from all the data, then from the data up to 2008 only, and compare the dates both have.

# %%
sp500 = repo.daily_prices("SP500_micro").dropna()
CUT_COST = pd.Timestamp("2008-12-31")
cost_today = 0.875  # the cost per contract of 03.2, for the shape of the test
full_cost = deflated_cost_per_contract(blended_vol(sp500["adjusted"], sp500["current"]), cost_today)
cut_data = sp500[sp500.index <= CUT_COST]
short_cost = deflated_cost_per_contract(blended_vol(cut_data["adjusted"], cut_data["current"]), cost_today)
both = pd.concat([full_cost, short_cost], axis=1, keys=["all the data", "data to the cut"]).dropna()
both = both[both.index <= CUT_COST]
ratio = both["all the data"] / both["data to the cut"]
print(f"dates compared: {len(both)} (to {both.index[-1].date()}) | cost on the last of them, all data: {both['all the data'].iloc[-1]:.3f}, data to the cut: {both['data to the cut'].iloc[-1]:.3f}")
print(f"ratio of the two cost series: smallest {ratio.min():.3f}, largest {ratio.max():.3f}")
both.loc["2008-09-29":"2008-10-03"].round(3)

# %% [markdown]
# **Read the output.** The two series differ on every date, by a **constant factor** (the ratio is the same every day): the shape of the cost over history is causal, but its **level** is set by the last volatility, so a different end of data rescales all history.
# In the daily pipeline of 04.2 this only affects the cost *charged* in the P&L, not the positions, so the effect is a level shift of reported costs. That is why the package keeps it by default.
#
# ### 3. NOTE-015: the optimiser's cost penalty reaches the trades
#
# The dynamic optimisation of 06.3 uses a **cost penalty** in choosing whole-contract positions, and the penalty uses the same deflated cost. Now the future-dependent number sits inside a **decision**, so decisions in the past change when later data arrive
# ([NOTE-015](../docs/bug-log.md)). We test it on recipe 25-costs-buffering's configuration by truncating the daily prices (a small wrapper repository that cuts every instrument's prices after a date) and comparing the positions on the dates both runs have.
# The control is the same configuration with the cost penalty switched off (`cost_multiplier` zero, **cost penalty off, tracking-error buffer kept**): the plain optimiser, which the bug log says is causal.

# %%
class TruncatedRepository:
    """A repository whose daily prices stop after `end`; everything else is delegated to the real one."""

    def __init__(self, inner, end: str):
        self._inner, self._end = inner, pd.Timestamp(end)

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def daily_prices(self, code: str) -> pd.DataFrame:
        frame = self._inner.daily_prices(code)
        return frame[frame.index <= self._end]


config25 = load_config(CONFIG_DIR / "ch25_costs_and_buffering.yaml")
CUT_OPT = "2018-12-31"
print("first price date of each instrument:", {c: str(repo.daily_prices(c).index[0].date()) for c in config25.instruments})
print("the cut is after every instrument has started:", all(repo.daily_prices(c).index[0] <= pd.Timestamp(CUT_OPT) for c in config25.instruments))
t = time.perf_counter()
rows = {}
for label, cfg in (
    ("with the cost penalty (recipe 25-costs-buffering)", config25),
    ("without it (plain optimiser)", config25.with_updates(position_management={"cost_multiplier": 0})),
):
    full = run_backtest(cfg, repo).traded_positions
    cut = run_backtest(cfg, TruncatedRepository(repo, CUT_OPT)).traded_positions
    assert full.loc[cut.index].index.equals(cut.index)
    differs = (full.loc[cut.index] != cut) & ~(full.loc[cut.index].isna() & cut.isna())
    rows[label] = {"dates compared": len(cut), "dates with any position changed": int(differs.any(axis=1).sum()), **{f"changed, {c}": int(differs[c].sum()) for c in cut.columns}}
optimiser_table = pd.DataFrame(rows).T
print(f"four backtests took {time.perf_counter() - t:.1f} s")
optimiser_table

# %% [markdown]
# **Read the table.** With the cost penalty, positions on dates *before* the cut change when the data after the cut are removed: on a minority of the dates compared, but not a negligible one (the second column against the first), and by instrument as the per-instrument columns show. Without the penalty
# nothing changes: the plain optimiser is causal. The counts here are **ours**, on the package's data and a cut of our choosing; the bug log quotes counts for the original on another cut. The effect is real in the *method*; it does not by itself show how
# much the reported Sharpe ratio is flattered, which this test does not measure.
#
# ### 4. BUG-020: a weight that knows today's return
#
# 04.3 allocated between a trend and a carry leg with a weight built from their relative performance. The original's weight for day $t$ includes day $t$'s returns and is multiplied by day $t$'s returns ([BUG-020](../docs/bug-log.md), fixed with `lag=1`).
# Two views: the edit-the-future cousin for a *same-day* leak (change **one** day's return and see whether **that day's** weight moves), and the effect on the Sharpe ratio of the allocated portfolio, next to its standard error (section on the standard error below).

# %%
result16 = run_recipe("16")
trend, carry = result16.outputs["perc_return_agg_trend"], result16.outputs["perc_return_agg_carry"]
RISK_TARGET = 0.20
DAY = trend.index[5000]
bumped = trend.copy()
bumped.loc[DAY] += 0.05
rows = {}
for lag in (0, 1):
    weight = allocation_weight(trend, carry, RISK_TARGET, lag=lag)
    weight_bumped = allocation_weight(bumped, carry, RISK_TARGET, lag=lag)
    allocated = allocate_between_strategies(trend, carry, weight).dropna()
    rows[f"lag={lag}"] = {
        "weight on the bumped day moves by": float(weight_bumped.loc[DAY] - weight.loc[DAY]),
        "Sharpe ratio of the allocated portfolio": sharpe(allocated),
        "years": len(allocated) / N_DAYS,
    }
bug020 = pd.DataFrame(rows).T
print(f"one day's trend return raised by 0.05 on {DAY.date()}")
bug020

# %% [markdown]
# **Read the table.** With `lag=0` the weight of the bumped day moves (the weight knows the day's return); with `lag=1` it does not. The Sharpe ratio is higher with the leak, but the difference between the two rows is small next to the sampling error
# of either (we compute that error properly below): the leak flatters the result. Compare the gap between the two Sharpe ratios with the standard errors computed in the next section (the "years" column here gives the length of the sample). A small look-ahead is dangerous not because it is big but because
# **you cannot see it in the number**; only the test finds it.
#
# ### 5. BUG-028: daily values used before they exist
#
# Chapters 26 and 27 trade hourly bars with daily inputs (the average position, the equilibrium price, the volatility). A daily value is stamped at **midnight** of its date but holds a price from later that day. The original gives every hourly bar of day $t$ the daily value of day $t$:
# the bar at ten in the morning sees a price that does not exist until the evening ([BUG-028](../docs/bug-log.md); the time of day the daily price represents is not constant, [NOTE-026](../docs/bug-log.md), but the finding does not depend on it). The fix
# is `known_next_day`: a value counts from the **next** midnight. A toy example with invented values (`100`, `110`, `90` on three days) and the evening as the moment a daily value is produced.

# %%
daily = pd.Series([100.0, 110.0, 90.0], index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]), name="daily value")
PRODUCED_AT = pd.Timedelta(hours=21)  # invented: the day's value exists from 21:00 of its own day
bars = pd.DatetimeIndex([f"{day} {hour}" for day in daily.index.strftime("%Y-%m-%d") for hour in ("10:00", "15:00", "21:00")])
origin = pd.Series(daily.index.values, index=daily.index)  # which day's value a stamp carries
toy = pd.DataFrame(index=bars)
toy["value, own date"] = align_to_index(daily, bars)
toy["value, known next day"] = align_to_index(known_next_day(daily), bars)
for name, stamps in (("own date", align_to_index(origin, bars)), ("known next day", align_to_index(known_next_day(origin), bars))):
    toy[f"hours before the value existed ({name})"] = (pd.to_datetime(stamps) + PRODUCED_AT - bars) / pd.Timedelta(hours=1)
print(toy.round(1).to_string())

fig, ax = plt.subplots(figsize=(9, 4))
x = np.arange(len(bars))
ax.bar(x - 0.2, toy["hours before the value existed (own date)"].to_numpy(), width=0.4, label="own date (the original)")
ax.bar(x + 0.2, toy["hours before the value existed (known next day)"].to_numpy(), width=0.4, label="known next day (the package)")
ax.axhline(0, color="black", linewidth=0.6)
ax.set_xticks(x)
ax.set_xticklabels([b.strftime("%a %H:%M") for b in bars], rotation=45)
ax.set_ylabel("hours the bar peeks ahead")
ax.set_title("Toy: how far ahead of its own existence each bar's daily value is")
ax.legend()
plt.show()

# %% [markdown]
# **Read the table and the chart.** Under the original's rule the morning and afternoon bars of each day see a value that does not exist yet (the positive bars; an empty cell is a bar before any value exists); even the evening bar sees it at the very moment it appears.
# Under `known_next_day` no bar sees a value from the future: every bar sees the previous day's value, and the first day has none. The price of the fix is that the information is a day staler. That is the right trade: **a result that needs the future is not a result.**
# (07.2 measured the effect on the real recipe: the unlagged version looked better.)
#
# ### The inventory, side by side
#
# | Case | What is known too early | Package default | Test used above |
# |---|---|---|---|
# | BUG-007 seasonal carry | the seasonal of earlier years, from the whole sample | kept (`lookahead=True`), `False` removes it | edit the future |
# | NOTE-001 / C2 cost deflation | the last volatility sets the level of historical costs | kept (book method); affects reported costs | truncate |
# | NOTE-015 optimiser costs | the same, inside the trading decision | kept (book method, in the cost variant) | truncate and compare positions |
# | BUG-020 allocation weight | the same day's returns | fixed (`lag=1`) | bump one day |
# | BUG-028 daily values on hourly bars | the day's price, from later that day | fixed (`known_next_day`) | toy with stamps |
#
# ### A second test: shifting
#
# Edit-the-future needs you to be able to change inputs and rerun. The other test needs only the **output**: **delay the signal** by one more day, then another, and watch the Sharpe ratio. A signal that is honest loses little when delayed a day
# (information a day older is nearly as good); a signal that contains tomorrow loses a lot, because the delay removes exactly what it was cheating with. We apply it to the allocation weight, with `lag` from zero to three days.

# %%
rows = {}
for lag in range(4):
    allocated = allocate_between_strategies(trend, carry, allocation_weight(trend, carry, RISK_TARGET, lag=lag)).dropna()
    rows[f"delay {lag} days"] = {"Sharpe ratio": sharpe(allocated)}
delay_table = pd.DataFrame(rows).T
delay_table["change from the previous row"] = delay_table["Sharpe ratio"].diff()
delay_table

# %% [markdown]
# **Read the table.** Here the largest drop is from the leaky version (`lag=0`) to the first honest one (`lag=1`), and later delays change the Sharpe ratio less (the last column): the weight is smoothed over many days, so its leak is small, and the shift test shows it as a small step.
# A leak in a **fast** signal would be a large step. Exercise 2 plants one.

# %% [markdown]
# ## The maths, explained
#
# ### The standard error of a Sharpe ratio
#
# A Sharpe ratio is **estimated** from a sample of returns, and a different sample would give a different number. The **standard error** is the typical size of that difference. For a yearly Sharpe ratio estimated from daily returns, a common approximation is
#
# $$\text{SE}(\widehat{\text{SR}})\approx\sqrt{\frac{1+\widehat{\text{SR}}^{\,2}/2}{Y}}.$$
#
# - $\widehat{\text{SR}}$ is the estimated yearly Sharpe ratio (the hat means "estimated from data").
# - $Y$ is the **number of years** of data: the number of daily returns divided by the business days in a year ($N$ above).
# - The "1" is the part that comes from the noise in the *mean* return: more years, a smaller error, in proportion to $1/\sqrt{Y}$. Four times as many years halve the error.
# - The $\widehat{\text{SR}}^{\,2}/2$ is the part that comes from the noise in the estimated *standard deviation*, which matters little for a Sharpe ratio near zero.
#
# **The assumption, plainly:** the daily returns are **independent and identically distributed** (i.i.d.): each day is a fresh draw from the same distribution, with no memory. Real returns are not quite like that: volatile days come in clusters, and the tails are fatter than a bell curve.
# Our numbers are therefore approximate. As a check that does not use the formula we also compute a **bootstrap**: resample the same days with replacement (also i.i.d., but with the data's actual tails), recompute the Sharpe ratio 500 times with a fixed seed, and take the standard deviation of those.
#
# One more detail. If the returns are independent *daily*, the second term is smaller than the formula above says (the exact expression for daily returns divides $\widehat{\text{SR}}^{\,2}/2$ by $N$). We keep the simpler form of Part VIII, which is slightly larger, and print the daily version beside it: at the Sharpe ratios of this book the two agree to within a few percent.
#
# **What it means for a trader.** A rule of thumb follows: the error is about $1/\sqrt{Y}$ for a small Sharpe ratio, and to tell a Sharpe ratio from zero with some confidence it should be at least about **two standard errors** away (a **t-ratio** of two: the estimate divided by its error).

# %%
def sharpe_se(returns: pd.Series, n_boot: int = 500, seed: int = 1) -> dict[str, float]:
    """Sharpe ratio, its standard error (formula, daily variant, bootstrap) and the years of data."""
    r = returns.dropna()
    years = len(r) / N_DAYS
    sr = sharpe(r)
    rng = np.random.default_rng(seed)
    draws = r.to_numpy()[rng.integers(0, len(r), size=(n_boot, len(r)))]
    boot = draws.mean(axis=1) / draws.std(axis=1, ddof=1) * np.sqrt(N_DAYS)
    return {
        "years": years,
        "Sharpe ratio": sr,
        "SE (formula)": float(np.sqrt((1 + sr**2 / 2) / years)),
        "SE (daily variant)": float(np.sqrt((1 + sr**2 / (2 * N_DAYS)) / years)),
        "SE (bootstrap)": float(boot.std()),
    }


recipe_returns = {rid: run_recipe(rid).backtest.portfolio_returns.dropna() for rid in ("11", "28")}
se_table = pd.DataFrame({f"recipe {rid}": sharpe_se(r) for rid, r in recipe_returns.items()}).T
se_table["Sharpe ratio / SE"] = se_table["Sharpe ratio"] / se_table["SE (formula)"]
se_table["lower, 2 SE"] = se_table["Sharpe ratio"] - 2 * se_table["SE (formula)"]
se_table["upper, 2 SE"] = se_table["Sharpe ratio"] + 2 * se_table["SE (formula)"]
print("samples:", {f"recipe {rid}": f"{r.index[0].date()} to {r.index[-1].date()}" for rid, r in recipe_returns.items()})
se_table.round(3)

# %%
fig, ax = plt.subplots(figsize=(6, 3.5))
ax.errorbar(range(len(se_table)), se_table["Sharpe ratio"], yerr=2 * se_table["SE (formula)"], fmt="o", capsize=5)
ax.axhline(0, color="black", linewidth=0.6)
ax.set_xticks(range(len(se_table)))
ax.set_xticklabels(se_table.index)
ax.set_ylabel("Sharpe ratio, with plus and minus 2 SE")
ax.set_title("Recipes 11 and 28: the Sharpe ratio and its error bar")
plt.show()

# %% [markdown]
# **Read the table.** Recipe 11 uses the whole of the data; recipe 28 starts later (the "years" column), so its error is a little larger. The bootstrap standard error is within a few percent of the formula's (the SE columns; here a little smaller), and
# the daily variant is hardly different. For recipe 11 the Sharpe ratio is **positive** and its two-standard-error band only just clears zero (the lower bound in the table); recipe 28's band **contains zero**
# (and its Sharpe ratio is negative, 08.1 to 08.3). The width of the band is the point: even for recipe 11, with the years of data in the table, on **two** instruments, the band is wide enough to hold Sharpe ratios that would make a very different strategy.
# And this is the *statistical* error alone: it says nothing of look-ahead, nothing of the choices made after looking at the data, and nothing of whether the future looks like the sample.

# %% [markdown]
# ## Build it yourself
#
# Three exercises: the standard error (now), a planted look-ahead and counting lucky strategies (both placed after the sections they need, so that you have met the tools first).
#
# ### Exercise 1: how long until a Sharpe ratio is believable?
#
# Take recipe 10 (carry on its own, 04.1): `returns10` below. Compute, **by hand**:
#
# - `sr10`: its yearly Sharpe ratio, from the mean and standard deviation of the daily returns;
# - `se10`: its standard error by the formula above (with $Y$ the years of data);
# - `years_needed`: how many years of data a strategy **with this same Sharpe ratio** would need for the Sharpe ratio to be two standard errors from zero.

# %%
returns10 = run_recipe("10").backtest.portfolio_returns.dropna()
sr10 = None  # TODO: yearly Sharpe ratio of returns10 from its mean and standard deviation
se10 = None  # TODO: standard error of that Sharpe ratio
years_needed = None  # TODO: years of data for sr10 to be two standard errors from zero

# %%
_boot = sharpe_se(returns10)
_checks.check_close(sr10, sharpe(returns10), "sr10")
_checks.check_true(
    None if se10 is None else abs(se10 / _boot["SE (bootstrap)"] - 1) < 0.2,
    "se10",
    "an independent bootstrap of the same returns gives an error of nearly this size; check the years of data and the square root",
)
_sr_boot = float(_boot["Sharpe ratio"])
_needed = 4 * (1 + _sr_boot**2 / 2) / _sr_boot**2 if abs(_sr_boot) > 1e-6 else np.inf  # SR = 2 SE, solved for Y; no finite answer at SR = 0
_checks.check_close(years_needed, _needed, "years_needed", rtol=1e-3)

# %% [markdown]
# ## Multiple testing
#
# ### The thirteen recipes of Part V
#
# Part V (05.1 to 05.11) tried **thirteen** recipes, numbered 12 to 24 (twelve of them have a Sharpe ratio: recipe 15 computes a forecast and runs no backtest, so it has none; the table below has twelve rows), each changing one thing about the trend-and-carry forecast, except recipe 16, which is the allocation of 04.3, on a handful of instruments. The wrap-up table printed their Sharpe ratios and warned against ranking. Here is the ranking problem in numbers.
# We run them again and put each Sharpe ratio next to its standard error.

# %%
part_v = [rid for rid in recipe_ids() if rid.isdigit() and 12 <= int(rid) <= 24]
rows = {}
for rid in part_v:
    res = run_recipe(rid)
    stats = res.stats.get("aggregate") or res.stats.get("allocated")
    if stats is None:
        continue
    returns = res.backtest.portfolio_returns if res.backtest is not None else res.outputs["perc_return_allocated"]
    years = len(returns.dropna()) / N_DAYS
    rows[rid] = {"title": RECIPES[rid].title, "years": years, "Sharpe ratio": stats["sharpe_ratio"], "SE": np.sqrt((1 + stats["sharpe_ratio"] ** 2 / 2) / years)}
part_v_table = pd.DataFrame(rows).T
part_v_table[["years", "Sharpe ratio", "SE"]] = part_v_table[["years", "Sharpe ratio", "SE"]].astype(float)
part_v_table["Sharpe ratio / SE"] = part_v_table["Sharpe ratio"] / part_v_table["SE"]
best = part_v_table["Sharpe ratio"].idxmax()
print(f"recipes in Part V (ids 12 to 24): {len(part_v)} | of them with a Sharpe ratio: {len(part_v_table)} (recipe 15 runs no backtest)")
print(f"best: recipe {best} ({part_v_table.loc[best, 'title']}) with Sharpe ratio {part_v_table.loc[best, 'Sharpe ratio']:.3f}, {part_v_table.loc[best, 'Sharpe ratio / SE']:.1f} standard errors from zero")
print(f"recipes at least two standard errors above zero: {int((part_v_table['Sharpe ratio / SE'] >= 2).sum())} | below zero: {int((part_v_table['Sharpe ratio'] < 0).sum())}")
part_v_table.round(3)

# %% [markdown]
# **Read the table.** Several recipes are two or more standard errors above zero, one is negative, and the best is the one printed above. Is the best "the best idea"? Two warnings, one in each direction:
#
# - **The winner's number is biased upwards.** If you pick the best of several estimates, the winner is likely to have drawn a lucky error. How lucky is the next simulation's subject.
# - **These recipes are not independent tests.** They are variations of trend and carry on overlapping instruments, so their errors are correlated and the number of *independent* tries is smaller than the number of recipes. And, more important, **the table does not show how many ideas
#   were tried and dropped before these were written down**. The count that matters for multiple testing is the number of tries, not the number of survivors.
#
# ### A simulation of strategies with no edge
#
# To see what luck alone does, we simulate strategies that **have no edge by construction**: each is a seeded random draw of daily returns with a mean of exactly zero. Each has the same length of history. We count how many *look good* anyway.
# The settings are our choice: a thousand strategies, ten years each, "looks good" meaning a yearly Sharpe ratio above one half.

# %%
N_STRATEGIES, YEARS_SIM, GOOD, SEED = 1000, 10, 0.5, 2024
DAILY_STD = 0.01  # the size of the daily returns does not matter for a Sharpe ratio


def simulate_sharpes(n: int, years: float, seed: int) -> np.ndarray:
    """Yearly Sharpe ratios of `n` strategies whose daily returns are independent draws with mean zero."""
    rng = np.random.default_rng(seed)
    returns = rng.normal(0.0, DAILY_STD, size=(n, int(years * N_DAYS)))
    return returns.mean(axis=1) / returns.std(axis=1, ddof=1) * np.sqrt(N_DAYS)


t = time.perf_counter()
sharpes = simulate_sharpes(N_STRATEGIES, YEARS_SIM, SEED)
se_zero = 1 / np.sqrt(YEARS_SIM)  # the formula's error for a Sharpe ratio of zero
n_good = int((sharpes > GOOD).sum())
p_good = 0.5 * erfc(GOOD / se_zero / sqrt(2))  # chance a bell curve with standard deviation se_zero is above GOOD
print(f"simulated {N_STRATEGIES} strategies of {YEARS_SIM} years in {time.perf_counter() - t:.2f} s (seed {SEED})")
print(f"mean Sharpe ratio {sharpes.mean():+.3f} (true value 0) | standard deviation {sharpes.std():.3f} against the formula's {se_zero:.3f}")
print(f"strategies with a Sharpe ratio above {GOOD}: {n_good} ({n_good / N_STRATEGIES:.1%}); a bell curve with that standard deviation predicts {N_STRATEGIES * p_good:.0f}")
print(f"best of the {N_STRATEGIES}: Sharpe ratio {sharpes.max():.3f}, {sharpes.max() / se_zero:.1f} standard errors from zero")

fig, ax = plt.subplots()
ax.hist(sharpes, bins=40, color="C0", alpha=0.8)
ax.axvline(GOOD, color="C3", label=f"'looks good': above {GOOD}")
ax.axvline(0, color="black", linewidth=0.6)
ax.set_xlabel("yearly Sharpe ratio")
ax.set_ylabel("number of strategies")
ax.set_title("Strategies with no edge at all: the spread is the standard error")
ax.legend()
plt.show()

# %% [markdown]
# **Read the output.** Every strategy has a true Sharpe ratio of zero, yet the estimates spread around zero with a standard deviation equal to the formula's (the two printed numbers agree, which is also a check of the formula in its simplest case). A share of the strategies
# looks good by the threshold, close to what the bell curve predicts, and the best of the thousand has a Sharpe ratio that would impress anyone who did not know how it was made. **If you try enough ideas, something will look good.**
#
# How good does the *best of $K$* look, as a function of $K$? We draw the estimates directly (each is, for zero edge, close to a bell curve with the standard deviation above, as the simulation just showed) and take the typical best: the median over many repetitions of the largest of $K$ draws.

# %%
rng = np.random.default_rng(7)
rows = {}
for k in (1, 5, 13, 100, 1000):
    best_of_k = rng.normal(0.0, se_zero, size=(4000, k)).max(axis=1)
    rows[k] = {"typical best Sharpe ratio (median)": float(np.median(best_of_k)), "in standard errors": float(np.median(best_of_k) / se_zero), "share of repetitions above GOOD": float((best_of_k > GOOD).mean())}
best_of = pd.DataFrame(rows).T
best_of.index.name = "ideas tried (K)"
approx = se_zero * np.sqrt(2 * np.log(best_of.index.to_numpy(dtype=float)))
best_of["rule of thumb: SE x sqrt(2 ln K)"] = approx
best_of.round(3)

# %%
K_PART_V = len(part_v_table)
assert len(part_v) == 13  # the Part V wrap-up's thirteen recipes
draws = np.random.default_rng(3).normal(0.0, 1.0, size=(20000, K_PART_V)).max(axis=1)  # best of K, in standard errors
best_se = float(part_v_table["Sharpe ratio / SE"].max())
print(f"best of {K_PART_V} independent zero-edge strategies, in standard errors: median {np.median(draws):.2f}, 95th percentile {np.percentile(draws, 95):.2f}")
print(f"Part V's best recipe: {best_se:.2f} standard errors from zero")
assert best_se > np.percentile(draws, 95)

# %% [markdown]
# **Read the table.** With one try the typical best is zero; with a hundred tries it is already more than two standard errors; with a thousand, three. The right-hand column is a rule of thumb for the largest of $K$ bell-curve draws, $\text{SE}\times\sqrt{2\ln K}$ ($\ln$ is the natural logarithm): the
# rule is crude: it overstates the simulated median at every $K$ above 1 in the table (at $K=1$ both are about zero), by less (in proportion) as $K$ grows, so use it for the order of magnitude only. The lesson for the **thirteen recipes**: a pick from thirteen zero-edge strategies would typically look like the "$K=13$" row;
# to have evidence, the best of many must stand well beyond that, and you must count *all* tries, not just those you wrote down.
#
# **Part V's best against the benchmark.** The printout above puts the best recipe of Part V beyond the 95th percentile of the best of twelve independent zero-edge strategies: luck among twelve independent tries is an unlikely *sole* explanation of its number. That is weaker
# than it sounds, for the reasons given earlier: the recipes are correlated variants, the table cannot show the tries that were dropped, and the choices inside each recipe (a scalar, a span) were made while looking at this same history.
#
# And this is for the simplest case, in which the tries are independent. A bigger real-world loophole is the one the table cannot show: parameters tuned by looking at the data (a span, a scalar, a threshold) are tries too.

# %% [markdown]
# ### Exercise 2: find a planted look-ahead by shifting
#
# Below is `planted_forecast`, a trend forecast for the S&P 500 (an EWMAC like 03.4's) that **someone else wrote**. It contains look-ahead of a whole number of days. Treat it as a black box: **do not read its body** (the size of the leak is written inside it, so reading it gives the answer away); find the leak with the shift test.
# The profit series to use is `forecast.shift(1 + d) * change_over_vol`, where `change_over_vol` is the day's price change divided by the previous day's volatility in price points, and `d` is the number of **extra** days of delay (zero is the honest alignment the engine uses:
# yesterday's forecast, today's change). Set:
#
# - `sr_leaky`: the yearly Sharpe ratio of that profit series with `d = 0`;
# - `sr_delayed`: the same with `d = 1`;
# - `lead_days`: how many days ahead the forecast peeks, i.e. the smallest `d` for which the Sharpe ratio has dropped to the level of the larger delays (try `d` from zero to four).

# %%
price = sp500["adjusted"]
vol_price = blended_vol(price, sp500["current"]).daily_price_terms()
change_over_vol = price.diff() / vol_price.shift(1)


def planted_forecast(price: pd.Series, vol_price: pd.Series) -> pd.Series:
    """Someone else's trend forecast (defined here so the notebook runs; do not read it, test it)."""
    fast = price.shift(-int(np.log2(4))).ewm(span=16, min_periods=2).mean()
    slow = price.ewm(span=64, min_periods=2).mean()
    return ((fast - slow) / vol_price * 4.1).clip(-20, 20)


forecast = planted_forecast(price, vol_price)
print("daily S&P 500 prices end on", price.index[-1].date(), "| US10 ends on", repo.daily_prices("US10").dropna().index[-1].date())

# %%
sr_leaky = None  # TODO: Sharpe ratio of forecast.shift(1) * change_over_vol
sr_delayed = None  # TODO: Sharpe ratio with one more day of delay (d = 1)
lead_days = None  # TODO: how many days ahead the forecast peeks

# %%
def _profit_sharpe(delay: int) -> float:
    joined = pd.concat([forecast.shift(1 + delay), change_over_vol], axis=1, keys=["f", "c"]).dropna()
    daily = joined["f"] * joined["c"]
    return float(daily.mean() / daily.std(ddof=1) * np.sqrt(N_DAYS))


_by_delay = [_profit_sharpe(d) for d in range(5)]
_leak = next(d for d in range(1, 5) if _by_delay[d] < 0.5 * _by_delay[0])  # first delay at which at least half of the Sharpe ratio is gone
_checks.check_close(sr_leaky, _by_delay[0], "sr_leaky")
_checks.check_close(sr_delayed, _by_delay[1], "sr_delayed")
_checks.check_close(lead_days, _leak, "lead_days")

# %% [markdown]
# ## An experiment: choose on the first half, judge on the second
#
# **An experiment, not a recommendation.** We take one instrument (the S&P 500, a long-history instrument picked before any result was looked at) and the existing EWMAC rule at each speed the package offers (`fast_span` 2, 4, 8, 16, 32, 64). The question: if you had to choose a speed, and chose
# the one with the best Sharpe ratio on the **first half** of the history, how would that choice do on the **second half**, which it never saw? We use the package's own config machinery (`StrategyConfig`, `with_updates`), a single instrument with its weight, no buffering and the instrument's catalogue costs.

# %%
base = load_config(CONFIG_DIR / "ch07_trend_forecast.yaml").model_dump()
base.update(instruments={"SP500_micro": {"weight": 1.0}}, idm=1.0, name="one_instrument_ewmac")
one_instrument = StrategyConfig.model_validate(base)
SPEEDS = (2, 4, 8, 16, 32, 64)
speed_returns = pd.DataFrame(
    {s: run_backtest(one_instrument.with_updates(rules=[{"rule": "ewmac", "fast_span": s}]), repo).portfolio_returns for s in SPEEDS}
).dropna()
middle = len(speed_returns) // 2
first, second = speed_returns.iloc[:middle], speed_returns.iloc[middle:]
split = pd.DataFrame({"first half": first.apply(sharpe), "second half": second.apply(sharpe), "whole history": speed_returns.apply(sharpe)})
split.index.name = "fast_span"
chosen = int(split["first half"].idxmax())
years_half = len(first) / N_DAYS
se_half = float(np.sqrt((1 + split["first half"].abs().max() ** 2 / 2) / years_half))
print(f"returns from {speed_returns.index[0].date()} to {speed_returns.index[-1].date()}; the second half starts {second.index[0].date()}; years per half: {years_half:.1f}")
print(f"approximate standard error of one half's Sharpe ratio (at the largest first-half ratio): {se_half:.3f}")
print(f"chosen on the first half: fast_span {chosen}")
print(f"its second-half Sharpe ratio {split.loc[chosen, 'second half']:.3f} | average second-half Sharpe ratio over all speeds {split['second half'].mean():.3f} | rank of the chosen speed out of sample (1 is best): {int(split['second half'].rank(ascending=False)[chosen])}")
gaps = split["first half"].sort_values().diff().dropna()
print(f"gaps between neighbouring speeds' first-half Sharpe ratios that are smaller than the standard error of a half: {int((gaps < se_half).sum())} of {len(gaps)}")
split.round(3)

# %% [markdown]
# **What is measured.** Read the table and the two lines above it: the speed chosen on the first half, its Sharpe ratio on each half, its rank out of sample and the average over all speeds. The printed share of gaps between neighbouring speeds that are smaller than the standard error of a half
# says how well the data separates one speed from the next. Whatever the choice shows out of sample, it is **one instrument and one split**: it cannot say whether the choice generalises.
#
# One split can look kind or unkind by luck, so we repeat the choice at three split points (a quarter, a half, three quarters of the history). The three are **not independent** (they share data), so this is a robustness check, not three experiments.

# %%
rows = {}
for share in (0.25, 0.5, 0.75):
    cut = int(len(speed_returns) * share)
    a, b = speed_returns.iloc[:cut], speed_returns.iloc[cut:]
    pick = int(a.apply(sharpe).idxmax())
    out = b.apply(sharpe)
    rows[f"split at {share:.0%}"] = {
        "choice date range": f"{a.index[0].year} to {a.index[-1].year}",
        "chosen fast_span": pick,
        "its Sharpe ratio, in sample": sharpe(a[pick]),
        "its Sharpe ratio, out of sample": float(out[pick]),
        "average out of sample, all speeds": float(out.mean()),
        "out-of-sample rank": int(out.rank(ascending=False)[pick]),
    }
splits_table = pd.DataFrame(rows).T
print(f"splits at which the chosen speed ranks in the top two out of sample: {int((splits_table['out-of-sample rank'] <= 2).sum())} of {len(splits_table)}")
splits_table

# %% [markdown]
# **Read the table.** For each split: the speed chosen, its in-sample and out-of-sample Sharpe ratio, its rank out of sample and the average over all speeds (compare the last two columns with the in-sample one). A pick that does well out of sample on shared data is consistent with a **real** difference between speeds on this instrument, and equally with one long-lasting episode of the history;
# the experiment cannot tell which. What it does show is how to ask the question: *the choice must be made without the data it is judged on*. Next, the same procedure on strategies where we **know** there is no edge, to see what the procedure does by itself.

# %%
rng = np.random.default_rng(11)
REPS, K_SPEEDS = 4000, len(SPEEDS)
se_one_half = 1 / np.sqrt(years_half)
in_sample = rng.normal(0.0, se_one_half, size=(REPS, K_SPEEDS))
out_of_sample = rng.normal(0.0, se_one_half, size=(REPS, K_SPEEDS))
pick = in_sample.argmax(axis=1)
winner_in = in_sample[np.arange(REPS), pick]
winner_out = out_of_sample[np.arange(REPS), pick]
print(f"{REPS} repetitions: {K_SPEEDS} zero-edge strategies, each half {years_half:.1f} years (Sharpe ratio estimates drawn from the bell curve of the standard error)")
print(f"average in-sample Sharpe ratio of the chosen one: {winner_in.mean():+.3f} | the same strategy out of sample: {winner_out.mean():+.3f}")

# %% [markdown]
# **Read the output.** When no strategy has any edge, choosing the best of six on the first half gives a first-half Sharpe ratio clearly above zero (the "winner's number") and a second-half Sharpe ratio of **about zero**: the selection manufactured an in-sample edge that does not carry over.
# This is **selection bias** at work (the "winner's curse"): the winner was chosen *because* its error was lucky. The real speeds above are correlated with each other (they all follow trends), so the bias in real life is smaller than in this independent toy, and the real result need not show it. The toy shows what **the procedure** does when there is nothing to find; the real result shows what happened once.

# %% [markdown]
# ### Exercise 3: count the extreme ones
#
# Use `sharpes` from the simulation above (a thousand zero-edge strategies of `YEARS_SIM` years) and the threshold `GOOD`. Set:
#
# - `n_extreme`: how many strategies have a Sharpe ratio **beyond `GOOD` in either direction** (above `GOOD` or below minus `GOOD`);
# - `typical_best_of_7`: split the first 994 strategies, in order, into 142 groups of 7 (as if each group were one person trying seven ideas), take the best Sharpe ratio in each group, and report the **median** of those 142 bests.

# %%
n_extreme = None  # TODO: number of strategies with a Sharpe ratio above GOOD or below minus GOOD
typical_best_of_7 = None  # TODO: median over the 142 groups of the best Sharpe ratio in a group

# %%
_sorted = np.sort(sharpes)
_checks.check_close(n_extreme, (len(_sorted) - np.searchsorted(_sorted, GOOD, side="right")) + np.searchsorted(_sorted, -GOOD, side="left"), "n_extreme")
_group_best = np.sort(sharpes[:994].reshape(142, 7), axis=1)[:, -1]  # sort inside each group, take the last
_best_sorted = np.sort(_group_best)
_checks.check_close(typical_best_of_7, (_best_sorted[70] + _best_sorted[71]) / 2, "typical_best_of_7")

# %% [markdown]
# ## Library way: what the package does for you, and what it cannot
#
# - **`afts3` removes the look-ahead it knows about**, or gives a switch: `lookahead=False` (BUG-007), `lag=1` in `allocation_weight` (BUG-020), `known_next_day` in the hourly recipes (BUG-028). It **keeps** the two cost-deflation cases (NOTE-001, NOTE-015) because the book's method needs them, and says so.
# - **Layering helps**: calculation modules receive data as arguments, so the tests above (cut the data, bump a value) work on any function.
# - **It cannot count your tries.** No tool knows how many variants you tested before you ran the one you show. Keep a log: every idea, every parameter set, every result, including the ones you dropped.
# - **It cannot make a sample longer.** The data ends where it ends (the daily S&P 500 series ends on the date printed in the set-up of exercise 2, and US10 ends the same day, [NOTE-024](../docs/bug-log.md)); a result that depends on the last years is a result of those years.
#
# A short checklist for any backtest you read or write:
#
# 1. **Run the edit-the-future test** on every calculation that computes a signal, a weight or a size: change later data, and earlier values must not move.
# 2. **Run the shift test** on the signal: delay it one day at a time; a collapse after one day is a leak.
# 3. **Put every Sharpe ratio next to its standard error**, and the number of years next to that.
# 4. **Count your tries** and read the best of them against the table of the best of $K$.
# 5. **Hold some data back** that no choice ever sees, and look at it once.
# 6. **Paper trade anything you build before risking money**: live prices are the one sample no choice has touched. None of this is financial advice.

# %% [markdown]
# ## Pitfalls
#
# - **A look-ahead can be small and still hard to see.** The allocation leak moved the Sharpe ratio by less than its error. Only a test finds it.
# - **"I only tried a few things" is not a defence if the few were tuned on the data.** A span chosen after looking at the plot is a try.
# - **A standard error describes noise only.** It is silent on bias: look-ahead, selection and a changing market are all outside it.
# - **The formula assumes independent days.** Clustered volatility and fat tails make the true error larger; use the bootstrap as a second opinion, and remember it makes the same independence assumption.
# - **Out of sample once.** A hold-out set judged repeatedly, with a choice made each time, becomes in-sample.
# - **One split is one draw.** The experiment above is one split of one instrument (read its table); a different instrument or a different split could say otherwise.
# - **Not financial advice.** Nothing here says that any strategy works. Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - **Look-ahead** is information from after the decision. The book met five cases: the whole-sample seasonal (BUG-007), the cost level set by the last volatility (NOTE-001, spec C2), the same inside the optimiser's trades (NOTE-015), the same-day allocation weight (BUG-020), and daily values used on their own date by hourly bars (BUG-028). The package fixes BUG-020 and BUG-028, offers a switch for BUG-007 (the default reproduces the original) and keeps the two cost cases as book methods.
# - Two tests find look-ahead: **edit the future** (earlier results must not move) and the **shift test** (a leaky signal collapses when delayed).
# - The **standard error** of a Sharpe ratio is about $\sqrt{(1+\text{SR}^2/2)/Y}$ (a slightly conservative approximation, valid under independent returns); with $Y$ years of data it shrinks as $1/\sqrt{Y}$; a backtest of a few instruments leaves a wide band, and a **bootstrap** gives a second opinion.
# - **Multiple testing**: among many zero-edge strategies, some look good by chance; the best of $K$ tries typically sits more than two standard errors above zero for a hundred tries (the table), and roughly $\sqrt{2\ln K}$ is a crude upper rule of thumb. **Selection bias** (the winner's curse) means the chosen strategy's in-sample number overstates what comes next.
# - An in-sample choice must be judged out of sample; one such split is one draw and shows only what happened once.
# - A backtest is where ideas are found. Paper trade anything you build before risking money (09.3). Not financial advice.
#
# ## Glossary terms
#
# - **Bootstrap**, **Multiple testing**, **Selection bias (winner's curse)**, **Shift test** (new terms).
# - **Look-ahead (bias)**, **Standard error (of the Sharpe ratio)**, **In sample / out of sample**, **Overfitting**, **Paper trading**, **Causal (no look-ahead)**, **Cost deflation**, **Known from the next midnight** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, the chapters named at the top; 05.4, 04.3, 06.3, 07.2 of this book for the look-ahead cases.
# - Previous: [09.1](09_1_running_afts3.ipynb), *Running AFTS3 as an application*.
# - Next: [09.3](09_3_paper_trading_and_operations.ipynb), *Paper trading and operations; what Interactive Brokers and pysystemtrade add, and the book wrap-up*.

# %%
print(f"notebook run time: {time.perf_counter() - T0:.1f} s")
