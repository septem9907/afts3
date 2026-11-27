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
# # 05.6 Cross-sectional momentum
#
# ## Where this comes from
#
# Every trend rule so far asked one question about one instrument: "is *its own* price
# going up or down?" (03.3, 05.5). Chapter 19 asks a different question: "is this
# instrument going up **faster than the other instruments of its asset class**?" The
# first kind of trend is called **time-series momentum** (an instrument compared with its
# own past); the second is **cross-sectional momentum** (an instrument compared with its
# *peers* at the same moment). The rule is `cross_sectional_momentum` (**recipe 19**).
#
# The ingredient is the **relative price**: the instrument's normalised price (05.5) minus
# the price of its asset class (05.5). If the S&P 500 and the euro stock index both rise,
# the class price rises with them and the relative price of each hardly moves. The relative
# price only moves when one *outperforms* the other.
#
# | | |
# |---|---|
# | AFTS chapter | 19 (cross-sectional momentum) |
# | Original file | `legacy/afts_original/chapter19.py` (`relative_price_for_instrument`, `calculate_relative_price_dict`), with the EWMAC rule from `chapter11.py` and the prices of `chapter17.py` and `chapter18.py` |
# | `afts3` modules | `afts3.forecasts.rules.prices` (`normalised_price`, `asset_class_price`, `relative_price`), `afts3.forecasts.rules.cross_sectional` (`cross_sectional_momentum`), `afts3.backtest.engine` |
# | Recipe id | `19` (`examples/configs/ch19_cross_sectional_momentum.yaml`) |
# | Bug-log entries | [BUG-021](../docs/bug-log.md) (**open**: forecast size depends on the price level, also applies here), [NOTE-011](../docs/bug-log.md) (positions on unpriced dates) |
#
# What the original does, read from the code: it builds the normalised prices and the asset
# class prices exactly as in 05.5, subtracts one from the other (matching the class price to
# the instrument's own dates and forward-filling), turns exact zeros into missing values,
# and feeds the result to chapter 11's EWMAC function *unchanged* (speeds 16, 32 and 64,
# equal weights). The universe is the same four instruments as recipe 18: two equity indices
# and two bond futures.

# %% [markdown]
# ## Why this matters
#
# Two ideas are worth taking away, whatever you think of the rule.
#
# 1. **A bet on the difference between two markets is a different bet from a bet on the
#    markets.** With only a trend rule you are, on most days, long what has gone up. In a
#    broad equity rally that means being long equities. A relative bet is long the
#    outperformer *and* short the underperformer, so a move that lifts or sinks the whole
#    class cancels out. This is what a **hedge** means here: a position that is built so
#    that one common risk (the class moving) offsets itself. We will measure how much of the
#    class's move is left in the results, and that is not the same as claiming the strategy
#    makes money.
# 2. **The scale of a forecast still has to be checked.** The relative price inherits the
#    unit problem of 05.5 (BUG-021, still **open**). We measure it again and do not claim a fix.

# %% [markdown]
# ## Learning objectives
#
# - Build the **relative price** step by step and check it against `relative_price`.
# - Explain why, in a class of exactly two instruments, the two relative prices are
#   **antisymmetric** (equal and opposite), and what happens to that statement when one
#   instrument starts trading later.
# - Say what happens to the relative price when a class has only one member.
# - Measure how much of the class's move is left in a relative price and in the strategy's returns.
# - Re-measure the BUG-021 scale problem for relative prices.
# - Run recipe 19 and compare it with plain EWMAC on the same instruments.
#
# ## Prerequisites
#
# - Notebook 05.5 (normalised price, asset class price, BUG-021, the `uncapped` helper).
# - Notebook 03.4 (forecast scaling and capping), 03.6 (speeds), 01.4 (volatility).

# %% [markdown]
# ## Intuition first
#
# ### Compared with whom?
#
# Two bond futures, US2 and US10, each earn a return today. A plain trend rule asks of each
# one "is my price trending up?". When interest rates fall, both go up and both look good.
# A cross-sectional rule instead asks "which of the two is doing *better than the pair*?",
# and goes long that one and short the other. Rates falling lifts both and the pair as a
# whole, so it is neither a reason to be long nor short: what is left is the *gap* between
# them.
#
# We build it from the pieces of 05.5. The data are the four instruments of recipe 19. We load
# the instruments through the same stage the engine uses (`prepare_inputs`, `build_universe`)
# so that their asset classes are the catalogue's.

# %%
import dataclasses

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.backtest.engine import build_universe, prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.cross_sectional import cross_sectional_momentum
from afts3.forecasts.rules.prices import (
    asset_class_price,
    normalised_price,
    relative_price,
)
from afts3.forecasts.rules.trend import ewmac, ewmac_forecast
from afts3.forecasts.scaling import EWMAC_SCALARS
from afts3.timeseries import align_to_index

repo = ParquetRepository()
config19 = load_config(CONFIG_DIR / "ch19_cross_sectional_momentum.yaml")
universe = build_universe(config19, prepare_inputs(config19, repo))
CODES = list(universe.members)
print("asset classes:", dict(universe.asset_classes))

norm = {
    code: normalised_price(m.adjusted_price, m.vol) for code, m in universe.members.items()
}
class_prices = {
    code: asset_class_price({peer: norm[peer] for peer in universe.peers(code)})
    for code in CODES
}
rel = {code: relative_price(norm[code], class_prices[code]) for code in CODES}

fig, axes = plt.subplots(1, 2, figsize=(11, 4))
for ax, code in zip(axes, ["EUROSTX", "US2"], strict=True):
    start = rel[code].first_valid_index()
    ax.plot(norm[code].loc[start:], label="normalised price")
    ax.plot(class_prices[code].loc[start:], label="asset class price")
    ax.plot(rel[code].loc[start:], label="relative price")
    ax.axhline(0, color="grey", linewidth=0.8)
    ax.set_title(f"{code} (class: {universe.asset_classes[code]})")
    ax.set_ylabel("units of 100 x daily vol")
    ax.legend()
fig.tight_layout()
plt.show()

# %% [markdown]
# The relative price (the third line) is the gap between the first two. It wanders around
# zero instead of following the market, and it is what the trend rule will look at.

# %% [markdown]
# ## The maths, explained
#
# ### The relative price
#
# Let $N_t$ be an instrument's normalised price and $C_t$ the price of its asset class
# (the class *includes* the instrument itself, 05.5). Then
#
# $$ R_t = N_t - C_t . $$
#
# In words: how far the instrument's running total of normalised moves is above or below
# its class's running total. The code does two small things around that subtraction.
# It first lines the class price up with the instrument's own dates (`align_to_index`,
# which gives each date the last class value at or before it), because the class price
# lives on the union of the members' dates. And it turns exact zeros into missing values
# (`NaN`), a point we return to when we meet classes with one member.
#
# Step by step on real data for EUROSTX, checked against `relative_price`:

# %%
code = "EUROSTX"
class_on_own_dates = align_to_index(class_prices[code], norm[code].index)
my_rel = norm[code] - class_on_own_dates
my_rel = my_rel.mask(my_rel == 0, np.nan)
print("same as the library:", bool(np.allclose(my_rel, rel[code], equal_nan=True)))
pd.DataFrame(
    {"normalised": norm[code], "class price": class_on_own_dates, "relative": my_rel}
).iloc[[0, 1, 2, 500, 2000]].round(3)

# %% [markdown]
# ### A class of two: the two relative prices are mirror images
#
# For a class with two members $a$ and $b$, the class price is "the running total of the
# average of their daily changes", so each day the class moves by $(\Delta N^a + \Delta N^b)/2$.
# Then the daily change of $a$'s relative price is
#
# $$ \Delta R^a = \Delta N^a - \frac{\Delta N^a + \Delta N^b}{2} = \frac{\Delta N^a - \Delta N^b}{2} , $$
#
# and the change of $b$'s is the same with $a$ and $b$ swapped: exactly the opposite. Every
# symbol on the right is a change in a normalised price (05.5); the factor $\tfrac12$ appears
# because the average of two numbers counts each at half weight. For a trader this says: in a
# class of two, **one instrument's relative price is whatever the other's is, with the
# sign flipped**. There is only one bet, "a minus b", and the two instruments take its two sides.
#
# Does this hold for the *levels* too? A toy example where both instruments start
# on the same day shows that it does, exactly:

# %%
days = pd.bdate_range("2020-01-01", periods=6)
toy_a = pd.Series([0.0, 1.0, 3.0, 2.0, 5.0, 6.0], index=days)
toy_b = pd.Series([0.0, 2.0, 1.0, 4.0, 3.0, 8.0], index=days)
toy_class = asset_class_price({"A": toy_a, "B": toy_b})
toy_rel_a = relative_price(toy_a, toy_class)
toy_rel_b = relative_price(toy_b, toy_class)
pd.DataFrame(
    {
        "A": toy_a,
        "B": toy_b,
        "class": toy_class,
        "relative A": toy_rel_a,
        "relative B": toy_rel_b,
        "(A - B) / 2": (toy_a - toy_b) / 2,
        "sum of the two relatives": toy_rel_a + toy_rel_b,
    }
)

# %% [markdown]
# On the first day the class price is missing (a class price is a running total of changes
# and there is no change yet), so the relative prices are missing too. After that the two
# relative prices are equal and opposite and each equals $(A-B)/2$, as the algebra said.
#
# Real data are messier. US2 starts trading much later than US10 (the table of first dates
# below). Before US2 exists the class is US10 alone; from the day US2 appears, its normalised
# price starts at 0 while US10's is already some distance from 0. The *changes* are still exactly
# opposite, but the levels differ by a constant. We check both statements.

# %%
a, b = rel["US10"], rel["US2"]
both = a.index.intersection(b.index)
level_sum = (a.loc[both] + b.loc[both]).dropna()
print("sum of the two relative prices: lowest", round(level_sum.min(), 6), "highest", round(level_sum.max(), 6))
us2_start = norm["US2"].index[0]
print("US2's first date:", us2_start.date(), "| minus US10's normalised price that day:", round(-norm["US10"].loc[us2_start], 6))
changes = pd.concat([a.loc[both].diff(), b.loc[both].diff()], axis=1).dropna()
print("largest |change of US10 relative + change of US2 relative|:", changes.sum(axis=1).abs().max())

# %% [markdown]
# The sum of the two relative prices is one constant number (the printed lowest and highest
# agree), and it equals minus US10's normalised price on the day US2 began. The daily changes
# (between consecutive dates on which both instruments have a value) cancel to within rounding error. A trend rule (an EWMA minus a slower EWMA) is not affected
# by adding a constant to a price, so the antisymmetry of the *forecasts* is untouched.
#
# ### Why a relative bet hedges the class
#
# If the relative price is the instrument minus the class, then by construction it should carry
# little of the class's own up-and-down. We measure that on real daily data: the correlation
# between the daily change of each instrument's normalised price and the daily change of its
# class price, against the same correlation for its relative price.

# %%
corr_rows = {}
for code in CODES:
    own_dates = rel[code].index
    class_change = class_prices[code].reindex(own_dates).diff()
    corr_rows[code] = {
        "normalised price vs class": norm[code].reindex(own_dates).diff().corr(class_change),
        "relative price vs class": rel[code].diff().corr(class_change),
    }
pd.DataFrame(corr_rows).T.round(3)

# %% [markdown]
# The first column is high (each instrument is a large part of its own class, and
# instruments of one class tend to move together, 02.2). The second is close to zero. That
# is the sense in which the relative price is "market neutral" (neutral to the class). It
# is not a magic property of the data: it is what subtracting the class does. For two members
# the change of the relative price, $(\Delta N^a - \Delta N^b)/2$, and the change of the class, $(\Delta N^a + \Delta N^b)/2$,
# have covariance $(\text{var}\,\Delta N^a - \text{var}\,\Delta N^b)/4$. That is exactly zero
# only if the two instruments' normalised changes have equal variance, which dividing by
# volatility roughly (not exactly) arranges. So the printed correlations are small, not zero.
# With more members the relative changes of all the
# members still add to zero each day.
#
# ### One member: nothing to compare with
#
# What if an instrument's class has no other member on some dates? Then the class price
# *is* the instrument's own normalised price, the difference is exactly zero in this data (the rule's docstring allows a tiny numerical residue), and the code
# turns the zero into `NaN`. SP500 has a peer (EUROSTX) only from the day EUROSTX starts
# trading; US10 only from the day US2 does.

# %%
first_dates = pd.DataFrame(
    {
        "first price date": {c: norm[c].index[0].date() for c in CODES},
        "price rows": {c: len(norm[c]) for c in CODES},
        "first relative price date": {c: rel[c].first_valid_index().date() for c in CODES},
        "relative price rows with a value": {c: int(rel[c].notna().sum()) for c in CODES},
    }
)
first_dates

# %% [markdown]
# SP500 and US10 have a long history of prices but a relative price only from their peer's
# first date, which is where the table's last two columns differ from the first two. A
# cross-sectional rule therefore cannot say anything about an instrument that is alone in its
# class: the forecast is missing there, and the position is not traded. (The two newcomers,
# EUROSTX and US2, have a value from their own first date: they are born into a class that
# already has a member.)
#
# ### From relative price to forecast
#
# The forecast is the familiar chain (03.4, 05.5) applied to the relative price $R_t$:
#
# $$ F = \text{cap}\left( \text{scalar} \times \frac{\text{EWMA}_\text{fast}(R) - \text{EWMA}_\text{slow}(R)}{\sigma_t} \right) , $$
#
# with the slow span four times the fast span and $\sigma_t$ the instrument's daily price
# volatility. Is the result a "buy" when the instrument has recently outperformed its class,
# and a "sell" when it has underperformed? Yes: the fast average of $R$ is above the slow one
# when $R$ has been rising. We rebuild the span-64 forecast of US10 and check it against the rule.

# %%
SPEEDS = (16, 32, 64)


def uncapped(price: pd.Series, vol_estimate, fast_span: int) -> pd.Series:
    """EWMAC of ``price`` over daily price vol, times the scalar, before any cap."""
    return (
        ewmac(price, fast_span, 4 * fast_span)
        / vol_estimate.daily_price_terms()
        * EWMAC_SCALARS[fast_span]
    )


code = "US10"
rule_inputs = dataclasses.replace(universe.members[code], universe=universe, code=code)
mine = np.clip(uncapped(rel[code], universe.members[code].vol, 64), -20, 20)
library = cross_sectional_momentum(rule_inputs, 64)
print("same as cross_sectional_momentum:", bool(np.allclose(mine, library, equal_nan=True)))

# %% [markdown]
# ## BUG-021 again: how big are these forecasts?
#
# 05.5 found that EWMAC of a price in "100 daily volatilities", divided again by the
# price-point volatility, has a size that depends on the price level of the instrument.
# The relative price is made of such prices, so the same check applies. We compute the mean
# absolute forecast before the cap (as in 05.5) for plain EWMAC and for the relative
# price, and the share of days that the final forecast of recipe 19 is at the ±20 cap.

# %%
result19 = run_recipe("19")
bt19 = result19.backtest
scale_rows = {}
for code in CODES:
    vol = universe.members[code].vol
    plain = np.mean(
        [uncapped(universe.members[code].adjusted_price, vol, s).abs().mean() for s in SPEEDS]
    )
    relative = np.mean([uncapped(rel[code], vol, s).abs().mean() for s in SPEEDS])
    scale_rows[code] = {
        "plain EWMAC": plain,
        "relative price": relative,
        "relative / plain": relative / plain,
        "final forecast: share of days at +-20": float(
            (bt19.forecasts[code].dropna().abs() >= 20 - 1e-9).mean()
        ),
    }
print("mean absolute forecast before the cap (average of speeds 16, 32 and 64):")
pd.DataFrame(scale_rows).T.round(3)

# %% [markdown]
# The book's scalars target an average absolute forecast of about 10. The plain column is of
# that order. The relative column is not: for the instruments with a large "relative / plain"
# the relative forecast is many times too big, and the last column shows what that does:
# the combined forecast sits at the cap most days, so it is a sign (long or short at the
# maximum size) and not a strength. The reasons are those of 05.5 (the normalised price is in
# units of 100 daily vols, and the divisor is a price-point number, so the size follows
# the reciprocal of the instrument's price-point volatility). BUG-021 is **open**: the
# intended normaliser is not evidenced, and `afts3` keeps the original behaviour so that
# recipe 19 reproduces the original's numbers. The backtest below demonstrates the
# construction. It is not evidence about relative momentum as such.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: a relative price by hand
#
# On 2020-03-16 (a very volatile day), compute `rel_by_hand`: the relative price of EUROSTX,
# that is its normalised price on that day minus the price of its asset class on that day.
# `norm` and `class_prices` are defined above (the class price is on the union of its members'
# dates and EUROSTX trades on `day`).

# %%
day = pd.Timestamp("2020-03-16")
rel_by_hand = None  # TODO: normalised price of EUROSTX on `day` minus its class price on `day`

# %%
_checks.check_close(rel_by_hand, float(rel["EUROSTX"].loc[day]), "rel_by_hand")

# %% [markdown]
# ### Exercise 2: the change of a relative price
#
# For a two-member class the daily change of a relative price is half the *difference* of the
# two members' daily changes. For US10 on `day`, set `change_by_hand` to that half-difference,
# using the daily changes of `norm["US10"]` and `norm["US2"]` (a change is a difference from
# the previous row).

# %%
change_by_hand = None  # TODO: (change of US10 normalised price - change of US2's) / 2 on `day`

# %%
_checks.check_close(change_by_hand, float(rel["US10"].diff().loc[day]), "change_by_hand")

# %% [markdown]
# ### Exercise 3: do the forecasts really mirror each other?
#
# `bt19.forecasts` holds the combined forecast of each instrument in recipe 19. For the two
# bond instruments, US10 and US2, set `share_opposite` to the share of days (among the days on
# which **both** forecasts have a value) on which the two forecasts have opposite signs
# (`np.sign`).

# %%
share_opposite = None  # TODO: share of days with np.sign(US10 forecast) != np.sign(US2 forecast)

# %%
_both = bt19.forecasts[["US10", "US2"]].dropna()
_checks.check_close(
    share_opposite,
    float((np.sign(_both["US10"]) != np.sign(_both["US2"])).mean()),
    "share_opposite",
)

# %% [markdown]
# ### Exercise 4: how much of the class is left?
#
# Set `corr_rel_class` to the correlation between the daily change of **US10's relative
# price** and the daily change of its **class price**, with the class price matched to
# US10's own dates (`class_prices["US10"].reindex(rel["US10"].index)`). `.diff()` gives a
# change and `.corr(...)` a correlation, ignoring missing rows.

# %%
corr_rel_class = None  # TODO: correlation of rel["US10"].diff() with the class price's daily change

# %%
_own = rel["US10"].index
_x = rel["US10"].diff()
_y = class_prices["US10"].reindex(_own).diff()
_ok = _x.notna() & _y.notna()
_checks.check_close(
    corr_rel_class,
    float(np.corrcoef(_x[_ok], _y[_ok])[0, 1]),
    "corr_rel_class",
)

# %% [markdown]
# ## The library way
#
# Recipe 19 (`ch19_cross_sectional_momentum.yaml`): SP500_micro, EUROSTX, US10 and US2, rule
# `cross_sectional_momentum` at speeds 16, 32 and 64, FDM, buffering. The rule needs the
# **universe** (every instrument and its asset class), which the engine builds from the
# catalogue. Its comparison is the same instruments with plain EWMAC at the same speeds, made
# with `config.with_updates`. For the hedging question we need a third run: the same
# instruments held at their average position all the time (no forecast: "buy and hold" with the
# same risk sizing, 01.3), as the thing the class did.

# %%
plain_rules = [{"rule": "ewmac", "fast_span": n} for n in SPEEDS]
plain19 = run_backtest(config19.with_updates(name="plain19", rules=plain_rules), repo)
hold19 = run_backtest(
    config19.with_updates(name="hold19", forecast_mode="none", rules=[], fdm=1.0), repo
)
print("risk target of the config:", config19.risk_target)
_helpers.show_stats(
    {
        "recipe 19 cross-sectional momentum": result19.stats["aggregate"],
        "plain EWMAC, same instruments": plain19.stats["aggregate"],
        "always long (average position)": hold19.stats["aggregate"],
    }
)

# %% [markdown]
# Now the hedge. For each class we add the two instruments' daily returns (as a share of
# capital), on the dates where both have a value, and correlate that class return with
# the class return of the "always long" run. A correlation near 1 means "this strategy
# moves with the class", near 0 means "the class's moves do not matter to it".

# %%
class_members = {
    "equities (SP500_micro, EUROSTX)": ["SP500_micro", "EUROSTX"],
    "bonds (US10, US2)": ["US10", "US2"],
}
exposure = {}
for name, bt in [("recipe 19", bt19), ("plain EWMAC", plain19)]:
    exposure[name] = {}
    for label, members in class_members.items():
        strategy = bt.instrument_returns[members].sum(axis=1, min_count=2)
        market = hold19.instrument_returns[members].sum(axis=1, min_count=2)
        exposure[name][label] = strategy.corr(market)
print("correlation of the class return with the always-long class return:")
pd.DataFrame(exposure).round(3)

# %% [markdown]
# The plain trend rule moves with its class: it is long when the class is rising, so its
# returns share the class's up-and-down. Recipe 19's correlations are much closer to zero. Look at the
# forecasts themselves for the same reason:

# %%
rows = {}
for label, members in class_members.items():
    for name, bt in [("recipe 19", bt19), ("plain EWMAC", plain19)]:
        f = bt.forecasts[members].dropna()
        rows[(label, name)] = {
            "mean |sum of the two forecasts|": f.sum(axis=1).abs().mean(),
            "mean sum of the two |forecasts|": f.abs().sum(axis=1).mean(),
        }
pd.DataFrame(rows).T.round(2)

# %% [markdown]
# In the plain run the two forecasts mostly point the same way, so their sum is nearly as big
# as the sum of their sizes. In recipe 19 the two forecasts mostly cancel (compare the two
# columns). This is not a free lunch. What cancels is the *class* exposure; the rule still
# bears the risk that the outperformer stops outperforming, and costs are charged for the
# trading in both legs (they are included in these returns, 03.2). Read the Sharpe ratios of
# the first table honestly: four instruments over one history make them noisy (04.2), the
# difference between the first two rows is a statement about this implementation of this data,
# and the scale problem above means recipe 19 is close to a sign-only rule for the bonds. The
# always-long row shows what simply being long earned in this sample. One reading is that a
# long-biased trend rule can collect part of that and a hedged one cannot, but these tables do
# not isolate that cause.

# %% [markdown]
# ### NOTE-011: positions on days with no price
#
# NOTE-011 records that the original buffers and holds positions on dates where an
# instrument has no price, for chapters 18 and 19, and that `afts3` works on each
# instrument's own price dates. The profit and loss are the same; only the stored buffered
# position differs on unpriced dates. This notebook can show only the `afts3` side: forecasts
# and positions exist on the instrument's own price dates.

# %%
eurostx = pd.Series(
    {
        "EUROSTX price rows": int(norm["EUROSTX"].notna().sum()),
        "rows in the class price (EUROSTX's class)": int(class_prices["EUROSTX"].notna().sum()),
        "forecast rows with a value, EUROSTX": int(bt19.forecasts["EUROSTX"].notna().sum()),
        "position rows with a value, EUROSTX": int(bt19.positions["EUROSTX"].notna().sum()),
    }
)
eurostx

# %% [markdown]
# ## Experiment
#
# - Plot the relative prices of all four instruments together. Which ones are exact mirror
#   images, and which are only mirror images *after* the later member starts (toy example and
#   the constant offset above)?
# - Run `uncapped(rel[code], vol, fast_span)` for a single speed (16 only, then 64 only) and
#   compare the mean absolute forecast with the table above.
# - Repeat the exposure table with `fast_span` 16 only, using `config19.with_updates` to
#   change `rules` to a single `cross_sectional_momentum` rule. Does the correlation with the
#   class change?
# - Class of two versus class of many: with three or more members the relative prices are
#   no longer mirror images of each other. Build a toy of three series and confirm that the
#   changes of the three relative prices add up to zero each day. (Take the class price from
#   `asset_class_price`.)
# - In your own copy of `uncapped`, drop the final division by the daily price vol and look
#   at the mean absolute forecast of the relative price per instrument. That is a diagnostic
#   (BUG-021 says the intended normaliser is not evidenced), not a claim about what the
#   author meant.

# %% [markdown]
# ## Pitfalls
#
# - **Hedged against the class does not mean risk-free.** What is left is the bet that one
#   instrument keeps outperforming another. It can lose, and the class's own moves still
#   hit the two legs unevenly if they are not equally exposed to the class.
# - **Two members are a thin cross-section.** With two instruments per class there is
#   one bet, "a minus b", taken from both sides; their forecasts are mirror images apart
#   from different volatility scalings. Real cross-sectional strategies rank many members.
# - **One member, no signal.** An instrument that is alone in its class on some dates has a
#   relative price of exactly zero there in this data, which becomes missing, so there is no forecast.
# - **Levels versus changes.** The two relative prices of a two-member class are exact
#   mirror images in *changes*, and in levels only up to a constant when one member starts later.
#   A trend rule is unaffected by the constant.
# - **Scale (BUG-021).** The same price-unit issue as 05.5 is here, and the combined forecast
#   is at the cap for large parts of the sample for some instruments. Check the scale before the profit.
# - **Unpriced dates (NOTE-011).** The original holds positions on dates without a price; `afts3` does not.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - **Cross-sectional momentum** compares an instrument with its peers; **time-series
#   momentum** compares it with its own past.
# - The **relative price** is the normalised price minus the asset class price (the class
#   includes the instrument); exact zeros become missing.
# - In a class of two the two relative prices are **antisymmetric** (mirror images in their daily
#   changes; in levels up to a constant when one member started later), so the rule
#   takes opposite positions in the two. That removes most of the class's own up-and-down
#   from the rule's returns, as the correlations above show.
# - An instrument alone in its class has no relative price, hence no forecast.
# - The BUG-021 scale problem (open) applies: for some instruments the combined forecast
#   sits at the cap on most days.
# - Recipe 19 reproduces the original; NOTE-011 is a representational difference only.
#
# ## Glossary terms
#
# - **Relative price**, **Cross-sectional momentum**, **Time-series momentum**, **Antisymmetric**.
# - **Hedge** (here, against the class).
# - **Asset class price** and **Asset class** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 19 (Strategy 19).
# - Previous: 05.5, *Normalised and asset-class trend*.
# - Next: 05.7, *Cross-sectional carry* (Chapter 20).
