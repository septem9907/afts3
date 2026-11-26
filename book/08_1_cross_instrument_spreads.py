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
# # 08.1 Cross-instrument spreads
#
# ## Where this comes from
#
# Every strategy so far has traded one futures market at a time, or a list of them side by side. Chapter 28 does something
# different: it **builds a new instrument out of two existing ones** and then trades that new instrument with the rules you
# already know (carry and trend, 04.2). The new instrument is a **relative-value instrument**, also called a **spread** when it has two
# parts. Its price is not the price of anything you can buy. It is a weighted sum of prices: some of one market, taken the other way
# round, plus some of another.
#
# The chapter's example is the US 10-year note future against the US 5-year note future. A single function,
# `transform_into_RV_prices`, builds the new price, its carry and its metadata; the rest of the script is the chapter 11
# pipeline (04.2) run on that one new instrument, with the volatility measured on **price differences**.
# **Spoiler: on this data the strategy loses money.** The notebook says so plainly, measures how much, compares it with the same
# rules applied to each bond future alone, and separates what is measured from what is only a reading.
#
# | | |
# |---|---|
# | AFTS chapter | 28 (relative value, cross-instrument spreads) |
# | Original file | `legacy/afts_original/chapter28.py` (`transform_into_RV_prices`, and the script under `__main__`) |
# | `afts3` modules | `afts3.backtest.synthetic` (`synthetic_prices`, `synthetic_carry`, `synthetic_instrument`), `afts3.config.models` (`SyntheticSpec`, `ComponentSpec`), `afts3.backtest.engine` (`prepare_inputs`, `run_backtest`) |
# | Recipe id | `28` (`afts3.chapters.run_recipe("28")`, config `examples/configs/ch28_relative_value_bonds.yaml`) |
# | Bug-log entries | [NOTE-027](../docs/bug-log.md) (ratios, contracts per leg, the name mismatch), [NOTE-028](../docs/bug-log.md) (common dates and carry), [NOTE-011](../docs/bug-log.md) (positions on the synthetic's own dates), [BUG-004](../docs/bug-log.md) (carry smoothing, fixed in every recipe), [BUG-032](../docs/bug-log.md) (a preview; taught in 08.3) |
#
# What the original does, read from the code: the function takes the legs' back-adjusted prices (00.2), multiplies each by its
# ratio and adds them; it does the same with the current prices and with the two price columns of each carry table; it takes the
# multiplier and the currency of the **first** leg. The script names its instrument `1.5us10_us5`, and its ratio list is
# `[-1, 1.5]` for `["us10", "us5"]`. Its only comment on the ratios is a note that the list holds "-1,R for spreads"; nothing in
# the script says how R was chosen, and the cost of 19.75 per contract has no comment either (both checked in the file).
# This notebook does not invent a method for either.

# %% [markdown]
# ## Why this matters
#
# 1. **A new kind of instrument.** A spread has no exchange price and no contract of its own. You hold it by holding its legs.
#    Knowing exactly how many contracts of each leg one unit of the spread means is the difference between the hedge you
#    wanted and a position you did not.
# 2. **The data of a spread is the intersection of its legs.** A date on which one leg has no price has no spread price.
#    We count the dates that disappear, and why you must not fill them.
# 3. **Carry of a spread is a weighted sum, with one assumption hidden in it.** The recipe divides by the contract spacing of the
#    first leg. That is right only when every leg has the same spacing. We check it on this data.
# 4. **The volatility has to be the volatility of the spread's price changes, not of a percentage return.** Here it is a
#    detail; in 08.3 it breaks the strategy (BUG-032).
# 5. **A strategy that loses.** Recipe 28 has a negative Sharpe ratio on this data. A hedged pair that earns nothing is a good test
#    of how you read a backtest: we compare it with its legs traded alone and say what the comparison does and does not show.

# %% [markdown]
# ## Learning objectives
#
# - Say what a relative-value instrument is and compute its adjusted price, current price and carry from its legs.
# - Convert a ratio in price points into contracts per leg, and explain why the original's name for its instrument is misleading (NOTE-027).
# - Count the dates a spread loses to its youngest leg and say why they are not filled (NOTE-028).
# - Show that the spread's carry equals the weighted sum of its legs' carry when their contract spacings agree, and what changes if they do not.
# - Say why the volatility of a spread is measured on price differences.
# - Run recipe 28, read its results (losing, noisy), and compare it with the same rules applied to each leg alone on the same days, without
#   reading the comparison as advice.
#
# ## Prerequisites
#
# - 04.1 (carry and contract spacing), 04.2 (the chapter 11 pipeline: carry and EWMAC, FDM, buffering), 01.4 (blended volatility),
#   01.5 (position sizing), 03.2 (costs).

# %% [markdown]
# ## Intuition first
#
# ### What a relative-value instrument is
#
# Two US government bond futures, the 10-year (US10) and the 5-year (US5), mostly move together: when interest rates fall both
# prices rise. A trader who is **long one and short the other** is no longer betting on the direction of rates; what is left is the
# **difference** between the two, how the long end of the curve moves against the shorter one. Chapter 28 turns that difference into
# a price series so that the machinery built for single instruments can trade it.
#
# - The **ratio** of a leg is the number the leg's price is multiplied by. The recipe uses $-1$ for US10 and $+1.5$ for US5. A negative ratio means the
#   leg is **sold** when the spread is bought.
# - The **base** is the first leg of the list. The synthetic takes its multiplier, its currency and, for carry, its contract dates.
# - The **synthetic price** is $P^{\text{syn}}_t = \sum_i r_i\,P^{(i)}_t$: each leg's price times its ratio, added up.
#
# We load the two legs and the recipe's own configuration, and print what each leg is.

# %%
import time

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pandas.testing import assert_series_equal

from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import prepare_inputs, run_backtest
from afts3.backtest.synthetic import synthetic_carry, synthetic_instrument, synthetic_prices
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import StrategyConfig, load_config
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.carry import annualised_carry, contract_year_fraction
from afts3.risk.sizing import average_position
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
catalogue = repo.catalogue()
config28 = load_config(CONFIG_DIR / "ch28_relative_value_bonds.yaml")
PAIRS = config28.synthetic["US10_US5"].pairs  # (code, ratio), the base first
CODES = [code for code, _ in PAIRS]
RATIOS = dict(PAIRS)
prices = {code: repo.daily_prices(code) for code in CODES}
carry_tables = {code: repo.carry(code) for code in CODES}
BASE = CODES[0]
M_BASE = catalogue.get(BASE).multiplier

print("synthetic in the config:", config28.synthetic["US10_US5"].model_dump())
print("instrument traded:", config28.instruments)
legs = pd.DataFrame(
    {
        code: {
            "ratio": RATIOS[code],
            "multiplier": catalogue.get(code).multiplier,
            "currency": catalogue.get(code).currency,
            "first price": prices[code]["adjusted"].first_valid_index().date(),
            "last price": prices[code]["adjusted"].last_valid_index().date(),
            "days with a price": int(prices[code]["adjusted"].notna().sum()),
        }
        for code in CODES
    }
).T
legs

# %% [markdown]
# Both legs are quoted in US dollars with the same multiplier (the table above), so one point of either future is worth the same
# money. The legs start and end on different dates; we come back to that below.
#
# ### The synthetic price and how quiet it is
#
# We add the two back-adjusted prices with the ratios, on the dates where both exist, and look at the daily changes (in price points)
# of each leg and of the sum. The back-adjusted price is the one whose daily changes are the real gains and losses of holding the contract (00.2),
# so the changes of the sum are the changes of the spread.

# %%
adjusted = pd.concat({code: prices[code]["adjusted"] for code in CODES}, axis=1, sort=True)
weighted = adjusted * pd.Series(RATIOS)  # ratio x price, leg by leg
by_hand = weighted.sum(axis=1, skipna=False).dropna()  # NaN if any leg is missing, then dropped
changes = adjusted.loc[by_hand.index].diff()
changes["synthetic"] = by_hand.diff()
changes = changes.dropna()
summary = pd.DataFrame(
    {
        "std of daily change (price points)": changes.std(),
        "correlation with US10's change": changes.corr()[BASE],
        "correlation with US5's change": changes.corr()["US5"],
    }
)
print("dates with a synthetic price:", len(by_hand))
summary

# %%
fig, axes = plt.subplots(2, 1, sharex=True, figsize=(9, 6), gridspec_kw={"height_ratios": [3, 2]})
adjusted.loc[by_hand.index].plot(ax=axes[0])
axes[0].set_ylabel("back-adjusted price")
axes[0].set_title("The two legs, and the synthetic price built from them")
by_hand.plot(ax=axes[1], color="C2", label="synthetic = -1 x US10 + 1.5 x US5")
axes[1].set_ylabel("synthetic price")
axes[1].legend()
plt.show()

# %% [markdown]
# Read the table. The two legs' daily changes are almost perfectly correlated (the correlation of US5 with US10 is in the
# column of US10's changes), yet the synthetic's changes are much smaller than either leg's: the shared part of the two moves cancels
# in the sum. What is left is the part that does **not** move together, and that is what the strategy is trading. The synthetic is
# nearly uncorrelated with US5 and negatively correlated with US10: that follows from the signs and sizes of the ratios.
# Because its changes are small, its volatility estimate is small and the strategy takes a large position in it (we meet the sizes below).
#
# ### Why 1.5?
#
# The original hard-codes the ratio and does not say how it was chosen. The next cell prints one measured number for reference, the ratio of the two
# legs' daily-change standard deviations on the dates both have a price. We make no claim about how the original's ratio was chosen.

# %%
leg_vol_ratio = changes[BASE].std() / changes["US5"].std()
print(f"std of US10's daily change / std of US5's daily change, common dates: {leg_vol_ratio:.3f}  (the recipe's ratio on US5: {RATIOS['US5']})")

# %% [markdown]
# ### Ratios are in price points: contracts per leg
#
# The ratios multiply **prices**, not contracts. The synthetic contract takes the **base's** multiplier $M_{\text{base}}$, so one point of
# the synthetic is worth $M_{\text{base}}$ dollars. A leg with a different multiplier $M_i$ therefore enters in a different number of contracts:
#
# $$ n_i = r_i\,\frac{M_{\text{base}}}{M_i}. $$
#
# - $n_i$ is the number of contracts of leg $i$ in one synthetic contract; a negative number means selling.
# - The step: the money value of the synthetic's daily change is $M_{\text{base}}\sum_i r_i\,\Delta P^{(i)}$. The money value of leg $i$ is
#   $n_i M_i\,\Delta P^{(i)}$. Setting the two equal for every leg gives the formula.
# - For a trader: the ratio tells you the **price weight**; to place the orders you need the contracts, which follow from the multipliers.
#
# For recipe 28 the two multipliers are equal, so contracts and ratios coincide. For the triplet of 08.2 they do not. The next
# cell prints the table, and the name the original gave its instrument (NOTE-027).

# %%
contracts_per_leg = pd.DataFrame(
    {
        "ratio (price points)": pd.Series(RATIOS),
        "multiplier": pd.Series({c: catalogue.get(c).multiplier for c in CODES}),
    }
)
contracts_per_leg["contracts per synthetic contract"] = (
    contracts_per_leg["ratio (price points)"] * M_BASE / contracts_per_leg["multiplier"]
)
print(contracts_per_leg)
ORIGINAL_NAME = "1.5us10_us5"  # the name chapter28.py gives its instrument
ORIGINAL_CODES, ORIGINAL_RATIOS = ["us10", "us5"], [-1, 1.5]  # the script's own lists
print("\nthe original's name:", ORIGINAL_NAME)
print("the original's ratio of each code:", dict(zip(ORIGINAL_CODES, ORIGINAL_RATIOS)))
print("the package's name for it:", list(config28.synthetic))

# %% [markdown]
# The name `1.5us10_us5` reads as "1.5 of US10 against US5", but the script's own lists put the 1.5 on **US5** and the $-1$ on US10 (the printout
# above). The strategy is the same either way; the name is a slip (NOTE-027). The package names a synthetic by its components, base first.
#
# ### Dates: a spread exists only where every leg has a price (NOTE-028)
#
# A price for the spread needs a price for every leg that day. Where one leg is missing there is no spread price, and the original does not fill
# it. Why not? Because a filled-in leg price is a price nobody traded. The next cell shows what a sum that **skips** the missing leg would
# do on a day when one leg has no price: it returns the other leg's weighted price, a "spread" that is not one. The recipe sums with
# `skipna=False`, which gives NaN, and then drops the row.

# %%
one_missing = adjusted[adjusted.notna().sum(axis=1) == 1].loc["1990":"2021"]
day = one_missing.index[0]
print("a date with exactly one leg priced:", day.date(), "\n", adjusted.loc[day].to_dict())
print("sum that skips the missing leg:", (adjusted.loc[day] * pd.Series(RATIOS)).sum(skipna=True))
print("sum that does not (the recipe):", (adjusted.loc[day] * pd.Series(RATIOS)).sum(skipna=False))

# %% [markdown]
# Now count the dates. Rows of the union of the two legs' dates are classified by why the spread has no price there.

# %%
union_rows = len(adjusted)
any_leg = adjusted.notna().any(axis=1)
all_legs = adjusted.notna().all(axis=1)
youngest_start = max(adjusted[c].first_valid_index() for c in CODES)
oldest_end = min(adjusted[c].last_valid_index() for c in CODES)
lost = adjusted[any_leg & ~all_legs]
lost_table = pd.Series(
    {
        "rows in the union of dates": union_rows,
        "rows with no price at all (both legs missing)": int((~any_leg).sum()),
        "rows with a price on at least one leg": int(any_leg.sum()),
        "rows with a price on every leg (the synthetic's dates)": int(all_legs.sum()),
        "lost: before the youngest leg starts": int((lost.index < youngest_start).sum()),
        "lost: after the shortest leg ends": int((lost.index > oldest_end).sum()),
        "lost: inside the common period, one leg missing": int(((lost.index >= youngest_start) & (lost.index <= oldest_end)).sum()),
    }
)
print("the youngest leg starts on", youngest_start.date(), "and the first leg to end does so on", oldest_end.date())
lost_table

# %%
both_tables = prices[CODES[0]].index.intersection(prices[CODES[1]].index)
print("dates present in both legs' tables:", len(both_tables), "| of which both legs have a finite adjusted price:", int(adjusted.loc[both_tables].notna().all(axis=1).sum()))

# %% [markdown]
# Most of the dates lost are the early years of the older leg (US10 has data from before US5 existed), plus a few holidays on which only one
# of the two markets has a price. A count of "dates present in both tables" is slightly larger than the synthetic's dates (the last printout): on a few
# dates both tables have a row but one leg's adjusted price is missing, and such a date has no synthetic price. NOTE-028 counts the dates present
# in every table; the notebook counts those with a price on every leg, which is what the synthetic needs. The synthetic's calendar is the intersection, so **adding a younger leg shortens the
# spread's history** (08.2 shows it for US2).
#
# ### Carry of a spread
#
# The carry of a single future (04.1) is the gain from holding it while it rolls down an unchanged curve: the price of the contract you hold
# minus the price of its carry contract, divided by the years between them. The carry table stores, each day, the `price` of the held contract, the `carry`
# (the price of the neighbouring contract), and their two contract dates `price_contract` and `carry_contract`.
#
# The synthetic's carry row is built column by column, the same way as its price:
#
# - `price` and `carry` of the synthetic are the **ratio-weighted sums** of the legs' columns;
# - `price_contract` and `carry_contract` are the **base's** (a weighted sum of contract dates would mean nothing).
#
# Then the usual formula gives the annualised carry, in price points per year. We do it by hand for one day.

# %%
STAMP = pd.Timestamp("2010-03-04")
rows = pd.concat({code: carry_tables[code].loc[STAMP] for code in CODES}, axis=1)
print(rows.loc[["price", "carry", "price_contract", "carry_contract"]])
syn_price = sum(RATIOS[c] * carry_tables[c].loc[STAMP, "price"] for c in CODES)
syn_carry = sum(RATIOS[c] * carry_tables[c].loc[STAMP, "carry"] for c in CODES)
spacing_years = float(
    contract_year_fraction(pd.Series([carry_tables[BASE].loc[STAMP, "carry_contract"]]))[0]
    - contract_year_fraction(pd.Series([carry_tables[BASE].loc[STAMP, "price_contract"]]))[0]
)
print(f"\nsynthetic price column: {syn_price:.4f}, synthetic carry column: {syn_carry:.4f}")
print(f"base's contract spacing: {spacing_years:.4f} years")
print(f"annualised carry of the spread, by hand: {(syn_price - syn_carry) / spacing_years:.4f} price points a year")
for code in CODES:
    print(f"  annualised carry of {code} alone: {float(annualised_carry(carry_tables[code].loc[[STAMP]]).iloc[0]):.4f}")

# %% [markdown]
# Compare the lines: the spread's annualised carry is $-1$ times US10's plus $1.5$ times US5's, up to rounding. On this day the spread's carry is
# small next to the legs' own because the two carries mostly cancel, just as the price changes did.
#
# **The hidden assumption.** The recipe adds the raw gaps `price - carry` of the legs and divides **once**, by the **base's** spacing. That equals the
# sum of the legs' own annualised carries only if every leg has the same spacing. The cell below checks it on every day where all the carry columns
# exist, and then shows with two invented legs what happens when the spacings differ.

# %%
library_carry = synthetic_carry(carry_tables, PAIRS, by_hand.index, code="US10_US5")
complete_rows = pd.concat([carry_tables[c][["price", "carry"]] for c in CODES], axis=1, sort=True).notna().all(axis=1)
complete_dates = complete_rows[complete_rows].index.intersection(library_carry.dropna().index)
sum_of_legs = sum(RATIOS[c] * annualised_carry(carry_tables[c]) for c in CODES)
gap_to_sum = (annualised_carry(library_carry).loc[complete_dates] - sum_of_legs.loc[complete_dates]).abs()
spacings = pd.DataFrame(
    {
        c: contract_year_fraction(carry_tables[c]["carry_contract"]) - contract_year_fraction(carry_tables[c]["price_contract"])
        for c in CODES
    }
).dropna()
print("days compared:", len(complete_dates), "| largest gap, spread's carry minus weighted sum of the legs' carries:", float(gap_to_sum.max()))
print("distinct contract spacings of each leg, in years:", {c: sorted(spacings[c].round(4).unique().tolist()) for c in CODES})
print("rows where the two legs' spacings differ:", int(((spacings[CODES[0]] - spacings["US5"]).abs() > 1e-9).sum()), "of", len(spacings))

# the invented legs: A with a quarter-year spacing (base), B with a month
raw_a, raw_b = 1.0, 0.5  # price - carry, in points
space_a, space_b = 0.25, 1 / 12
once = (-1 * raw_a + 1.5 * raw_b) / space_a  # the recipe: one division, by the base's spacing
each = -1 * raw_a / space_a + 1.5 * raw_b / space_b  # each leg annualised by its own spacing
print(f"\ninvented legs: divide once by the base's spacing {once:.3f}; annualise each leg alone and add {each:.3f}")

# %% [markdown]
# On this data the largest gap is rounding dust and the legs' spacings are the same every day (a quarter of a year, which the contract codes write in two
# ways, depending on whether the next contract is in the next year). So the shortcut is exact here. With the invented
# legs the two answers differ, which is why a spread of legs with different spacing (a calendar spread against a quarterly one) would need its own treatment.
# The package keeps the original's method (NOTE-028) and the check above is the reason this is safe for recipe 28.
#
# **Roll timing.** Two legs roll from one contract to the next on different days. The spread uses the **base's** contract dates only. On some days the base is on a different
# contract month from the other leg; the next cell counts them. It affects which contract's carry is read, not the arithmetic.
#
# **Days without a complete carry row.** The carry table of a leg can have a price on a day for which the carry columns are missing. The spread's carry row
# needs all of them. Where it is incomplete, the last complete row is carried forward onto the price dates.

# %%
price_contracts = pd.DataFrame({c: carry_tables[c]["price_contract"] for c in CODES}).dropna()
print("rows where the base's price contract differs from US5's:", int((price_contracts[BASE] != price_contracts["US5"]).sum()), "of", len(price_contracts))
prices_dates = library_carry.index
base_complete = carry_tables[BASE][["price_contract", "carry_contract"]].notna().all(axis=1)
own = complete_rows & base_complete.reindex(complete_rows.index, fill_value=False)
n_own = int(own.reindex(prices_dates, fill_value=False).sum())
print("synthetic price dates:", len(prices_dates), "| with a complete carry row of their own:", n_own, "| carried forward from an earlier day:", len(prices_dates) - n_own - int(library_carry["price"].isna().sum()), "| before the first complete row (carry missing):", int(library_carry["price"].isna().sum()))

# %% [markdown]
# ### Volatility of a spread: price differences (a preview)
#
# The chapter 11 pipeline divides everything by a volatility estimate. For an ordinary future that estimate is the blended volatility of **percentage** returns
# (01.4): the day's price change over yesterday's price. For the spread the original passes `use_perc_returns=False`, with the comment "otherwise will
# cause problems": the volatility is that of the **price changes in points**. Two reasons, one measured here and one that comes in 08.3:
#
# - A spread's price is a difference of prices, so a percentage of it is a percentage of nothing you pay. Money is made on the price **change** times the multiplier,
#   so the volatility that sizes the position is the one in price points.
# - A spread's price can be zero or negative, and then a percentage return is meaningless. The bond spread of this notebook stays positive (the printout below), so here the two
#   methods give similar answers; the VIX spreads of 08.3 do not, and one of the original's scripts forgot the argument there (BUG-032).
#
# Below, the same sizing with both volatility estimates, and what the config does when you ask for the second.

# %%
inputs28 = prepare_inputs(config28, repo)["US10_US5"]
syn_adjusted, syn_current = inputs28.adjusted, inputs28.current
vol_diff = blended_vol(syn_adjusted, syn_current, use_perc_returns=False)
vol_perc = blended_vol(syn_adjusted, syn_current, use_perc_returns=True)
avg_diff = average_position(config28.capital, config28.risk_target, config28.idm, 1.0, inputs28.fx, inputs28.multiplier, vol_diff)
avg_perc = average_position(config28.capital, config28.risk_target, config28.idm, 1.0, inputs28.fx, inputs28.multiplier, vol_perc)
both = pd.DataFrame({"price differences": avg_diff, "percentage returns": avg_perc}).dropna()
print("lowest synthetic current price:", round(float(syn_current.min()), 2), "| highest:", round(float(syn_current.max()), 2))
print("average position in synthetic contracts (mean over days):")
print(both.mean().round(1).to_string())
print("median of (percentage-based position / price-difference-based position):", round(float((both["percentage returns"] / both["price differences"]).median()), 3))
try:
    config28.with_updates(vol={"use_perc_returns": True})
except ValueError as error:
    print("\nthe config refuses percentage vol for a synthetic:\n", [line.strip() for line in str(error).splitlines() if "BUG-032" in line][0])

# %% [markdown]
# While the price stays far from zero the two estimates are close (the median ratio is printed). The package does not leave the choice open: a config that
# has a synthetic instrument **must** say `vol: {use_perc_returns: false}`, and otherwise raises an error that names BUG-032. In 08.3 you will see why.

# %% [markdown]
# ## The maths, explained
#
# Everything above is a handful of sums. Written out, for legs $i = 1,\dots,k$ with the base first:
#
# - **Price.** $P^{\text{syn}}_t = \sum_i r_i\,P^{(i)}_t$ on every date where all $k$ prices exist. It is applied to the back-adjusted prices (the changes are the gains) and to the current
#   prices (the actual contract prices, used only for the volatility scale). A date with a missing leg is dropped, never filled.
# - **Contracts.** $n_i = r_i\,M_{\text{base}}/M_i$ (above).
# - **Carry.** $\text{carry}^{\text{syn}} = \dfrac{\sum_i r_i\,(P^{(i)}_{\text{held}} - P^{(i)}_{\text{carry contract}})}{y_{\text{carry}} - y_{\text{price}}}$, where $y$ is the year fraction of the **base's**
#   two contract dates (04.1). Why one denominator: it is exact when every leg has the same spacing (checked above) and the original did not
#   generalise it.
# - **Volatility.** $\sigma^{\text{syn}}$ is the blended volatility (01.4) of the daily changes $\Delta P^{\text{syn}}_t$, in price points, annualised by $\sqrt{256}$.
# - **Position.** The average position is $\bar N_t = \dfrac{K\,\tau\,\text{IDM}\,w}{M_{\text{base}}\cdot \text{FX}\cdot\sigma^{\text{syn}}_t}$ with capital $K$, risk target $\tau$ (01.3), IDM and
#   weight $w$ (02.1); the forecast scales it as in 03.4; buffering holds it inside a band (03.5). The position is in **synthetic contracts**.
#
# For a trader: a small-volatility synthetic means a large position in it, and a large position in the legs. (General intuition, not measured here: a position
# sized to quiet days is exposed if the synthetic suddenly moves more.)

# %% [markdown]
# ## Build it yourself
#
# Three exercises. The first two use small invented numbers, the third uses the repository.

# %% [markdown]
# ### Exercise 1: the synthetic price and its carry, by hand
#
# Two invented futures, A (the base) and B, with the ratios $-1$ and $1.5$. A's contract held is June, its carry contract September (a quarter of a year later).
# Using the table below, set:
#
# - `price_last`: the synthetic price on the **last** date;
# - `carry_last`: the synthetic's annualised carry on the last date, in price points a year.

# %%
EX1_DATES = pd.to_datetime(["2024-03-04", "2024-03-05", "2024-03-06"])
EX1_PRICES = pd.DataFrame({"A": [110.0, 110.5, 111.5], "B": [100.0, 100.25, 100.75]}, index=EX1_DATES)
EX1_RATIOS = {"A": -1.0, "B": 1.5}
EX1_CARRY = {  # on the last date: price of the held contract, price of the carry contract
    "A": dict(price=111.5, carry=111.0, price_contract=20240600, carry_contract=20240900),
    "B": dict(price=100.75, carry=100.5),
}
price_last = None  # TODO: synthetic price on 2024-03-06
carry_last = None  # TODO: synthetic annualised carry on 2024-03-06

# %%
_pairs = list(EX1_RATIOS.items())
_lib_price = synthetic_prices(
    {c: EX1_PRICES[c] for c in EX1_PRICES}, {c: EX1_PRICES[c] for c in EX1_PRICES}, _pairs, code="toy"
)["adjusted"].iloc[-1]
_frames = {
    c: pd.DataFrame([EX1_CARRY[c]], index=EX1_DATES[-1:]).astype({k: "Int64" for k in EX1_CARRY[c] if k.endswith("contract")})
    for c in EX1_CARRY
}
# the library checks every leg's contract spacing (NOTE-028): give B the same contracts as A
_frames["B"] = _frames["B"].assign(price_contract=_frames["A"]["price_contract"], carry_contract=_frames["A"]["carry_contract"])
_lib_carry = annualised_carry(synthetic_carry(_frames, _pairs, EX1_DATES[-1:], code="toy")).iloc[0]
_checks.check_close(price_last, _lib_price, "price_last")
_checks.check_close(carry_last, _lib_carry, "carry_last")

# %% [markdown]
# ### Exercise 2: contracts per leg
#
# An invented triplet: the base `T10` (multiplier 1000) with ratio $-1$, `T2` (multiplier 2000) with ratio $3$ and `T5` (multiplier 500) with ratio $0.5$. The table gives three
# days' price changes in points. Set `contracts`, a dict with the number of contracts of each leg in **one** synthetic contract (negative for selling).
# The check compares the dollar change of your legs with the dollar change of the synthetic on each of the three days.

# %%
EX2_MULT = {"T10": 1000.0, "T2": 2000.0, "T5": 500.0}
EX2_RATIOS = {"T10": -1.0, "T2": 3.0, "T5": 0.5}
EX2_CHANGES = pd.DataFrame(
    {"T10": [0.50, -0.25, 0.125], "T2": [0.0625, 0.25, -0.125], "T5": [0.25, 0.0, 0.375]},
    index=pd.to_datetime(["2024-03-05", "2024-03-06", "2024-03-07"]),
)
contracts = None  # TODO: {"T10": ..., "T2": ..., "T5": ...}

# %%
_synthetic_dollars = EX2_MULT["T10"] * (EX2_CHANGES * pd.Series(EX2_RATIOS)).sum(axis=1)
_legs_dollars = None if contracts is None else sum(contracts[c] * EX2_MULT[c] * EX2_CHANGES[c] for c in EX2_MULT)
_checks.check_close(None if _legs_dollars is None else _legs_dollars.to_numpy(), _synthetic_dollars.to_numpy(), "contracts per leg")

# %% [markdown]
# ### Exercise 3: dates lost
#
# Build a synthetic of US10 (ratio $-1$, the base) and US2 (ratio $2$) from the repository's back-adjusted prices, **by hand** (no library function). Set:
#
# - `n_dates`: the number of dates on which the synthetic has a price;
# - `dates_lost_vs_us10`: the number of dates on which US10 has a price but the synthetic does not.

# %%
us2_adjusted = repo.daily_prices("US2")["adjusted"]
us10_adjusted = prices["US10"]["adjusted"]
n_dates = None  # TODO: dates with a synthetic price
dates_lost_vs_us10 = None  # TODO: US10 price dates without a synthetic price

# %%
_lib = synthetic_prices(
    {"US10": us10_adjusted, "US2": us2_adjusted}, {"US10": us10_adjusted, "US2": us2_adjusted}, [("US10", -1.0), ("US2", 2.0)], code="toy"
)
_checks.check_close(n_dates, len(_lib), "n_dates")
_checks.check_close(dates_lost_vs_us10, int(us10_adjusted.notna().sum()) - len(_lib), "dates_lost_vs_us10")

# %% [markdown]
# ## The library way
#
# `synthetic_prices`, `synthetic_carry` and `synthetic_instrument` do what the cells above did, on plain series and frames, with checks for the cases the original ignores
# (a repeated leg, a zero ratio, infinite prices, no common date). The engine calls them for every entry of the config's `synthetic` section (`prepare_inputs`). We assert that the
# by-hand series and the engine's are the same.

# %%
lib_prices = synthetic_prices(
    {c: prices[c]["adjusted"] for c in CODES}, {c: prices[c]["current"] for c in CODES}, PAIRS, code="US10_US5"
)
assert_series_equal(by_hand, lib_prices["adjusted"], check_names=False, check_freq=False)
assert_series_equal(lib_prices["adjusted"], inputs28.adjusted, check_names=False, check_freq=False)
assert_series_equal(lib_prices["current"], inputs28.current, check_names=False, check_freq=False)
check_carry = inputs28.carry
assert check_carry is not None
pd.testing.assert_frame_equal(library_carry, check_carry, check_freq=False)
print("by-hand adjusted price = library = the engine's input: asserted; carry table of the engine = synthetic_carry: asserted")
instrument28 = synthetic_instrument("US10_US5", [(catalogue.get(c), RATIOS[c]) for c in CODES])
print(instrument28.description, "| multiplier", instrument28.multiplier, "| currency", instrument28.currency, "| cost per contract:", instrument28.cost_per_contract)

# %% [markdown]
# The synthetic's record has the base's multiplier and currency and **no costs** (a base contract's costs do not describe a spread), so the config must give a cost per contract:
# recipe 28 says `cost_per_contract: 19.75`, a number the original states without explanation.
#
# ### Recipe 28
#
# The recipe runs the chapter 11 pipeline on the one synthetic instrument: carry with spans 5, 20, 60 and 120, EWMAC 16/32/64, equal weights and the combined FDM table (04.2), blended volatility on price
# differences, buffering of 0.1, costs on, capital 2 000 000 and risk target 0.10 (the printout of the config above). Returns are percentages of that fixed capital, and the
# positions live on the synthetic's own dates (NOTE-011: the original keeps them on the base leg's longer calendar).

# %%
t0 = time.perf_counter()
result = run_recipe("28")
elapsed = time.perf_counter() - t0
bt = result.backtest
assert bt is not None
CODE = "US10_US5"
net = bt.instrument_returns[CODE].dropna()
forecast = bt.forecasts[CODE].dropna()
position = bt.traded_positions[CODE].ffill().fillna(0.0)
trade_days = int((position.diff().fillna(0.0) != 0).sum())
years = len(net) / BUSINESS_DAYS_IN_YEAR


def describe_run(ret: pd.Series) -> dict[str, float]:
    """Annualised mean, std, Sharpe ratio and worst drawdown, plus the sum of the daily returns."""
    stats = calculate_stats(ret)
    return {
        "ann. mean": stats["ann_mean"],
        "ann. std": stats["ann_std"],
        "Sharpe ratio": stats["sharpe_ratio"],
        "max drawdown": stats["max_drawdown"],
        "sum of daily returns": float(ret.sum()),
    }


print(f"run time {elapsed:.2f} s | return days: {len(net)} ({years:.1f} years) from {net.index[0].date()} to {net.index[-1].date()}")
print(pd.Series(describe_run(net)).round(3).to_string())
print(f"risk target {config28.risk_target} | realised ann. std {describe_run(net)['ann. std']:.3f} | mean |forecast| {forecast.abs().mean():.2f}")
print(f"days the buffered position changes: {trade_days} | largest |position| in synthetic contracts: {position.abs().max():.0f} | mean average position: {bt.average_positions[CODE].mean():.0f}")

# %% [markdown]
# **Read the printout.** The Sharpe ratio is **negative**: over this history, the strategy lost money net of costs. The realised volatility is a little above the 0.10 target, and the
# mean absolute forecast sits in the range Carver's scaling aims at (an average near 10), so the strategy ran as designed; it simply did not earn. The loss is large against the
# fixed capital (the worst drawdown is printed; a real account would have been closed long before, see the glossary entry *fixed capital*).
#
# The original script, run with its carry-smoothing slip (BUG-004: `ewm(span)` read as a centre of mass), gives a somewhat worse result; the package fixes it in every recipe and the bug log
# gives both figures.

# %%
cumulative = net.cumsum()
fig, ax = plt.subplots()
cumulative.plot(ax=ax, label="recipe 28, net of costs")
ax.axhline(0, color="black", linewidth=0.6)
ax.set_ylabel("cumulative sum of daily returns (fixed capital)")
ax.set_title("Recipe 28: -1 x US10 + 1.5 x US5")
ax.legend()
plt.show()

# %% [markdown]
# ## Experiment
#
# Three questions about the loss, each answered by running the recipe's own code with one thing changed.
#
# ### 1. How much is costs?
#
# The recipe charges a cost of 19.75 per contract traded. We run it again with `config.with_updates(costs_enabled=False)`; the vol setting stays `false`, as a synthetic requires.

# %%
gross_run = run_backtest(config28.with_updates(costs_enabled=False), repo)
gross = gross_run.instrument_returns[CODE].dropna()
contracts_traded = float(position.diff().abs().sum())
cost_table = pd.DataFrame({"net (recipe 28)": describe_run(net), "gross (costs off)": describe_run(gross)}).T
cost_table["contracts traded"] = [contracts_traded, contracts_traded]
print("days the buffered position changes:", trade_days, "| annual cost drag (gross minus net mean):", round(float((gross - net).mean() * BUSINESS_DAYS_IN_YEAR), 4))
cost_table.round(3)

# %% [markdown]
# Without costs the Sharpe ratio is still negative: the costs make the loss larger but they are **not** its cause. The cost per contract (19.75) is
# the config's, not a derived figure. The positions are large (the printout above) and the buffered position changes on many days; one plausible reason is that each wobble of the forecast moves many contracts,
# but that is not tested here. The cost drag per year is printed.
#
# ### 2. The legs traded outright with the same rules
#
# Is the loss a property of the *spread* or of these *rules on these two bonds*? We run the same rules on each leg alone, as an ordinary instrument: capital 2 000 000, risk target 0.10,
# weight 1, carry and EWMAC as in the recipe, buffering 0.1, blended volatility on **percentage** returns (the book's default for an ordinary instrument).
# The catalogue has a cost per contract for US10 only; for US5 we **assume** the same figure. It is an assumption, and the gross column needs none.
# We compare on the **common sample**: the days on which all three runs have a return (06.1). The spread's Sharpe ratio on it differs a little from the full-run figure above, because some of its days are not in the sample.
#
# **How noisy is a Sharpe ratio?** One rough measure is the approximate standard error $\sqrt{(1+\tfrac12\,\mathrm{SR}^2)/y}$, where $\mathrm{SR}$ is the annualised Sharpe ratio and $y$ the number of
# years in the sample (06.1 uses the same formula). It says how far a Sharpe ratio might wander by luck alone if daily returns were independent and not very skewed; they are not, so it
# **understates** the noise. A gap between two Sharpe ratios much smaller than this number cannot be told from luck.
#
# This is a comparison on one history, not a recommendation of either.

# %%
LEG_COST = catalogue.get("US10").cost_per_contract
print("US10 catalogue cost per contract:", LEG_COST, "| US5 catalogue cost per contract:", catalogue.get("US5").cost_per_contract, "(assumed equal to US10's below)")


def outright(code: str, costs_enabled: bool = True) -> pd.Series:
    """The recipe's rules on one leg alone: an ordinary config built from the recipe's own dump."""
    dump = config28.model_dump()
    dump["instruments"] = {code: {"weight": 1.0, "cost_per_contract": LEG_COST}}
    dump["synthetic"] = {}
    dump["vol"]["use_perc_returns"] = True  # an ordinary price: percentage returns, the default
    dump["costs_enabled"] = costs_enabled
    return run_backtest(StrategyConfig.model_validate(dump), repo).instrument_returns[code].dropna()


runs = {"recipe 28 (spread)": net, "US10 outright": outright("US10"), "US5 outright": outright("US5")}
runs_gross = {"recipe 28 (spread)": gross, "US10 outright": outright("US10", False), "US5 outright": outright("US5", False)}
common = runs["recipe 28 (spread)"].index
for series in runs.values():
    common = common.intersection(series.index)
print("common sample:", len(common), "days from", common[0].date(), "to", common[-1].date())
comparison = pd.DataFrame(
    {
        name: {
            "Sharpe ratio, net": calculate_stats(runs[name].loc[common])["sharpe_ratio"],
            "Sharpe ratio, gross": calculate_stats(runs_gross[name].loc[common])["sharpe_ratio"],
            "ann. std, net": calculate_stats(runs[name].loc[common])["ann_std"],
            "sum of daily returns, net": float(runs[name].loc[common].sum()),
        }
        for name in runs
    }
).T
years_common = len(common) / BUSINESS_DAYS_IN_YEAR
# approximate standard error of an annualised Sharpe ratio (see the text above the cell)
comparison["approx. standard error of the Sharpe ratio"] = np.sqrt((1 + 0.5 * comparison["Sharpe ratio, net"] ** 2) / years_common)
print(f"years in the common sample: {years_common:.1f}")
comparison.round(3)

# %%
fig, ax = plt.subplots()
for name, series in runs.items():
    series.loc[common].cumsum().plot(ax=ax, label=name)
ax.axhline(0, color="black", linewidth=0.6)
ax.set_ylabel("cumulative sum of daily returns (fixed capital)")
ax.set_title("The spread against its legs, same rules, common sample")
ax.legend()
plt.show()

# %% [markdown]
# **What is measured.** On these days the rules earned a positive Sharpe ratio on each leg alone and a negative one on the spread, gross and net. The legs' standard
# errors are as large as the differences between the two legs, but the gap between the spread and the legs is much larger than either error (the last column).
#
# **What is a reading, not tested.** In this sample the legs' back-adjusted prices ended higher than they started (the next cell prints how far they moved); a trend rule that holds a long position
# in a rising market earns from that, and the spread, by construction, has most of that common move cancelled. One reading is that the legs' result comes from the
# direction of rates and the spread removes it, leaving a smaller, noisier signal. We did not test that. The check below only measures how far each leg moved and
# how the daily returns of the runs are correlated.

# %%
moved = {c: float(prices[c]["adjusted"].loc[common[0]:common[-1]].iloc[-1] - prices[c]["adjusted"].loc[common[0]:common[-1]].iloc[0]) for c in CODES}
print("change in the back-adjusted price over the common sample (points):", {c: round(v, 1) for c, v in moved.items()})
print("correlation of the daily returns of the runs:")
print(pd.DataFrame({name: series.loc[common] for name, series in runs.items()}).corr().round(3))

# %% [markdown]
# The spread's returns are not strongly related to either leg's. Beyond that we say no more: two bond futures, one history, one set of rules. The noise lesson of the book applies:
# a Sharpe ratio from one instrument has a standard error comparable to the effect you are looking at.
#
# ### 3. What this notebook does not do
#
# Recipe 28 uses ratios and a cost that the original hard-codes. We did not search for ratios that make the spread profitable, and we would not: choosing ratios on the same data you then test
# on is a way to fool yourself. The next notebook changes one ratio, as an experiment, and shows how much a result can move for reasons that have nothing to do with the strategy.

# %% [markdown]
# ## Pitfalls
#
# - **Summing with a missing leg.** `sum()` skips NaN by default and returns the other leg's price. The spread needs `skipna=False` and then `dropna()`.
# - **Ratios are in price points, not contracts.** The conversion needs the multipliers. For a leg with a different multiplier than the base the contracts differ from the ratio (NOTE-027).
# - **The original's name misleads.** `1.5us10_us5` puts the 1.5 on US5 (NOTE-027).
# - **Adding a young leg shortens the history.** The spread starts when the youngest leg does (NOTE-028).
# - **The carry shortcut needs equal spacings.** Check it before using a leg with a different contract cycle (NOTE-028).
# - **Percentage volatility is the wrong tool for a spread**, and a config with a synthetic refuses it (BUG-032, 08.3).
# - **A hedged pair is not a safe pair.** Recipe 28 lost money, and a result like this says as much about the rules and the sample as about the spread.
# - **Not financial advice.** Nothing here suggests that any of these versions works; paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - A **relative-value instrument** (synthetic instrument) is a weighted sum of the prices of its **components** (legs), base first; the **synthetic price** is $\sum r_i P^{(i)}$ on the back-adjusted and the current prices.
# - The **ratio** of a leg is in price points; the **contracts per leg** are $r_i M_{\text{base}}/M_i$ (NOTE-027). The original's name `1.5us10_us5` puts the 1.5 on the wrong leg.
# - The synthetic exists only on the **common dates** of its legs (NOTE-028); adding a younger leg shortens the history, and a missing leg is never filled.
# - The **synthetic carry** adds the legs' price and carry columns and annualises with the **base's** contract spacing, which is exact here because every leg has the same spacing (NOTE-028).
# - The volatility of a synthetic is measured on **price differences** (**price-difference volatility**); the config refuses percentage volatility for a synthetic (BUG-032, 08.3).
# - Recipe 28 has a negative Sharpe ratio on this data, gross as well as net; the same rules on each leg alone earn a positive one on the same days. One history, noisy standard errors: a description, not evidence for or against spreads.
#
# ## Glossary terms
#
# - **Synthetic instrument (relative-value instrument)**, **Spread**, **Leg ratio**, **Contracts per leg**, **Base (of a synthetic)**, **Common dates**, **Price-difference volatility** (new terms).
# - **Back-adjusted price** (`adjusted`), **Current price** (`current`), **Annualised carry**, **Carry contract**, **Multiplier (point value)**, **Blended volatility**, **Buffer (no-trade zone)**, **Common sample**, **Fixed capital**, **Leg** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 28.
# - Previous: [07.3](07_3_mean_reversion_overlays.ipynb), *Safer mean reversion with overlays*.
# - Next: [08.2](08_2_triplets.ipynb), *Triplets*.
