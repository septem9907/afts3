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
# # 08.2 Triplets
#
# ## Where this comes from
#
# 08.1 built a synthetic instrument from **two** futures. Nothing in the construction needs two: the function of chapter 28 takes a list of any length. Chapter 29 uses it with **three**
# US Treasury futures, the 5-year note (US5), the 2-year note (US2) and the 10-year note (US10), and trades the result with the same rules as chapter 28 (carry and EWMAC, 04.2).
# A relative-value instrument with three legs is called a **triplet**; this particular shape, with the middle maturity on one side and the two outer maturities on the other, is a **butterfly**.
# The original script `chapter29.py` has no function of its own: it imports `transform_into_RV_prices` from chapter 28 and runs the pipeline.
# This notebook shows what the third leg changes (the history gets shorter, the contracts per leg need the multipliers, the triplet's price moves very little), runs recipe 29, and then does something
# the original does not: it changes **one ratio** as a labelled experiment to see how much a result moves.
#
# | | |
# |---|---|
# | AFTS chapter | 29 (relative value, triplets) |
# | Original file | `legacy/afts_original/chapter29.py` (the script under `__main__`; it uses `chapter28.transform_into_RV_prices`) |
# | `afts3` modules | `afts3.backtest.synthetic`, `afts3.config.models` (`SyntheticSpec`), `afts3.backtest.engine` (`prepare_inputs`, `run_backtest`) |
# | Recipe id | `29` (`afts3.chapters.run_recipe("29")`, config `examples/configs/ch29_triplet_bonds.yaml`) |
# | Bug-log entries | [NOTE-027](../docs/bug-log.md) (ratios are price points; contracts per leg), [NOTE-028](../docs/bug-log.md) (common dates, carry), [NOTE-011](../docs/bug-log.md), [BUG-004](../docs/bug-log.md) (carry smoothing, fixed), [BUG-032](../docs/bug-log.md) (08.3) |
#
# What the original does, read from the code: the legs are `["us5", "us2", "us10"]` with ratios `[-1, 1.5, 0.25]` and multipliers 1000, 2000 and 1000 as the script's own dict;
# the instrument is called `1.5US2/US5/0.25US10`, a name that lists the ratios correctly this time. Volatility is on price differences, the cost per contract is a literal 30,
# and neither that number nor the ratios have a comment (checked in the file): the script does not say how they were chosen, and this notebook does not make a method up.

# %% [markdown]
# ## Why this matters
#
# 1. **Ratios and contracts are different numbers.** With three legs and three multipliers, the number of contracts of each leg in one synthetic contract is no longer the ratio. Getting it wrong is a different hedge.
# 2. **Every leg you add shortens the history.** The triplet exists only from the day its youngest leg starts. We count what is lost.
# 3. **Small price moves, large positions.** A butterfly's price barely moves, so its volatility estimate is small and the risk-targeted position is large. We look at the numbers.
# 4. **A result moves when a ratio moves.** We change one ratio over a grid, measure how far the Sharpe ratio moves, and set that against its noise. This is the most useful part of the notebook for
#    anyone tempted to tune a backtest.

# %% [markdown]
# ## Learning objectives
#
# - Describe a butterfly of three bonds and compute contracts per leg from ratios and multipliers.
# - Count the dates lost to the youngest leg and compare with the same spread without it.
# - Measure how the triplet's daily changes relate to each leg's, and say how much of each leg's movement cancels.
# - Run recipe 29, read its results and costs with their uncertainty, and compare gross with net.
# - Run a one-ratio sensitivity experiment, label it as an experiment, and say what it does not show.
#
# ## Prerequisites
#
# - 08.1 (the synthetic price, NOTE-027, NOTE-028, price-difference volatility), 04.2 (the pipeline), 03.2 and 06.3 (costs, buffering).

# %% [markdown]
# ## Intuition first
#
# ### A butterfly of three bonds
#
# In a butterfly you hold the **body** (the middle leg) in one direction and the two **wings** (the outer legs) in the other. Here the body is US5 and the wings are US2 and US10:
# the triplet is **short US5, long US2 and long US10**. Where the curve of yields between 2 and 10 years bends, the three prices move by different amounts and the butterfly captures the **curvature**
# rather than the direction of rates. That is the idea; this notebook measures what the data does.
#
# The configuration lists the base first. For the triplet the base is US5, so the synthetic takes **US5's** multiplier and currency.

# %%
import time

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pandas.testing import assert_series_equal

from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import prepare_inputs, run_backtest
from afts3.backtest.synthetic import synthetic_prices
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.trading.costs import deflated_cost_per_contract

repo = ParquetRepository()
catalogue = repo.catalogue()
config29 = load_config(CONFIG_DIR / "ch29_triplet_bonds.yaml")
CODE = "US5_US2_US10"
PAIRS = config29.synthetic[CODE].pairs
CODES = [c for c, _ in PAIRS]
RATIOS = dict(PAIRS)
BASE = CODES[0]
M_BASE = catalogue.get(BASE).multiplier
prices = {c: repo.daily_prices(c) for c in CODES}

print("synthetic in the config:", config29.synthetic[CODE].model_dump())
print("instrument traded:", config29.instruments)
legs = pd.DataFrame(
    {
        c: {
            "role": {"US5": "body (base)", "US2": "wing", "US10": "wing"}[c],
            "ratio": RATIOS[c],
            "multiplier": catalogue.get(c).multiplier,
            "first price": prices[c]["adjusted"].first_valid_index().date(),
            "last price": prices[c]["adjusted"].last_valid_index().date(),
        }
        for c in CODES
    }
).T
legs["contracts per synthetic contract"] = [RATIOS[c] * M_BASE / catalogue.get(c).multiplier for c in CODES]
legs

# %% [markdown]
# **Contracts per leg (NOTE-027).** US2 has a multiplier twice as large as the base's (the table), so its ratio of $1.5$ price points is **fewer** contracts than the ratio:
# $n = r\,M_{\text{base}}/M_i$, the last column. The two legs that share the base's multiplier keep their ratios. One synthetic contract is therefore one US5 sold, a fraction of a US2 bought and a fraction of a
# US10 bought; real orders are whole contracts, and the recipe's positions are fractional (they are sizes in synthetic contracts, as in 08.1).
#
# ### The triplet's price and its history
#
# The sum is built as in 08.1: ratio times back-adjusted price, summed with `skipna=False`, rows with a missing leg dropped. We count the dates lost and compare with the **pair** US5 against US10 alone.

# %%
adjusted = pd.concat({c: prices[c]["adjusted"] for c in CODES}, axis=1, sort=True)
weights = pd.Series(RATIOS)
by_hand = (adjusted * weights).sum(axis=1, skipna=False).dropna()
pair = adjusted[["US5", "US10"]].dropna()
youngest = max(adjusted[c].first_valid_index() for c in CODES)
any_leg = adjusted.notna().any(axis=1)
oldest_end = min(adjusted[c].last_valid_index() for c in CODES)
lost_rows = adjusted[any_leg & ~adjusted.notna().all(axis=1)]
history = pd.Series(
    {
        "rows with a price on at least one leg": int(any_leg.sum()),
        "rows with a price on every leg (triplet dates)": len(by_hand),
        "lost: before the youngest leg starts": int((lost_rows.index < youngest).sum()),
        "lost: after the first leg ends": int((lost_rows.index > oldest_end).sum()),
        "lost: inside the common period, a leg missing on a day": int(((lost_rows.index >= youngest) & (lost_rows.index <= oldest_end)).sum()),
        "dates of the pair US5 and US10 alone": len(pair),
        "dates the third leg (US2) costs": len(pair) - len(by_hand),
    }
)
print("the youngest leg is", adjusted.apply(lambda s: s.first_valid_index()).idxmax(), "and it starts on", youngest.date())
print("first leg to end does so on", oldest_end.date())
tables_common = prices[CODES[0]].index
for c in CODES[1:]:
    tables_common = tables_common.intersection(prices[c].index)
print("dates present in all three legs' tables:", len(tables_common), "| of which every leg has a finite adjusted price:", int(adjusted.loc[tables_common].notna().all(axis=1).sum()))
history

# %% [markdown]
# The count of dates present in all three tables is slightly larger than the triplet's dates: on a few dates every table has a row but one leg's adjusted price is missing, and such a date has no triplet price (NOTE-028 counts the dates present in every table).
#
# The youngest leg (US2) decides when the triplet starts, and most lost dates are the years before that. The last row says what adding the third leg to the pair of 08.1 costs in history: the triplet cannot be
# tested before the year its youngest leg exists, so the recipe's sample is shorter and holds a different stretch of bond history than recipe 28's.
#
# ### How quiet is the triplet, and what does it move with?
#
# We take the daily change (in price points) of each leg and of the triplet over the triplet's dates, and compute the correlation of the triplet with each leg. We also compute the
# standard deviation of each leg's **weighted** change, ratio times change, to see how much of each leg's movement cancels in the sum.

# %%
changes = adjusted.loc[by_hand.index].diff()
changes["triplet"] = by_hand.diff()
changes = changes.dropna()
weighted_changes = changes[CODES] * weights
table = pd.DataFrame(
    {
        "std of daily change": changes.std(),
        "correlation of the triplet with it": changes.corr()["triplet"],
        "std of ratio x change": pd.concat([weighted_changes.std(), pd.Series({"triplet": changes["triplet"].std()})]),
    }
)
print("daily changes used:", len(changes))
table

# %%
fig, axes = plt.subplots(2, 1, sharex=True, figsize=(9, 6), gridspec_kw={"height_ratios": [2, 2]})
adjusted.loc[by_hand.index].plot(ax=axes[0])
axes[0].set_ylabel("back-adjusted price")
axes[0].set_title("The three legs, and the triplet built from them")
by_hand.plot(ax=axes[1], color="C3", label="triplet: -1 x US5 + 1.5 x US2 + 0.25 x US10")
axes[1].set_ylabel("synthetic price")
axes[1].legend()
plt.show()

# %% [markdown]
# **Read the table.** The triplet's daily changes are far smaller than any leg's, and the weighted change of each leg is larger than the triplet's:
# the three weighted moves partly cancel. The triplet is correlated **negatively** with US5 (the body, which it is short) and with US10, and hardly at all with US2. The correlations follow from the signs and sizes of the
# ratios and from how closely the three legs move together; they tell you nothing about whether the triplet earns money. They do tell you what the position will look like: a small price volatility means a large
# number of synthetic contracts at the risk target.
#
# ### Library way: the same thing, asserted
#
# `synthetic_prices` and `prepare_inputs` give the same series as the by-hand sum; we assert it.

# %%
lib = synthetic_prices({c: prices[c]["adjusted"] for c in CODES}, {c: prices[c]["current"] for c in CODES}, PAIRS, code=CODE)
inputs29 = prepare_inputs(config29, repo)[CODE]
assert_series_equal(by_hand, lib["adjusted"], check_names=False, check_freq=False)
assert_series_equal(lib["adjusted"], inputs29.adjusted, check_names=False, check_freq=False)
print("by-hand triplet price = synthetic_prices = the engine's input: asserted | multiplier", inputs29.multiplier, "| instrument:", inputs29.instrument.description)

# %% [markdown]
# ## The maths, explained
#
# Nothing new beyond 08.1, with $k=3$:
#
# - **Price** $P^{\text{syn}}_t=\sum_{i=1}^{3} r_i P^{(i)}_t$; **contracts** $n_i = r_i M_{\text{base}}/M_i$.
# - **Variance of the triplet's change.** With $\Delta_i$ the daily price change of leg $i$:
#   $\operatorname{Var}\big(\sum_i r_i\Delta_i\big)=\sum_i\sum_j r_i r_j\operatorname{Cov}(\Delta_i,\Delta_j)$. Each $r_i r_j\operatorname{Cov}$ is one cell of a matrix. The off-diagonal terms are the reason the legs' moves cancel: a
#   negative $r_i r_j$ times a positive covariance is a negative cell. For a trader this is the whole point of a hedge, and also the weak point: the cancellation depends on the covariances **staying** as they were.
# - **Changing one ratio** changes the variance through its own row and column of that matrix. The triplet's volatility is then a smooth function of the ratio, with a minimum somewhere; the experiment below shows that the
#   strategy's **result** is a much less smooth function of it.
#
# **A position.** As in 08.1, $\bar N_t=K\tau\,\text{IDM}\,w/(M_{\text{base}}\,\text{FX}\,\sigma^{\text{syn}}_t)$ synthetic contracts (price-difference volatility), and leg $i$ holds $n_i\bar N_t$ contracts.

# %% [markdown]
# ## Build it yourself
#
# Three exercises.

# %% [markdown]
# ### Exercise 1: build a different triplet
#
# Build, **by hand** (no library function), a triplet from the repository's back-adjusted prices with US5 as the base and the ratios $-1$ (US5), $2$ (US2) and $0.5$ (US10). Set:
#
# - `n_dates`: the number of dates on which it has a price;
# - `price_on_day`: its price on 2015-06-30.

# %%
EX1_RATIOS = {"US5": -1.0, "US2": 2.0, "US10": 0.5}
n_dates = None  # TODO: dates with a price
price_on_day = None  # TODO: price on 2015-06-30

# %%
_lib1 = synthetic_prices(
    {c: prices[c]["adjusted"] for c in EX1_RATIOS},
    {c: prices[c]["current"] for c in EX1_RATIOS},
    list(EX1_RATIOS.items()),
    code="exercise",
)["adjusted"]
_checks.check_close(n_dates, len(_lib1), "n_dates")
_checks.check_close(price_on_day, _lib1.loc["2015-06-30"], "price_on_day")

# %% [markdown]
# ### Exercise 2: the ratio of US10 and the triplet's volatility
#
# Keep $-1$ for US5 and $1.5$ for US2 and let the ratio of US10 take the values $0, 0.05, 0.10,\dots,1.00$. For each, compute the standard deviation of the triplet's daily change over the triplet's dates (the `changes` table above).
# Set:
#
# - `best_ratio`: the ratio on that grid with the **lowest** standard deviation;
# - `lowest_std`: that standard deviation.
#
# (A ratio of zero is not a valid synthetic in the package, but by hand it is just the pair.)

# %%
ratio_grid = np.round(np.arange(0.0, 1.0001, 0.05), 2)
best_ratio = None  # TODO: the grid ratio with the lowest std
lowest_std = None  # TODO: that std

# %%
# an independent route: the least-squares slope of -(rest of the triplet) on US10's change is the ratio that minimises the variance
_rest = -changes["US5"] + 1.5 * changes["US2"]
_r_star = float(np.polyfit(changes["US10"], -_rest, 1)[0])
_nearest = float(np.round(_r_star / 0.05) * 0.05)
_checks.check_true(None if best_ratio is None else abs(best_ratio - _nearest) < 1e-9, "best_ratio", "compute the daily-change std for each ratio and look for the minimum")
_checks.check_close(lowest_std, (_rest + _nearest * changes["US10"]).std(), "lowest_std")

# %% [markdown]
# ### Exercise 3: contracts per leg at the average position
#
# On 2010-03-04 the triplet's blended volatility (annualised, in price points) and the FX rate are given below. Capital, risk target, IDM and weight come from the config. Set:
#
# - `average_synthetic`: the average position in synthetic contracts;
# - `us2_contracts`: the number of US2 contracts that position holds.

# %%
STAMP = pd.Timestamp("2010-03-04")
vol_on_day = float(inputs29.vol.values.loc[STAMP])
fx_on_day = float(inputs29.fx.loc[STAMP])
print("annualised price-difference vol:", round(vol_on_day, 4), "| FX:", fx_on_day, "| multiplier of the synthetic:", inputs29.multiplier)
print("capital", config29.capital, "| risk target", config29.risk_target, "| IDM", config29.idm, "| weight", config29.instruments[CODE].weight)
average_synthetic = None  # TODO: contracts of the synthetic
us2_contracts = None  # TODO: contracts of US2

# %%
_n_us2 = RATIOS["US2"] * M_BASE / catalogue.get("US2").multiplier
_checks.check_close(average_synthetic, inputs29.average_position.loc[STAMP], "average_synthetic")
_checks.check_close(us2_contracts, inputs29.average_position.loc[STAMP] * _n_us2, "us2_contracts")

# %% [markdown]
# ## The library way: recipe 29
#
# The recipe runs the pipeline of 04.2 on the triplet: carry spans 5, 20, 60, 120, EWMAC 16/32/64, equal weights, combined FDM, buffering 0.1, costs of 30 per synthetic contract, capital 2 000 000, risk target 0.10,
# volatility on price differences (the config printout above has all of it).

# %%
t0 = time.perf_counter()
result = run_recipe("29")
elapsed = time.perf_counter() - t0
bt = result.backtest
assert bt is not None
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


sr = describe_run(net)["Sharpe ratio"]
se = float(np.sqrt((1 + 0.5 * sr**2) / years))
# approximate standard error of an annualised Sharpe ratio: sqrt((1 + SR^2 / 2) / years), explained in the text below
print(f"run time {elapsed:.2f} s | return days {len(net)} ({years:.1f} years) from {net.index[0].date()} to {net.index[-1].date()}")
print(pd.Series(describe_run(net)).round(3).to_string())
print(f"approximate standard error of the Sharpe ratio: {se:.3f} | Sharpe ratio divided by it: {sr / se:.2f}")
print(f"risk target {config29.risk_target} | mean |forecast| {forecast.abs().mean():.2f} | days the buffered position changes: {trade_days}")
legs_held = pd.DataFrame(
    {c: position.abs() * abs(RATIOS[c] * M_BASE / catalogue.get(c).multiplier) for c in CODES}
).loc[net.index]
print("mean and largest |contracts| held in each leg:")
print(pd.DataFrame({"mean": legs_held.mean(), "largest": legs_held.max()}).round(1).to_string())

# %% [markdown]
# **The approximate standard error** printed above is $\sqrt{(1+\tfrac12\,\mathrm{SR}^2)/y}$ with $\mathrm{SR}$ the annualised Sharpe ratio and $y$ the years in the sample (08.1 and 06.1 use it): a rough measure of how far
# a Sharpe ratio can wander by luck alone, assuming independent, not very skewed daily returns, which these are not, so it **understates** the noise.
#
# **Read the printout.** The Sharpe ratio is positive and small, and it is **not** far from zero measured in its own standard errors (the last two lines of the first block); the realised volatility is a little above
# the target, and the mean absolute forecast is near the scaling aim. The legs table shows what holding the triplet means: contracts of each leg in the dozens or hundreds, **at a cost of 30 per synthetic contract**
# that the config states and the script does not explain. One instrument, one history: this is a description of what the rules did here, not a finding.

# %%
gross = run_backtest(config29.with_updates(costs_enabled=False), repo).instrument_returns[CODE].dropna()
cost_table = pd.DataFrame({"net (recipe 29)": describe_run(net), "gross (costs off)": describe_run(gross)}).T
print("annual cost drag (gross minus net mean):", round(float((gross - net).mean() * BUSINESS_DAYS_IN_YEAR), 4), "| contracts traded:", float(position.diff().abs().sum()))
cost_table.round(3)

# %% [markdown]
# **Costs.** The gross and net rows (the config's costs switched off with `config.with_updates(costs_enabled=False)`, keeping `vol.use_perc_returns: false` which a synthetic requires) show how much of the
# result the costs take; the annual drag is printed above. Compared with recipe 28 in 08.1, the cost drag is larger here, but three things differ at once: the config's cost per contract (30 here, 19.75 in 08.1), the sample (this one starts later) and the size of the
# positions. The next cell compares the money cost per contract traded, which removes the position size (it is below the config figure in both columns; the cell after it shows why: the config's cost is deflated by volatility back through history, NOTE-001 and 06.3, and the trade-weighted average of that deflated cost equals the money cost per contract traded, asserted for both recipes). One plausible reason for the larger drag is the larger positions (the triplet is quieter); that is not isolated here.

# %%
gross28 = run_backtest(load_config(CONFIG_DIR / "ch28_relative_value_bonds.yaml").with_updates(costs_enabled=False), repo).instrument_returns["US10_US5"].dropna()
net28_bt = run_recipe("28").backtest
assert net28_bt is not None
net28 = net28_bt.instrument_returns["US10_US5"].dropna()
traded28 = float(net28_bt.traded_positions["US10_US5"].ffill().fillna(0.0).diff().abs().sum())
traded29 = float(position.diff().abs().sum())
per_contract = pd.DataFrame(
    {
        "recipe 28": {"config cost per contract": 19.75, "annual cost drag": float((gross28 - net28).mean() * BUSINESS_DAYS_IN_YEAR), "contracts traded": traded28, "cost taken from capital per contract traded": float((gross28 - net28).sum() * config29.capital / traded28), "first return day": net28.index[0].date()},
        "recipe 29": {"config cost per contract": 30.0, "annual cost drag": float((gross - net).mean() * BUSINESS_DAYS_IN_YEAR), "contracts traded": traded29, "cost taken from capital per contract traded": float((gross - net).sum() * config29.capital / traded29), "first return day": net.index[0].date()},
    }
)
per_contract

# %%
# Check the claim in the text: the money cost per contract traded is the config's cost scaled by volatility (NOTE-001), averaged over the trades.
inputs28 = prepare_inputs(load_config(CONFIG_DIR / "ch28_relative_value_bonds.yaml"), repo)["US10_US5"]
checks = {}
for name, inp, traded_series in [
    ("recipe 28", inputs28, net28_bt.traded_positions["US10_US5"]),
    ("recipe 29", inputs29, position),
]:
    trades = traded_series.ffill().fillna(0.0).diff().abs().dropna()
    unit_cost = deflated_cost_per_contract(inp.vol, inp.cost_per_contract).reindex(trades.index).ffill()
    checks[name] = {
        "config cost per contract": inp.cost_per_contract,
        "trade-weighted vol-deflated unit cost": float((trades * unit_cost).sum() / trades.sum()),
        "cost taken from capital per contract traded (table above)": float(per_contract.loc["cost taken from capital per contract traded", name]),
    }
check_table = pd.DataFrame(checks).T
np.testing.assert_allclose(check_table.iloc[:, 1], check_table.iloc[:, 2], rtol=1e-6)
check_table

# %%
fig, ax = plt.subplots()
net.cumsum().plot(ax=ax, label="net")
gross.cumsum().plot(ax=ax, label="gross")
ax.axhline(0, color="black", linewidth=0.6)
ax.set_ylabel("cumulative sum of daily returns (fixed capital)")
ax.set_title("Recipe 29: -1 x US5 + 1.5 x US2 + 0.25 x US10")
ax.legend()
plt.show()

# %% [markdown]
# ## Experiment
#
# ### How much does one ratio matter?
#
# **This is an experiment, not a recommendation.** The original's ratio for US10 is $0.25$ and the script does not say where it came from. We change **only that ratio**, over a fixed grid
# (round numbers around $0.25$), run the recipe's own config with `config.with_updates(synthetic=...)` for each, and look at the standard deviation of the triplet's price change, the average position, and the Sharpe ratio.
# Because the position is sized from the triplet's volatility, a ratio that makes the price quieter does not make the strategy less risky: the risk target holds, and the position is larger.

# %%
grid = [0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50]
rows = {}
for r10 in grid:
    components = [{"code": "US5", "ratio": -1.0}, {"code": "US2", "ratio": 1.5}, {"code": "US10", "ratio": r10}]
    variant = config29.with_updates(synthetic={CODE: {"components": components}})
    run = run_backtest(variant, repo)
    ret = run.instrument_returns[CODE].dropna()
    ret_gross = run_backtest(variant.with_updates(costs_enabled=False), repo).instrument_returns[CODE].dropna()
    price_change = (-adjusted["US5"] + 1.5 * adjusted["US2"] + r10 * adjusted["US10"]).dropna().diff()
    sr_r = calculate_stats(ret)["sharpe_ratio"]
    rows[r10] = {
        "std of daily price change": float(price_change.std()),
        "mean average position": float(run.average_positions[CODE].mean()),
        "realised ann. std": float(ret.std() * np.sqrt(BUSINESS_DAYS_IN_YEAR)),
        "Sharpe ratio": sr_r,
        "Sharpe ratio, gross": calculate_stats(ret_gross)["sharpe_ratio"],
        "annual cost drag": float((ret_gross - ret).mean() * BUSINESS_DAYS_IN_YEAR),
        "approx. standard error": float(np.sqrt((1 + 0.5 * sr_r**2) / (len(ret) / BUSINESS_DAYS_IN_YEAR))),
    }
sensitivity = pd.DataFrame(rows).T
sensitivity.index.name = "US10 ratio"
spread_of_sr = float(sensitivity["Sharpe ratio"].max() - sensitivity["Sharpe ratio"].min())
print(f"range of the Sharpe ratio over the grid: {spread_of_sr:.3f} | the original's ratio gives {sensitivity.loc[0.25, 'Sharpe ratio']:.3f}")
sensitivity.round(3)

# %%
fig, axes = plt.subplots(1, 2, figsize=(11, 4))
sensitivity["std of daily price change"].plot(ax=axes[0], marker="o")
axes[0].set_title("Triplet price volatility")
axes[0].set_ylabel("std of daily change (points)")
axes[1].errorbar(sensitivity.index, sensitivity["Sharpe ratio"], yerr=sensitivity["approx. standard error"], marker="o", capsize=3)
axes[1].axhline(0, color="black", linewidth=0.6)
axes[1].set_title("Sharpe ratio, with approximate standard error")
for ax in axes:
    ax.set_xlabel("ratio of US10")
plt.show()

# %% [markdown]
# **What is measured.** The triplet's price volatility is a U-shaped function of the US10 ratio (left panel and the first column): it falls and then rises. The mean average position moves the opposite way, because the
# position is sized from that volatility. The net Sharpe ratio also traces a U-shape across the grid, with its lowest values where the price volatility is lowest. The gross column and the cost-drag column
# (printed beside it) show how much of that is cost: compare them before reading anything into the net column. The range of the net Sharpe ratio over the grid is printed above, and is
# no larger than about one approximate standard error (the vertical bars). The original's ratio is neither the best nor the worst on this grid. (The grid has steps of different sizes; it is not an even sweep.)
#
# **A plausible reading, not tested.** Where the triplet is quietest the strategy holds the most contracts, trades more contracts for the same forecast changes, and pays more cost; the cost-drag column
# is consistent with that, but the experiment changes the ratio and the position size together, so it cannot separate the two.
#
# **What it does not show.** It does not show that any ratio is better: with one history and standard errors this large, differences like these are what noise can do. It also does not show how the author chose
# the ratio. If you picked the best-looking ratio from a table like this and tested it on the same data, you would be measuring your own selection, not the strategy. A better test needs data the choice never
# saw, and this repository has none beyond what the recipe already uses.

# %% [markdown]
# ## Pitfalls
#
# - **Contracts are not ratios** unless the multipliers match the base's (NOTE-027). The table above shows the leg where they do not.
# - **A new leg is a shorter history** (NOTE-028): compare recipes only on days both have.
# - **A quiet price means a large position.** Size is inversely proportional to the price-difference volatility; check the number of contracts before you trust a result.
# - **A hedge is only as good as its covariances.** The cancellation in a butterfly is measured on a history; it can change.
# - **Do not tune a ratio on the sample you test on.** The experiment shows how a result moves with the choice; it is not a way to pick one.
# - **Costs are stated, not derived.** The config's cost per synthetic contract is the original's literal; the real cost of trading three legs is the sum of three sets of costs.
# - **Not financial advice.** Nothing here suggests that any of these versions works; paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - A **triplet** is a synthetic instrument with three **components**; with the middle maturity on one side it is a **butterfly** (body and wings).
# - The **contracts per leg** are $r_i M_{\text{base}}/M_i$ (NOTE-027); for US2 that is a fraction of the ratio because its multiplier is larger.
# - Adding a younger leg shortens the **common dates** (NOTE-028); the triplet starts with its youngest leg.
# - The triplet's price moves far less than any leg's, so its **price-difference volatility** is small and its positions are large.
# - Recipe 29's Sharpe ratio is positive and small, and not clearly different from zero measured in its own standard error; gross is above net by the cost drag.
# - Changing one ratio moves the price volatility, the position size, the costs and the Sharpe ratio together, by about the size of the Sharpe ratio's own noise: **do not tune a ratio on the data you test on**.
#
# ## Glossary terms
#
# - **Triplet**, **Butterfly (body and wings)** (new terms).
# - **Synthetic instrument (relative-value instrument)**, **Contracts per leg**, **Base (of a synthetic)**, **Common dates**, **Price-difference volatility**, **Fixed capital**, **Cost drag** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 29.
# - Previous: [08.1](08_1_cross_instrument_spreads.ipynb), *Cross-instrument spreads*.
# - Next: [08.3](08_3_calendar_spreads_vix.ipynb), *Calendar spreads (VIX), and the Part VIII wrap-up*.
