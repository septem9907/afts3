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
# # 08.3 Calendar spreads (VIX), and the Part VIII wrap-up
#
# ## Where this comes from
#
# 08.1 and 08.2 built a synthetic instrument from **different markets** (US Treasury futures of different maturities). Chapter 30 builds one from **different delivery months of the same market**: the
# futures on the VIX, the index of expected volatility of the US stock market. A position that is long one delivery month and short another of the same market is a **calendar spread**.
# The original script `chapter30.py` has no function of its own either. It loads three VIX series (the first, second and third), runs `transform_into_RV_prices` from chapter 28 twice (once for a **triplet**
# of the three series, once for a **spread** of two) and runs the chapter 11 pipeline of 04.2 on each.
#
# This notebook does four things. It looks at the **term structure** of the VIX futures and at how often it slopes up; it shows that a calendar spread's price is **at or below zero** on most days,
# which is harmless for the bonds of 08.1 and 08.2 and ruinous for one setting of the volatility estimate; it runs recipes 30 and 30-spread; and it closes Part VIII with a table of all four recipes of the part.
# The ruinous setting is [BUG-032](../docs/bug-log.md): in the original script the spread block lost one argument and its realised volatility came out many times the target. We show it both ways.
#
# | | |
# |---|---|
# | AFTS chapter | 30 (relative value, calendar spreads) |
# | Original file | `legacy/afts_original/chapter30.py` (the script under `__main__`; it uses `chapter28.transform_into_RV_prices`) |
# | `afts3` modules | `afts3.backtest.synthetic`, `afts3.risk.volatility` (`blended_vol`), `afts3.risk.sizing` (`average_position`), `afts3.config.models` (the `synthetic` section and its guard), `afts3.backtest.engine` |
# | Recipe ids | `30` (VIX123, `examples/configs/ch30_calendar_vix.yaml`) and `30-spread` (VIX12, `examples/configs/ch30_calendar_vix_spread.yaml`), `afts3.chapters.run_recipe("30")` and `("30-spread")` |
# | Bug-log entries | [BUG-032](../docs/bug-log.md) (percentage volatility on a price that crosses zero), [BUG-008](../docs/bug-log.md) (a typo that does no harm), [BUG-004](../docs/bug-log.md) (carry smoothing, fixed in every recipe), [NOTE-027](../docs/bug-log.md), [NOTE-028](../docs/bug-log.md), [NOTE-011](../docs/bug-log.md) (08.1) |
#
# What the original does, read from the code: the legs of the triplet are `["vix2", "vix1", "vix3"]` with ratios `[-1, 0.5, 0.5]` and a `start_date` that cuts the series; the legs of the spread are `["vix2", "vix1"]` with
# ratios `[-1, 1]`; both are costed at a literal 30 per contract, and none of these numbers has a comment (checked in the file). The script does not say how the ratios or the start date were chosen, and this notebook does not make a method up.
# The first block of the script sets volatility on **price differences** (`use_perc_returns=False`), as chapters 28 and 29 do; the second block, the spread, leaves it out.

# %% [markdown]
# ## Why this matters
#
# 1. **A price can be zero or negative, and a formula that divides by it breaks.** A calendar spread is a difference, and a difference crosses zero. We count how often, and show what the percentage-return
#    volatility of 03.1 and 01.4 does with such a price: infinite returns, a position that changes sign. This is BUG-032, and it is the most useful general lesson of the part.
# 2. **A bug can make a result look better, and it still is a bug.** The as-written spread has a positive Sharpe ratio of about the same size as the fixed one; its realised volatility is the evidence that something is wrong. Always read the volatility next to the return.
# 3. **A spread can be a position against the curve's shape.** The spread's carry depends on how the curve bends, not only on whether it slopes.
# 4. **Four recipes, one table.** The wrap-up puts recipes 28, 29, 30 and 30-spread side by side, with costs and with the noise that goes with a few thousand days of one instrument.

# %% [markdown]
# ## Learning objectives
#
# - Describe the VIX term structure, contango and a calendar spread, and measure how often the curve slopes up on this data.
# - Count the days a synthetic price is at or below zero, and say what that does to a percentage return.
# - Show BUG-032 with the pure functions: the same volatility function on percentage returns and on price differences, the average positions they imply, and the realised volatility of a simple profit and loss.
# - Compute the carry of a calendar spread by hand and say why it is not simply the slope.
# - Read BUG-008 correctly: a typo with no effect.
# - Run recipes 30 and 30-spread, read their results with their noise, and read the Part VIII wrap-up table without over-reading it.
#
# ## Prerequisites
#
# - 08.1 and 08.2 (the synthetic price, common dates, contracts per leg, price-difference volatility), 04.1 (carry), 04.2 (the pipeline), 01.4 (blended volatility), 03.2 and 06.3 (costs).

# %% [markdown]
# ## Intuition first
#
# ### The VIX and its futures
#
# The **VIX** is an index of the stock market's expected volatility over the next month (glossary). You cannot buy the index; you trade **futures on it**, each with its own delivery month. On one day the prices of the
# different delivery months form the **futures curve** (term structure, 04.1). If later months are dearer than nearer ones the curve slopes up: **contango**. If they are cheaper it slopes down: **backwardation**.
# The data has three series, `VIX_C1`, `VIX_C2` and `VIX_C3`: the three nearest delivery months of the series as the data labels them (we print the contract months on one day below).
#
# ### A calendar spread
#
# A **calendar spread** is a synthetic instrument whose legs are two delivery months of the same market (08.1: price $=\sum r_i P^{(i)}$, ratios in price points, the base first).
# The recipes use $-1\times$ the second series $+1\times$ the first (VIX12, the spread) and $-1\times$ the second $+0.5\times$ the first $+0.5\times$ the third (VIX123, a triplet).
# The spread's price is therefore **the first price minus the second**. When the curve slopes up the second is dearer than the first and the spread is **negative**. We now count how often.

# %%
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pandas.testing import assert_series_equal

import afts3
from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import prepare_inputs, run_backtest
from afts3.backtest.synthetic import synthetic_carry, synthetic_prices
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.carry import annualised_carry, contract_year_fraction
from afts3.risk.sizing import average_position
from afts3.risk.volatility import blended_vol, percentage_returns

REPO_ROOT = Path(afts3.__file__).resolve().parents[2]
GOLDEN = REPO_ROOT / "tests" / "fixtures" / "golden"
HAVE_GOLDEN = all((GOLDEN / name).exists() for name in ("30", "30@BUG-004", "30-spread", "30-spread@BUG-004+BUG-032"))
if not HAVE_GOLDEN:
    print("golden masters not found in this checkout: the comparisons with the original's outputs are skipped")


def golden_series(recipe: str, name: str) -> pd.Series:
    """One series of a golden master of the original script (a parquet file with `date` and `value`)."""
    return pd.read_parquet(GOLDEN / recipe / f"{name}.parquet").set_index("date")["value"]


repo = ParquetRepository()
catalogue = repo.catalogue()
config_spread = load_config(CONFIG_DIR / "ch30_calendar_vix_spread.yaml")
config_triplet = load_config(CONFIG_DIR / "ch30_calendar_vix.yaml")
PAIRS12 = config_spread.synthetic["VIX12"].pairs
PAIRS123 = config_triplet.synthetic["VIX123"].pairs
START123 = pd.Timestamp(config_triplet.synthetic["VIX123"].start)
VIX_CODES = ["VIX_C1", "VIX_C2", "VIX_C3"]
prices = {c: repo.daily_prices(c) for c in VIX_CODES}
carry_tables = {c: repo.carry(c) for c in VIX_CODES}

print("VIX12 in the config:", config_spread.synthetic["VIX12"].model_dump())
print("VIX123 in the config:", config_triplet.synthetic["VIX123"].model_dump())
print("catalogue multiplier of each series:", {c: catalogue.get(c).multiplier for c in VIX_CODES})
first_day = carry_tables["VIX_C1"].dropna().index[0]
contracts_on_first_day = pd.DataFrame(
    {c: carry_tables[c].loc[first_day, ["price_contract", "carry_contract"]] for c in VIX_CODES}
).T
print("\ncontract months (YYYYMM00) on", first_day.date(), "- the price contract and the carry contract of each series:")
print(contracts_on_first_day.to_string())

# %%
current = pd.concat({c: prices[c]["current"] for c in VIX_CODES}, axis=1).dropna()
contango_c2_c1 = float((current["VIX_C2"] > current["VIX_C1"]).mean())
contango_c3_c2 = float((current["VIX_C3"] > current["VIX_C2"]).mean())
contango_all = float(((current["VIX_C2"] > current["VIX_C1"]) & (current["VIX_C3"] > current["VIX_C2"])).mean())
gap_c2_c1 = current["VIX_C2"] - current["VIX_C1"]
print(f"days with a current price on all three series: {len(current)} (from {current.index[0].date()} to {current.index[-1].date()})")
print(f"share of days with C2 above C1: {contango_c2_c1:.3f} | with C3 above C2: {contango_c3_c2:.3f} | with both: {contango_all:.3f}")
equal_days = int((current["VIX_C2"] == current["VIX_C1"]).sum())
print(f"days with C2 exactly equal to C1: {equal_days} | share with C2 at or above C1: {float((current['VIX_C2'] >= current['VIX_C1']).mean()):.3f}")
print(f"C2 minus C1 in index points: mean {gap_c2_c1.mean():.2f}, median {gap_c2_c1.median():.2f}, smallest {gap_c2_c1.min():.2f}, largest {gap_c2_c1.max():.2f}")

fig, axes = plt.subplots(2, 1, sharex=True, figsize=(9, 6))
current.plot(ax=axes[0])
axes[0].set_ylabel("current price (index points)")
axes[0].set_title("The three VIX series")
gap_c2_c1.plot(ax=axes[1], color="C3", linewidth=0.7)
axes[1].axhline(0, color="black", linewidth=0.6)
axes[1].set_ylabel("C2 minus C1 (points)")
axes[1].set_title("Above zero: the curve slopes up (contango). Below: backwardation.")
plt.show()

# %% [markdown]
# **Read the output.** On most days the second series is dearer than the first, and the third than the second: the curve slopes up most of the time (the shares above). The days when it does not are the plot's dips below
# zero in the lower panel; one plausible reading is that they are episodes of market stress, which this notebook does not test. All of it describes this sample; it is not a promise about the next one. Two things follow for a trader.
# **Carry:** a long position in a single VIX future sits in contango and loses carry. The spread's carry is a different matter: its sign depends on the curve's **bend**, not only its slope (the maths below, Exercise 2, and the share of days with positive spread carry printed just above the next table).
# **A price that crosses zero:** the spread price is the first series minus the second, so it is at or below zero exactly when the second is at or above the first.
#
# ### How often is the synthetic price at or below zero?
#
# We build VIX12 and VIX123 as in 08.1: ratio times price, summed with `skipna=False`, only on common dates. The two prices that matter are the **back-adjusted** price (the one the rules and the volatility see) and the
# **current** price (the one a percentage return divides by, 00.2). We count both, and set the bond spreads of 08.1 and 08.2 beside them for contrast.

# %%
vix12 = synthetic_prices({c: prices[c]["adjusted"] for c in VIX_CODES[:2]}, {c: prices[c]["current"] for c in VIX_CODES[:2]}, PAIRS12, code="VIX12")
vix123 = synthetic_prices(
    {c: prices[c]["adjusted"] for c in VIX_CODES}, {c: prices[c]["current"] for c in VIX_CODES}, PAIRS123, start=START123, code="VIX123"
)
# the same VIX12 sum by hand: ratio x adjusted price, a row only where both legs have one
adjusted12 = pd.concat({c: prices[c]["adjusted"] * r for c, r in PAIRS12}, axis=1, sort=True)
by_hand12 = adjusted12.sum(axis=1, skipna=False).dropna()
assert_series_equal(by_hand12, vix12["adjusted"], check_names=False, check_freq=False)
print("VIX12 adjusted price by hand = synthetic_prices: asserted")

# bond spreads for contrast (08.1 and 08.2)
bond_config = {"US10_US5": load_config(CONFIG_DIR / "ch28_relative_value_bonds.yaml"), "US5_US2_US10": load_config(CONFIG_DIR / "ch29_triplet_bonds.yaml")}
bonds = {}
for code, cfg in bond_config.items():
    bond_pairs = cfg.synthetic[code].pairs
    daily = {c: repo.daily_prices(c) for c, _ in bond_pairs}
    bonds[code] = synthetic_prices({c: d["adjusted"] for c, d in daily.items()}, {c: d["current"] for c, d in daily.items()}, bond_pairs, code=code)

sign_table = {}
for label, frame in {"VIX12": vix12, "VIX123": vix123, **bonds}.items():
    cur, adj = frame["current"], frame["adjusted"]
    sign_table[label] = {
        "dates": len(frame),
        "current <= 0": int((cur <= 0).sum()),
        "share of dates, current <= 0": float((cur <= 0).mean()),
        "adjusted <= 0": int((adj <= 0).sum()),
        "smallest current price": float(cur.min()),
    }
sign_table = pd.DataFrame(sign_table).T
spread_carry = annualised_carry(synthetic_carry({c: carry_tables[c] for c in VIX_CODES[:2]}, PAIRS12, vix12.index, code="VIX12")).dropna()
print(f"annualised carry of VIX12 on {len(spread_carry)} dates: positive on {float((spread_carry > 0).mean()):.3f} of them, negative on {float((spread_carry < 0).mean()):.3f}")
sign_table.round(3)

# %% [markdown]
# **Read the table.** The two VIX synthetics have a current price at or below zero on most of their dates, and the smallest value is a negative number; the bond spreads of the earlier notebooks never get there (their smallest
# current price is far above zero). The back-adjusted price is at or below zero on fewer dates than the current price (the two columns): back-adjustment (00.2) shifts older prices by the roll gaps, so the two prices of one synthetic can sit on different sides of zero.
# The VIX12 share of days at or below zero is the same event as "the second series at or above the first", so its share is close to the "at or above" share printed above (not the strict "above" share; the two are computed on slightly different day counts, both printed): the difference between the two is the days on which the two series are exactly equal (the printed count), where the spread's price is exactly zero.
#
# **Why this matters for volatility.** A **percentage return** divides the day's price change by the previous *current* price (00.2). When that price is near zero the return is enormous, when it is exactly zero the return is infinite,
# and when it is negative the return has the **opposite sign** to the price change. Toy example, with invented prices that cross zero:

# %%
toy_price = pd.Series([2.0, 0.5, -0.5, -1.5, 0.0, 1.0], index=pd.date_range("2024-01-01", periods=6, freq="B"))
with np.errstate(divide="ignore"):
    toy = pd.DataFrame(
        {
            "price": toy_price,
            "change": toy_price.diff(),
            "previous price": toy_price.shift(1),
            "percentage return": toy_price.diff() / toy_price.shift(1),
        }
    )
print(toy.to_string())
# an exponentially weighted std: what does it do with the infinite return?
toy_returns = toy["percentage return"]
toy_std = toy_returns.ewm(span=3).std()
print("\newm std of the toy returns, then with the infinite return removed first:")
print(pd.DataFrame({"with inf": toy_std, "inf removed": toy_returns.replace(np.inf, np.nan).ewm(span=3).std()}).to_string())

# %% [markdown]
# In the toy table the change from 0.5 to -0.5 is **minus** one point but the return is **minus** two; the change from -0.5 to -1.5 is again minus one point but the return is **plus** two, because
# the previous price is negative; the next day's return is infinite because the previous price is exactly zero. The last printout shows what the exponentially weighted standard deviation does with an infinite return in this
# version of pandas: its value on that day equals the one before, as if the day were missing. That is a property of the library; it is why the real series below has a finite volatility estimate even though some of its returns are infinite,
# and the estimate is built from returns that mean different things on different days.
#
# **The aim is to size a position so that its price-point risk is steady.** Everything below follows from how that price-point risk is estimated.

# %% [markdown]
# ## The maths, explained
#
# **The spread's carry.** 08.1 gave the recipe: sum the legs' `price` and `carry` columns with the ratios, take the **base's** contract dates, and annualise
# $(\text{price}-\text{carry})/(y_{\text{carry contract}}-y_{\text{price contract}})$. For the VIX the carry contract is the delivery month **before** the price contract, so the distance in years is **negative**
# (a month, as a fraction of a year). Write $C_k$ for series $k$'s price and $C_k'$ for its carry column (the price of the month before it). The annualised carry of series $k$ alone is then
# $12\,(C_k'-C_k)$ if the distance is one month (twelve is one over a twelfth), and the spread VIX12 $=-C_2+C_1$ has $12\,[-(C_2'-C_2)+(C_1'-C_1)]$, which does **not** reduce to the slope of $C_2$ against $C_1$:
# it is the difference between two gaps of the curve, the gap between the series and its predecessor, taken for the second and for the first. A trader's reading: this spread's carry is about how the curve **bends**,
# not about whether it slopes. The exercises compute one case.
#
# **Percentage and price-difference volatility.** A volatility estimate $\hat\sigma_t$ is either of **percentage returns** $\Delta P_t/P^{\text{cur}}_{t-1}$ (the default; the position
# formula multiplies it by the current price to get price points) or of **price differences** $\Delta P_t$ (in price points directly). The average position is
# $$\bar N_t=\frac{K\,\tau\,\text{IDM}\,w}{M\,\text{FX}_t\,\hat\sigma^{\text{pts}}_t},\qquad \hat\sigma^{\text{pts}}_t=\hat\sigma_t\,P^{\text{cur}}_t\ \text{(percentage)}\quad\text{or}\quad\hat\sigma_t\ \text{(price differences)}.$$
# $K$ is capital, $\tau$ the risk target, $w$ the weight, $M$ the multiplier. In words: the position is the cash risk you are willing to take divided by the cash risk of one contract; the cash risk of a contract
# is the multiplier times the volatility in price points. With percentage volatility the price points come from **multiplying by the current price**. If that price is negative, the "volatility in price points" is negative and the formula
# gives a negative number of contracts; if it is zero, the position is infinite. The package's `average_position` leaves such a day empty (NaN) where the original divides without a guard; both are shown below.

# %% [markdown]
# ## Build it yourself
#
# Three exercises: spot what is unusable in the percentage-return volatility, compute a calendar spread's carry by hand, and count the days a price is at or below zero.

# %% [markdown]
# ### Exercise 1: spot the unusable volatility estimate
#
# Use the VIX12 prices built above (`vix12["adjusted"]` and `vix12["current"]`). Compute **by hand** the percentage return of each day, the change in the adjusted price divided by the previous current price.
# Set:
#
# - `n_infinite`: the number of days on which that return is infinite;
# - `n_opposite`: the number of days on which the percentage return and the price change have **opposite signs**.

# %%
n_infinite = None  # TODO: days with an infinite percentage return
n_opposite = None  # TODO: days where the return and the price change have opposite signs

# %%
_lib_returns = percentage_returns(vix12["adjusted"], vix12["current"])
_lib_change = vix12["adjusted"].diff()
_checks.check_close(n_infinite, int(np.isinf(_lib_returns).sum()), "n_infinite")
_checks.check_close(n_opposite, int((np.sign(_lib_returns) * np.sign(_lib_change) < 0).sum()), "n_opposite")

# %% [markdown]
# ### Exercise 2: the carry of a calendar spread
#
# Use the carry tables of the first and second series on **2015-03-04** (printed below). Compute **by hand**:
#
# - `carry_c2_alone`: the annualised carry of `VIX_C2` alone (price minus carry, over the distance in years from its price contract to its carry contract);
# - `carry_vix12`: the annualised carry of the spread VIX12 ($-1\times$ the second series $+1\times$ the first), with the base's contract spacing (here every series has the same spacing, NOTE-028, so the base's is also C2's).
#
# The helper `contract_year_fraction` turns a contract id such as `20150300` into years.

# %%
STAMP = pd.Timestamp("2015-03-04")
print(pd.concat({c: carry_tables[c].loc[STAMP] for c in ["VIX_C1", "VIX_C2"]}, axis=1).to_string())
carry_c2_alone = None  # TODO: annualised carry of VIX_C2 alone
carry_vix12 = None  # TODO: annualised carry of the spread

# %%
_lib_c2 = annualised_carry(carry_tables["VIX_C2"].loc[[STAMP]]).iloc[0]
_lib_spread = annualised_carry(synthetic_carry({c: carry_tables[c] for c in ["VIX_C1", "VIX_C2"]}, PAIRS12, vix12.index, code="VIX12").loc[[STAMP]]).iloc[0]
_checks.check_close(carry_c2_alone, _lib_c2, "carry_c2_alone")
_checks.check_close(carry_vix12, _lib_spread, "carry_vix12")

# %% [markdown]
# ### Exercise 3: count the days at or below zero
#
# Build, **by hand** (no library function), a calendar spread of the **second and third** series, $-1\times$ the third $+1\times$ the second (the base is the third), from the repository's back-adjusted and current prices. Set:
#
# - `n_dates`: the number of dates on which it has an adjusted price;
# - `n_current_le_zero`: the number of those dates on which the **current** price of the synthetic is at or below zero (the current price is the same sum, aligned onto the adjusted price's dates with the last known value).

# %%
n_dates = None  # TODO: dates with an adjusted price
n_current_le_zero = None  # TODO: of those dates, how many have a current price <= 0

# %%
_pairs23 = [("VIX_C3", -1.0), ("VIX_C2", 1.0)]
_lib23 = synthetic_prices(
    {c: prices[c]["adjusted"] for c, _ in _pairs23}, {c: prices[c]["current"] for c, _ in _pairs23}, _pairs23, code="CAL23"
)
_checks.check_close(n_dates, len(_lib23), "n_dates")
_checks.check_close(n_current_le_zero, int((_lib23["current"] <= 0).sum()), "n_current_le_zero")

# %% [markdown]
# ## The library way
#
# ### BUG-032 shown both ways
#
# The configuration refuses percentage volatility for a synthetic. We try it on the spread's config and print the refusal, then build the volatility estimate and the average position **both ways** with the pure
# functions `blended_vol` and `average_position`, on VIX12, and measure the realised volatility of a simple profit and loss.

# %%
try:
    config_spread.with_updates(vol={"use_perc_returns": True})
except ValueError as error:
    refusal = [line for line in str(error).splitlines() if "BUG-032" in line][0]
    print("config refuses percentage volatility for a synthetic:\n ", refusal.strip()[:300])

inputs12 = prepare_inputs(config_spread, repo)["VIX12"]
fx12, mult12 = inputs12.fx, inputs12.multiplier
weight12 = config_spread.instruments["VIX12"].weight
vol_perc = blended_vol(vix12["adjusted"], vix12["current"], use_perc_returns=True)
vol_diff = blended_vol(vix12["adjusted"], vix12["current"], use_perc_returns=False)
avg = {
    name: average_position(config_spread.capital, config_spread.risk_target, config_spread.idm, weight12, fx12, mult12, vol)
    for name, vol in {"percentage returns": vol_perc, "price differences": vol_diff}.items()
}
# a simple profit and loss: hold the average position every day (a forecast of the average size, always long the spread), lagged one day, as a fraction of capital
price_change = vix12["adjusted"].diff()
simple_pnl = {name: (pos.shift(1) * price_change * mult12 * fx12 / config_spread.capital) for name, pos in avg.items()}
both = avg["percentage returns"].shift(1).notna() & avg["price differences"].shift(1).notna() & price_change.notna()
print("synthetic price at or below zero on", int((vix12["current"] <= 0).sum()), "of", len(vix12), "dates; infinite percentage returns on", int(np.isinf(percentage_returns(vix12["adjusted"], vix12["current"])).sum()), "dates")
rows = {}
for name in avg:
    pnl = simple_pnl[name]
    rows[name] = {
        "dates with a vol estimate": int(((vol_perc if name == "percentage returns" else vol_diff).values).notna().sum()),
        "dates with an average position": int(avg[name].notna().sum()),
        "median average position": float(avg[name].median()),
        "largest average position": float(avg[name].max()),
        "realised ann. std, own dates": float(pnl.dropna().std() * np.sqrt(BUSINESS_DAYS_IN_YEAR)),
        "realised ann. std, common dates": float(pnl[both].std() * np.sqrt(BUSINESS_DAYS_IN_YEAR)),
    }
bug032 = pd.DataFrame(rows).T
print(f"risk target {config_spread.risk_target} | common dates (both settings have a position): {int(both.sum())}")
bug032.round(3)

# %% [markdown]
# **Read the table.** With percentage returns the estimate exists on most dates but the **average position exists only on dates where the current price is above zero**: the package's `average_position` leaves a day empty
# where the volatility in price points would be zero or negative (a guard the original does not have). The two settings give different sizes: the medians differ a good deal, the largest values are similar (the table). With price differences
# the average position exists on every date with a volatility estimate. The simple profit and loss (the average position held every day, always long the spread, one day lagged) is a way to **see sizing**, not a strategy:
# with percentage returns its realised volatility is a large multiple of the target, with price differences it is closer to the target but still above it (the last two columns; on the common dates it is about twice the target). We do not explain that excess, here or for the recipes below.
#
# The package refuses the setting. The original does not, and has no guard: it divides by the non-positive number. We read the original's own output, the golden master `30-spread` (the script run as written, from
# `tests/fixtures/golden`, read straight from its parquet files), and check that our percentage-volatility series is **the original's**.

# %%
if HAVE_GOLDEN:
    golden_vol = golden_series("30-spread", "vol__VIX12")
    golden_avg = golden_series("30-spread", "average_position__VIX12")
    golden_ret = golden_series("30-spread", "perc_return__VIX12").dropna()
    joined = pd.concat([golden_vol, vol_perc.values], axis=1, keys=["golden", "ours"]).dropna()
    max_gap = float((joined["golden"] - joined["ours"]).abs().max())
    assert max_gap < 1e-6, max_gap
    print(f"the original's percentage-return vol equals blended_vol(use_perc_returns=True): asserted on {len(joined)} dates, largest gap {max_gap:.1e}")
    print("the original's average position, as written, on its", len(golden_avg), "rows (the base's calendar, longer than the synthetic's):")
    print("  negative on", int((golden_avg < 0).sum()), "rows, infinite on", int(np.isinf(golden_avg).sum()), "rows; rows on the synthetic's own dates:", int(golden_avg.index.isin(vix12.index).sum()))
    print(f"the original's realised ann. std of the returns, as written: {golden_ret.std() * np.sqrt(BUSINESS_DAYS_IN_YEAR):.3f} (target {config_spread.risk_target})")
else:
    print("golden master not found in this checkout; skipping")

# %% [markdown]
# **What was measured.** The original's volatility series is what `blended_vol` gives on percentage returns, so we are looking at its estimate. Its average position, as written, is negative on many dates (the current price is negative there, so the
# position formula flips the sign) and infinite on the days the price is exactly zero; a position that changes sign for no market reason and balloons near zero is **not** the risk-targeted position the book describes.
# The realised volatility of the script's returns is printed: a large multiple of the target. The fix, in the original's own words (`chapter28.py` passes `use_perc_returns=False, ## otherwise will cause problems`, as do chapter 29 and the triplet of this very script),
# is to pass the argument; the package makes the setting a requirement of the config.
#
# ### The fixed spread, and the one number that is not explained
#
# Recipe 30-spread has the argument (and BUG-004 fixed). We run both recipes of this chapter. The table of fixtures that follows reads the original's own outputs from the golden masters: with BUG-004 as written, and with the fixes.

# %%
t0 = time.perf_counter()
result30 = run_recipe("30")
result12 = run_recipe("30-spread")
elapsed = time.perf_counter() - t0
bt30, bt12 = result30.backtest, result12.backtest
assert bt30 is not None and bt12 is not None
net30 = bt30.instrument_returns["VIX123"].dropna()
net12 = bt12.instrument_returns["VIX12"].dropna()
print(f"run time of the two recipes: {elapsed:.1f} s")

# the port against the original's fixture with BUG-004 (and BUG-032) fixed, on the dates both have
for recipe, label, code, net in (("30@BUG-004", "30", "VIX123", net30), ("30-spread@BUG-004+BUG-032", "30-spread", "VIX12", net12)):
    if not HAVE_GOLDEN:
        break
    gold = golden_series(recipe, f"perc_return__{code}").dropna()
    shared = gold.index.intersection(net.index)
    gap = float((gold.loc[shared] - net.loc[shared]).abs().max())
    assert gap < 1e-6, (recipe, gap)
    print(f"recipe {label} against the fixture {recipe}: asserted equal on {len(shared)} dates (largest gap {gap:.1e}); dates only in the fixture {len(gold.index.difference(net.index))}, only in the recipe {len(net.index.difference(gold.index))}")

fixture_rows = {}
for recipe, label in (("30", "VIX123, as written"), ("30@BUG-004", "VIX123, BUG-004 fixed"), ("30-spread", "VIX12, as written"), ("30-spread@BUG-004+BUG-032", "VIX12, BUG-004 and BUG-032 fixed")):
    code = "VIX123" if recipe.startswith("30@") or recipe == "30" else "VIX12"
    if not HAVE_GOLDEN:
        break
    ret = golden_series(recipe, f"perc_return__{code}").dropna()
    fixture_rows[label] = {
        "return days": len(ret),
        "sum of daily returns": float(ret.sum()),
        "Sharpe ratio": calculate_stats(ret)["sharpe_ratio"],
        "realised ann. std": calculate_stats(ret)["ann_std"],
    }
fixtures = pd.DataFrame(fixture_rows).T
if HAVE_GOLDEN:
    fixtures["realised std / target"] = fixtures["realised ann. std"] / config_spread.risk_target
fixtures.round(3)

# %% [markdown]
# **Read the table.** (These are the original script's outputs, from the bug log's golden masters, not published book figures.) For VIX12 the as-written run has a Sharpe ratio of the same size as the fixed run's, a **sum of daily returns many times larger**, and a realised volatility
# that is a large multiple of the target: the unusable volatility estimate did not make the strategy worse on the Sharpe ratio, it made its **risk** many times larger, and a large positive "net" number from a position that ran at that risk is not a result to
# trust. Fixing BUG-032 (and BUG-004) brings the realised volatility much closer to the target and the sum of returns down to the scale of the others in this part.
#
# **One number is not explained.** The fixed VIX12 spread's realised volatility is still **above** the target (the last column of the fixed row, and the next table). The bug log records that as measured, not explained: the volatility estimate, the buffering and the equal-weight
# combination of forecasts all stand between the target and the realised figure, and none was isolated. This notebook does not claim a reason either. What we can do is measure how far above the target each recipe of the part ends, in the wrap-up.
#
# ### BUG-008: a typo that does nothing
#
# The original's multiplier dictionary holds `vix1`, `vix2` and a key `edollar3`, left over from another set of instruments. We print the line and the line of `chapter28.py` that reads it.

# %%
legacy = REPO_ROOT / "legacy" / "afts_original"
for file, line in (("chapter30.py", 48), ("chapter28.py", 119)):
    if (legacy / file).exists():
        print(f"{file}:{line}:", (legacy / file).read_text().splitlines()[line - 1].strip())
    else:
        print(f"{file} not found in this checkout; skipping")
print("\nthe package reads the multiplier from the catalogue for every series:", {c: catalogue.get(c).multiplier for c in VIX_CODES}, "| the synthetic's multiplier:", inputs12.multiplier)

# %% [markdown]
# **Why it is harmless.** `transform_into_RV_prices` reads **only the base's** multiplier (the second printed line takes the entry for the base, `vix2` in both of this script's runs), so the key `vix3` is never asked for and the script runs. An earlier version of the
# bug log said the lookup would fail with a `KeyError`; the entry now says that is wrong, and records that the multiplier used is the catalogue's. BUG-008 does not change any result.
# The lesson is small and general: before calling something a bug, find the line that reads it.

# %% [markdown]
# ### The two recipes
#
# Recipe 30 trades VIX123 from its configured start date, recipe 30-spread trades VIX12 from the start of the data. Both use the pipeline of 04.2, price-difference volatility, buffering of 0.1 and a cost of 30 per synthetic contract. We summarise each with
# the approximate standard error of its Sharpe ratio: $\text{SE}\approx\sqrt{(1+\text{SR}^2/2)/\text{years}}$, a slightly conservative approximation for the Sharpe ratio under independent returns
# (it ignores the clumping of real returns, so the true error is probably larger).

# %%
CONFIG_OF = {"28": "ch28_relative_value_bonds", "29": "ch29_triplet_bonds", "30": "ch30_calendar_vix", "30-spread": "ch30_calendar_vix_spread"}
CODE_OF = {"28": "US10_US5", "29": "US5_US2_US10", "30": "VIX123", "30-spread": "VIX12"}


def describe_recipe(result, recipe_id: str) -> tuple[dict[str, float], pd.Series, pd.Series]:
    """One row of the wrap-up table and the net and gross daily returns of a recipe's run."""
    cfg = load_config(CONFIG_DIR / f"{CONFIG_OF[recipe_id]}.yaml")
    code = CODE_OF[recipe_id]
    backtest = result.backtest
    assert backtest is not None
    net = backtest.instrument_returns[code].dropna()
    gross = run_backtest(cfg.with_updates(costs_enabled=False), repo).instrument_returns[code].dropna()
    position = backtest.traded_positions[code].ffill().fillna(0.0)
    stats = calculate_stats(net)
    years = len(net) / BUSINESS_DAYS_IN_YEAR
    se = float(np.sqrt((1 + 0.5 * stats["sharpe_ratio"] ** 2) / years))
    row = {
        "first return": str(net.index[0].date()),
        "return days": len(net),
        "Sharpe ratio, net": stats["sharpe_ratio"],
        "approx. standard error": se,
        "Sharpe ratio / standard error": stats["sharpe_ratio"] / se,
        "Sharpe ratio, gross": calculate_stats(gross)["sharpe_ratio"],
        "realised ann. std": stats["ann_std"],
        "realised std / target": stats["ann_std"] / cfg.risk_target,
        "trade days": int((position.diff().fillna(0.0) != 0).sum()),
        "contracts traded": float(position.diff().abs().sum()),
        "cost per contract": cfg.instruments[code].cost_per_contract,
        "annual cost drag": float((gross - net).mean() * BUSINESS_DAYS_IN_YEAR),
        "mean |forecast|": float(backtest.forecasts[code].dropna().abs().mean()),
    }
    return row, net, gross


row30, net30, gross30 = describe_recipe(result30, "30")
row12, net12, gross12 = describe_recipe(result12, "30-spread")
print("VIX123 starts on", START123.date(), "(the config's start) | VIX12 has no start date")
vix_table = pd.DataFrame({"30 (VIX123)": row30, "30-spread (VIX12)": row12}).T
vix_table.drop(columns=["first return"]).round(3)

# %% [markdown]
# **Read the table.** Both Sharpe ratios are positive and small, and each is within about one and a third of its own standard errors of zero (the "Sharpe ratio / standard error" column; a Sharpe ratio of the size of its standard error cannot be told
# apart from a run of luck). Both realised volatilities are **above** the target, VIX12 the more so, with BUG-032 fixed. Gross is above net by the annual cost drag, and for VIX123 the costs take roughly half of the gross Sharpe ratio (the two Sharpe columns): a position in a small-volatility spread is a large number of
# contracts (08.2's lesson on a quiet price), and each wobble of the forecast moves many of them. One instrument, a few thousand days: this describes what these rules did to this history, not what they would do.

# %%
fig, ax = plt.subplots()
net30.cumsum().plot(ax=ax, label="recipe 30: VIX123, net")
net12.cumsum().plot(ax=ax, label="recipe 30-spread: VIX12, net")
ax.axhline(0, color="black", linewidth=0.6)
ax.set_ylabel("cumulative sum of daily returns (fixed capital)")
ax.set_title("The two VIX calendar recipes")
ax.legend()
plt.show()

# %% [markdown]
# ## Experiment
#
# **An experiment, not a recommendation.** Two questions the table cannot answer by itself, each with the recipes' own runs and nothing re-tuned.
#
# ### 1. The same days, the same rules, a different shape
#
# VIX123 starts later than VIX12. To compare the two shapes (a spread and a triplet) on the **same** days we keep only the dates on which both runs have a return (the common sample, 06.1).

# %%
common = net30.index.intersection(net12.index)
common_table = pd.DataFrame(
    {
        name: {
            "Sharpe ratio, net": calculate_stats(series.loc[common])["sharpe_ratio"],
            "realised ann. std": calculate_stats(series.loc[common])["ann_std"],
            "sum of daily returns": float(series.loc[common].sum()),
        }
        for name, series in {"VIX123": net30, "VIX12": net12}.items()
    }
).T
years_common = len(common) / BUSINESS_DAYS_IN_YEAR
common_table["approx. standard error"] = np.sqrt((1 + 0.5 * common_table["Sharpe ratio, net"] ** 2) / years_common)
print(f"common sample: {len(common)} days from {common[0].date()} to {common[-1].date()} ({years_common:.1f} years)")
print("correlation of the two runs' daily returns on it:", round(float(net30.loc[common].corr(net12.loc[common])), 3))
common_table.round(3)

# %% [markdown]
# ### 2. Is the Sharpe ratio stable within one history?
#
# We split each run's own return days into a first and a second half (by date) and compute the Sharpe ratio of each half. This describes how much the number moves inside one history; it is not a test.

# %%
halves = {}
for name, series in {"VIX123": net30, "VIX12": net12}.items():
    middle = len(series) // 2
    first, second = series.iloc[:middle], series.iloc[middle:]
    halves[name] = {
        "first half starts": str(first.index[0].date()),
        "second half starts": str(second.index[0].date()),
        "Sharpe ratio, first half": calculate_stats(first)["sharpe_ratio"],
        "Sharpe ratio, second half": calculate_stats(second)["sharpe_ratio"],
        "approx. standard error of a half": float(np.sqrt((1 + 0.5 * calculate_stats(first)["sharpe_ratio"] ** 2) / (len(first) / BUSINESS_DAYS_IN_YEAR))),
    }
pd.DataFrame(halves).T

# %% [markdown]
# **What is measured.** On the common days the two shapes have positive Sharpe ratios that differ by less than either approximate standard error (the common-sample table: the difference between the two Sharpe ratios is smaller than the standard error beside them, so the table does not separate them) and their returns are only partly related (the printed correlation). For **both** runs the first half has a positive Sharpe ratio and the second half a negative one; the gap between the halves is
# larger than the standard error printed beside them. **What it does not show.** It does not show that one shape is better or that either works: a few thousand days of a single instrument cannot separate a small real
# edge from the noise, and a split into halves of one history is not new data. **A plausible reading, not tested:** the VIX is a market in which the curve's shape changes sharply in a few episodes, so a result is dominated by how the strategy
# behaved in those episodes; this notebook did not isolate them.

# %% [markdown]
# ## Part VIII wrap-up
#
# ### The four recipes, side by side
#
# Recipes 28 (08.1), 29 (08.2), 30 and 30-spread, each as the package runs it (BUG-004 fixed, price-difference volatility, buffering 0.1, costs on, capital and risk target of the config), with the columns of the table above.
# The samples differ (the bond triplet starts when US2 does; VIX123 starts at its configured date), so a column compares like with like only within a row. The costs are the **cost per contract the original states for each synthetic**, a number the scripts do not explain.

# %%
t0 = time.perf_counter()
rows_wrap = {"28": describe_recipe(run_recipe("28"), "28"), "29": describe_recipe(run_recipe("29"), "29"), "30": (row30, net30, gross30), "30-spread": (row12, net12, gross12)}
elapsed_wrap = time.perf_counter() - t0
wrap = pd.DataFrame({f"{rid} ({CODE_OF[rid]})": row for rid, (row, _, _) in rows_wrap.items()}).T
print(f"time to run recipes 28 and 29 with their gross twins: {elapsed_wrap:.1f} s | risk target of every recipe: {sorted({load_config(CONFIG_DIR / f'{c}.yaml').risk_target for c in CONFIG_OF.values()})}")
wrap_view = wrap.drop(columns=["mean |forecast|"])
wrap_view.round(3)

# %%
fig, axes = plt.subplots(1, 2, figsize=(12, 4))
for rid, (_, net, _) in rows_wrap.items():
    net.cumsum().plot(ax=axes[0], label=f"{rid} ({CODE_OF[rid]})")
axes[0].axhline(0, color="black", linewidth=0.6)
axes[0].set_ylabel("cumulative sum of daily returns (fixed capital)")
axes[0].set_title("Net, each on its own sample")
axes[0].legend()
x = np.arange(len(wrap))
axes[1].errorbar(x, wrap["Sharpe ratio, net"].astype(float), yerr=wrap["approx. standard error"].astype(float), fmt="o", capsize=4)
axes[1].axhline(0, color="black", linewidth=0.6)
axes[1].set_xticks(x)
axes[1].set_xticklabels(list(wrap.index), rotation=20)
axes[1].set_title("Sharpe ratio, net, with approximate standard error")
plt.show()
negative = [name for name, value in wrap["Sharpe ratio, net"].items() if value < 0]
above = [name for name, value in wrap["realised std / target"].items() if value > 1]
inside_one_se = [name for name in wrap.index if abs(wrap.loc[name, "Sharpe ratio, net"]) < wrap.loc[name, "approx. standard error"]]
print("recipes with a negative net Sharpe ratio:", negative)
print("recipes whose realised volatility is above the target:", above)
print("recipes whose net Sharpe ratio is within one approximate standard error of zero:", inside_one_se)

# %% [markdown]
# ### What this table shows, and what it does not
#
# **Measured, in this notebook and the two before it.**
#
# - Recipe 28 has a **negative** net Sharpe ratio, the only one of the four, and its gross Sharpe ratio is also below zero: the loss is not the costs. The three others have small positive net Sharpe ratios.
# - Every recipe ends with a realised volatility **above** the 0.10 target (the "realised std / target" column and the list above). Recipe 30-spread is furthest above it, and it is the one that had BUG-032; with the bug fixed the
#   realised volatility is no longer a large multiple of the target, but it is still above it, and **why is not known** (it was not isolated).
# - Three of the four net Sharpe ratios (recipes 28, 29 and 30) are within one approximate standard error of zero, and recipe 30-spread is a little beyond one (the "Sharpe ratio / standard error" column, the printed list above and the figure's bars). With one
#   instrument and a few thousand days, none of the four is distinguishable from no edge, recipe 28's loss included.
# - Costs differ a great deal between the recipes (the "annual cost drag", "trade days" and "contracts traded" columns, and the gap between the gross and net Sharpe ratios): they take most of the gross Sharpe ratio of recipe 30 and little of recipe 28's. The cost per contract is each script's literal.
# - The ratios and the costs of each recipe are the original's literals, and the scripts do not say how they were chosen (checked in the files); this part did not search for better ones.
#
# **Plausible reasons, not tested here.**
#
# - The loss of recipe 28 is a loss of these rules on this pair in this history; 08.1 found that the same rules on the legs alone earned a positive Sharpe ratio on the same days, and one reading (08.1) is that the legs' result came from the
#   direction of rates, which a spread removes. That was not tested, and the comparison was not extended to the other recipes.
# - A realised volatility above the target stands between three things the bug log names: the volatility estimate, the buffering and the equal-weight combination of forecasts. None was isolated, here or in the bug log.
#
# **Not shown by any table here.** Nothing estimates what these recipes would do on other instruments, other years or with real fills and real spreads; the cost per contract of a synthetic is a stated assumption, and a real spread trade
# pays the costs of each leg; and no number in this part is evidence that any version **would** make money. The method lessons of Part VIII:
#
# 1. A synthetic price is defined only where **every** component has one; check the dates you lose (08.1, 08.2).
# 2. Ratios are in **price points**; the contracts per leg need the multipliers (NOTE-027).
# 3. A synthetic can be at or below zero; use **price-difference volatility**, never percentage returns, for it (BUG-032).
# 4. Read the realised volatility beside the return: a positive result from a position that ran far above its risk target is a warning, not a success.
# 5. A ratio chosen on the data it is tested on will flatter it; put every Sharpe ratio next to its standard error.
# 6. Paper trade anything you build before risking money; none of this is a recommendation.

# %% [markdown]
# ## Pitfalls
#
# - **Percentage returns on a price that crosses zero** give infinite returns and sign flips; the package refuses the setting for a synthetic (BUG-032).
# - **A guard that hides a hole.** The package's `average_position` returns nothing on a day when the price-point volatility is not positive; if you ever call it with percentage volatility on a synthetic you get a position on the positive days only, and the output looks tidy.
# - **A large positive return is not a good sign when the volatility is wrong.** The as-written VIX12 numbers were many times larger than the fixed ones, and so was the risk.
# - **A typo is not always a bug** (BUG-008): find the line that reads the key before you call it one.
# - **A calendar spread's carry is about the curve's bend**, not its slope: two gaps are subtracted.
# - **Back-adjusted and current prices can sit on different sides of zero**; each matters for a different step (the rules see the adjusted price, a percentage return divides by the current one).
# - **Compare recipes only on days both have** (06.1, NOTE-028), and read every Sharpe ratio beside its standard error.
# - **Not financial advice.** Nothing here suggests that any of these versions works; paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The **VIX** futures curve slopes up on most days of this data (**contango**), so a **calendar spread** (short the second series, long the first) has a **current price at or below zero** on most of its dates; the bond spreads of 08.1 and 08.2 never do.
# - A **percentage return** of such a price is infinite when the previous price is zero and has the wrong sign when it is negative; sizing from it gives a position that changes sign (BUG-032). A synthetic needs **price-difference volatility**, and the config requires it.
# - Shown both ways: percentage volatility leaves an average position only on positive-price days in the package (the original, unguarded, has negative and infinite ones), and a simple profit and loss sized that way runs at a large multiple of the risk target; with price differences it is closer to the target but still above it.
# - As written, recipe 30-spread's realised volatility was a large multiple of the target; fixed, it is much closer but still **above** the target, and the reason is not known.
# - **BUG-008** (`edollar3`) is a typo with no effect: only the base's multiplier is read.
# - The **annualised carry** of a calendar spread is a difference of two gaps in the curve, divided by the base's contract spacing (negative here, the carry contract is the month before).
# - Part VIII: only recipe 28 has a negative net Sharpe ratio; every Sharpe ratio is small against its standard error; all four run above the risk target; costs differ widely between recipes. One history, one set of literals: a description, not evidence.
#
# ## Glossary terms
#
# - **Calendar spread**, **Standard error (of the Sharpe ratio)** (new terms).
# - **Contango**, **Backwardation**, **Futures curve (term structure)**, **VIX**, **Percentage return**, **Price-difference volatility**, **Synthetic instrument (relative-value instrument)**, **Triplet**, **Common sample**, **Cost drag**, **Fixed capital**, **Realised volatility**, **Annualised carry** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 30.
# - Previous: [08.2](08_2_triplets.ipynb), *Triplets*.
# - Next: [09.1](09_1_running_afts3.ipynb), *Running AFTS3 as an application* (Part IX).
