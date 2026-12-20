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
# # 06.2 Dynamic optimisation
#
# ## Where this comes from
#
# 06.1 showed that rounding each position on its own removes instruments and distorts the
# risk of the others. Chapter 25 does something different: it treats the whole portfolio at once
# and asks, every day, *which whole-contract portfolio is closest to the portfolio we would hold
# if contracts were divisible?* "Closest" is measured by a **tracking error** computed from the
# covariance matrix of the instruments, and the search is a simple **greedy** one.
#
# | | |
# |---|---|
# | AFTS chapter | 25 (dynamic optimisation) |
# | Original files | `legacy/afts_original/chapter25.py` (`dynamically_optimise_positions`, `greedy_algo_across_integer_values`, `evaluate_tracking_error_for_weights`), `chapter25objects_and_functions.py`, `correlation_estimate.py` |
# | `afts3` modules | `afts3.trading.optimisation` (`OptimisationInputs`, `tracking_error`, `greedy_weights`, `optimise_positions`, `optimise_position_path`), `afts3.timeseries.values_before`, `afts3.portfolio.correlation` (`covariance_matrices`, `common_index`), `afts3.risk.sizing.weight_per_contract`, `afts3.backtest.engine` (`dynamic_optimisation`) |
# | Recipe id | `25` (`examples/configs/ch25_dynamic_optimisation.yaml`) |
# | Bug-log entries | [BUG-023](../docs/bug-log.md), [BUG-024](../docs/bug-log.md) (silent failures, both fixed), [BUG-013](../docs/bug-log.md) (set ordering), [BUG-025](../docs/bug-log.md) (a gap liquidates an instrument), [NOTE-013](../docs/bug-log.md) (one-day lag), [NOTE-014](../docs/bug-log.md) (trades on closed markets), [NOTE-019](../docs/bug-log.md) (input checks) |
#
# What the original does, read from the code: on every date of the *common index* (the union of
# all instruments' calendars from 2000-01-01) it reads each input as the last row **before** that
# date, drops instruments without data, converts the wanted positions to weights, and runs the
# greedy search starting from zero weights. Its own comments number the steps (`## step 1` ...
# `## step 7`). The optimised positions are then run through the same P&L and cost code as every
# other recipe. This notebook builds the idea on a two-asset toy, then runs it on the real data.

# %% [markdown]
# ## Why this matters
#
# 1. **It is the book's answer to small accounts.** If you trade with a few tens of thousands,
#    this is the book's method for that situation, so it is worth understanding what it does and
#    where it can quietly go wrong.
# 2. **The toy shows an effect that rounding cannot produce:** holding an instrument whose wanted
#    position rounds to zero, because it makes up for another instrument's missing size.
# 3. **Two bugs in the original did nothing visible.** No error, no warning, just all positions
#    at zero. They are lessons about silent failure, whatever code you write.

# %% [markdown]
# ## Learning objectives
#
# - Explain a **weight**, a **covariance matrix** and a **tracking error** in plain English, and
#   compute a tracking error by hand.
# - Run the greedy search step by step on a two-asset toy and compare it with brute force.
# - Explain the **substitute effect**.
# - Reproduce one day of recipe 25 with `optimise_positions`, and measure how the greedy search
#   compares with rounding on many days, without calling it better.
# - Explain the one-day lag (NOTE-013), trades on closed markets (NOTE-014) and the two silent
#   failures (BUG-023, BUG-024).
#
# ## Prerequisites
#
# - 06.1 (why integers hurt), 02.2 (covariance and correlation), 03.5 (tracking error of one
#   position), 01.1 (Sharpe ratio, volatility).

# %% [markdown]
# ## Intuition first
#
# ### Two similar markets, one contract each is too much
#
# Imagine two markets that move together (correlation 0.8). Asset A: you want 1.4 contracts
# and one contract is 20% of capital. Asset B: you want 0.4 contracts and one contract is 30% of
# capital. Their annual volatilities are 16% and 10%. Naive rounding gives A one contract and B
# none. But A is short of 0.4 contracts, and B, which moves with A, could make up for part of
# it. Holding one B is *more* than you wanted of B, yet the portfolio as a whole may follow
# the ideal portfolio more closely. We measure "follows more closely" below. First the inputs:

# %%
import itertools

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.returns import aggregate_returns
from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import compute_returns, prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import common_index, covariance_matrices
from afts3.risk.sizing import weight_per_contract
from afts3.timeseries import align_to_index, values_before
from afts3.trading.costs import historic_costs
from afts3.trading.optimisation import (
    OptimisationInputs,
    greedy_weights,
    optimise_positions,
    tracking_error,
)


def make_toy(optimal_contracts, per_contract, vols, corr) -> OptimisationInputs:
    """Two-asset inputs: weights are contracts times weight per contract."""
    contracts = np.array(optimal_contracts, dtype=float)
    per_contract = np.array(per_contract, dtype=float)
    vols = np.array(vols, dtype=float)
    covariance = np.outer(vols, vols) * np.array([[1.0, corr], [corr, 1.0]])
    return OptimisationInputs(
        optimal_weights=contracts * per_contract,
        previous_weights=np.zeros(2),
        weight_per_contract=per_contract,
        direction=np.sign(contracts),
        cost_per_weight=np.zeros(2),
        covariance=covariance,
    )


toy = make_toy((1.4, 0.4), (0.20, 0.30), (0.16, 0.10), 0.8)
print("optimal weights (A, B):", toy.optimal_weights)
print("covariance matrix:\n", pd.DataFrame(toy.covariance, index=["A", "B"], columns=["A", "B"]))

# %% [markdown]
# ## The maths, explained
#
# ### Weights
#
# A position in contracts $n_i$ becomes a **weight** $w_i = n_i m_i$, with $m_i$ the weight per
# contract of 06.1 (the share of capital one contract is worth). Weights put instruments with very
# different contract sizes on one scale. $w^*$ is the vector of **optimal weights** (the unrounded
# positions of the strategy, as weights) and $w$ the weights of a whole-contract portfolio.
#
# ### The covariance matrix
#
# $\Sigma$ holds the variances and covariances of the instruments' returns, in annualised
# fractions (02.2): the diagonal entry for instrument $i$ is its annual volatility squared; an
# off-diagonal entry is $\rho_{ij}\sigma_i\sigma_j$. Here it is built from the toy's vols and
# correlation.
#
# ### Tracking error
#
# $$ g = w - w^*, \qquad \text{TE} = \sqrt{g^\top \Sigma\, g} $$
#
# - $g$ is the **gap** between the portfolio you can hold and the one you want, per instrument,
#   in weights (shares of capital).
# - $g^\top\Sigma g$ is the variance of the return of the *gap portfolio*: what you would earn
#   or lose each year from being different from the ideal. Its square root is the **tracking
#   error**: the typical annual size, as a share of capital, of the return difference.
#   0.01 means one percent of capital per year.
# - For two assets, $\text{TE}^2 = \sigma_A^2 g_A^2 + \sigma_B^2 g_B^2 + 2\rho\sigma_A\sigma_B g_A
#   g_B$. The last term is the point. If both gaps have the same sign and the assets move together,
#   it adds to the error. If the gaps have opposite signs (short of A, a surplus of B), it
#   *subtracts*: that is the **substitute effect**.
#
# ### The greedy search
#
# 1. Start with zero weights.
# 2. Try adding one contract (in the direction of the optimal position: long if you want long,
#    short if short) to each instrument in turn.
# 3. Keep the single step that lowers the tracking error the most. If none lowers it, stop.
# 4. Repeat from 2.
#
# The library's `greedy_weights` buys the same contracts, but it keeps running sums and updates them
# after each purchase instead of computing every tracking error again. The instruments keep the
# configuration's order and the first one wins ties, which is what BUG-013's fix (the original's
# order depended on a hash) gives. With a `cost_multiplier` the quantity being lowered also
# includes a cost penalty; that is 06.3.
#
# Why not search every combination? With many instruments the number of combinations explodes,
# and this must run every day. The price of the shortcut: greedy is **not guaranteed** to find the
# best whole-contract portfolio. We test that on a toy below.

# %%
GRID_MAX = 5


def te_of(contracts, inputs: OptimisationInputs) -> float:
    """Tracking error of whole contracts (in the direction of the optimum)."""
    weights = np.asarray(contracts) * inputs.weight_per_contract * inputs.direction
    return tracking_error(weights, inputs.optimal_weights, inputs.covariance)


def greedy_trace(inputs: OptimisationInputs):
    """The greedy search in contracts, printing every round (teaching code)."""
    contracts = np.zeros(len(inputs.direction))
    best = te_of(contracts, inputs)
    print(f"start {contracts.astype(int).tolist()}  TE {best:.5f}")
    while True:
        candidates = []
        for i in range(len(contracts)):
            trial = contracts.copy()
            trial[i] += 1
            candidates.append((te_of(trial, inputs), i, trial))
        for value, i, trial in candidates:
            print(
                f"   try +1 contract of asset {'AB'[i]}: "
                f"{trial.astype(int).tolist()}  TE {value:.5f}"
            )
        value, i, trial = min(candidates, key=lambda c: (c[0], c[1]))
        if value >= best:
            print("   no step lowers it: stop")
            return contracts
        contracts, best = trial, value
        print(f"keep asset {'AB'[i]}: {contracts.astype(int).tolist()}  TE {best:.5f}")


def brute_force(inputs: OptimisationInputs, top: int = GRID_MAX):
    """Best contracts over every combination 0..top (in the direction of the optimum)."""
    combos = itertools.product(range(top + 1), repeat=len(inputs.direction))
    return min(((te_of(c, inputs), c) for c in combos), key=lambda x: x[0])


traced = greedy_trace(toy)

# %% [markdown]
# Every round prints what each candidate step would give, and the step kept. In plain English: the
# first round adds a contract of the asset that brings the portfolio closest to the target; the
# second round compares a second contract of A with a first contract of B, and keeps whichever
# gives the lower tracking error; the search stops when neither candidate improves on the
# current portfolio.

# %%
rounded_toy = np.round(toy.optimal_weights / toy.weight_per_contract)
best_te, best_contracts = brute_force(toy)
library_toy = greedy_weights(toy) / (toy.weight_per_contract * toy.direction)
pd.DataFrame(
    {
        "contracts (A, B)": {
            "optimal (unrounded)": str(
                np.round(toy.optimal_weights / toy.weight_per_contract, 2).tolist()
            ),
            "naive rounding": str(rounded_toy.astype(int).tolist()),
            "greedy (our trace)": str(traced.astype(int).tolist()),
            "greedy (library)": str(np.round(library_toy).astype(int).tolist()),
            "brute force": str(list(best_contracts)),
        },
        "tracking error": {
            "optimal (unrounded)": 0.0,
            "naive rounding": te_of(rounded_toy, toy),
            "greedy (our trace)": te_of(traced, toy),
            "greedy (library)": te_of(np.round(library_toy), toy),
            "brute force": best_te,
        },
    }
)

# %% [markdown]
# The greedy result holds one contract of B although B's wanted position (0.4 contracts) rounds
# to zero, and its tracking error is lower than naive rounding's. Our trace and the library agree,
# and on this toy greedy found the same portfolio as brute force. The weights show the substitute
# effect:

# %%
weights = pd.DataFrame(
    {
        "optimal": toy.optimal_weights,
        "naive rounding": rounded_toy * toy.weight_per_contract,
        "greedy": traced * toy.weight_per_contract,
    },
    index=["A", "B"],
)
weights

# %% [markdown]
# Under greedy, A is below its optimal weight and B is above. The two gaps have opposite signs, so
# the correlation term of the formula subtracts. Naive rounding left A short *and* B at zero:
# two gaps of the same sign that add to each other. (This is one two-asset toy with a
# correlation of 0.8. It shows that the effect exists, not how often it matters.)

# %% [markdown]
# ## Build it yourself
#
# The next three exercises use a second toy, `toy2`. Greedy and brute force may or may not agree
# on it: finding out is part of the exercises.

# %%
toy2 = make_toy((2.9, 1.2), (0.16, 0.52), (0.24, 0.18), 0.9)
print("optimal weights (A, B):", toy2.optimal_weights)
print("weight per contract:", toy2.weight_per_contract)
print(pd.DataFrame(toy2.covariance, index=["A", "B"], columns=["A", "B"]))

# %% [markdown]
# ### Exercise 1: one tracking error
#
# Using the covariance matrix `toy2.covariance` and the optimal weights of `toy2`, set
# `te_hold_two_a` to the tracking error of holding two contracts of A and none of B, by the
# formula $\sqrt{g^\top \Sigma g}$ with $g = w - w^*$. Before running: is the gap in B positive or
# negative, and do the two gaps add or cancel in the cross term?

# %%
w_two_a = np.array([2 * toy2.weight_per_contract[0], 0.0])
te_hold_two_a = None  # TODO: sqrt(gap @ covariance @ gap) with gap = w_two_a - toy2.optimal_weights

# %%
_checks.check_close(
    te_hold_two_a, tracking_error(w_two_a, toy2.optimal_weights, toy2.covariance), "te_hold_two_a"
)

# %% [markdown]
# ### Exercise 2: one greedy step
#
# Starting from zero contracts, the first greedy round tries one contract of A and one of B. Set
# `first_step` to the asset kept (0 for A, 1 for B) and `first_step_te` to the tracking error after
# that step.

# %%
first_step = None  # TODO: 0 or 1, the asset whose extra contract gives the lower tracking error
first_step_te = None  # TODO: the tracking error after the first step

# %%
_candidates = [te_of(np.eye(2)[i], toy2) for i in range(2)]
_checks.check_close(first_step_te, min(_candidates), "first_step_te")
_checks.check_true(
    None if first_step is None else bool(_candidates[first_step] <= min(_candidates)),
    "first_step",
    "compare the two candidate tracking errors; the lower one wins",
)

# %% [markdown]
# ### Exercise 3: the greedy solution and brute force
#
# Write your own greedy loop for `toy2` (as in `greedy_trace`, without the printing) and set
# `greedy_contracts` to the contracts it ends with and `greedy_te` to its tracking error. Then try
# every combination of 0 to `GRID_MAX` contracts of each asset (in the direction of the optimum) and
# set `brute_contracts` and `brute_te` to the best one, and `te_ratio` to `greedy_te / brute_te`.
# Before running: do you expect the ratio to be 1?

# %%
greedy_contracts = None  # TODO: contracts (a list [a, b]) at the end of your greedy loop
greedy_te = None  # TODO: tracking error of greedy_contracts
brute_contracts = None  # TODO: best [a, b] over the grid
brute_te = None  # TODO: its tracking error
te_ratio = None  # TODO: greedy_te / brute_te

# %%
_library = np.round(greedy_weights(toy2) / (toy2.weight_per_contract * toy2.direction))
_grid = {k: te_of(k, toy2) for k in itertools.product(range(GRID_MAX + 1), repeat=2)}
_best = min(_grid, key=_grid.get)
_checks.check_close(
    None if greedy_contracts is None else list(greedy_contracts), _library, "greedy_contracts"
)
_checks.check_close(greedy_te, te_of(_library, toy2), "greedy_te")
_checks.check_close(
    None if brute_contracts is None else list(brute_contracts), list(_best), "brute_contracts"
)
_checks.check_close(brute_te, _grid[_best], "brute_te")
_checks.check_close(te_ratio, te_of(_library, toy2) / _grid[_best], "te_ratio")

# %% [markdown]
# ## The library way
#
# ### Real covariances
#
# On real data the covariance matrix comes from `afts3.portfolio.correlation`: weekly returns,
# exponentially weighted correlations shrunk halfway towards zero, and each instrument's
# annualised volatility from before the date (02.2). `covariance_matrices` gives one matrix per
# week from 2000; `most_recent_before(date)` picks the one fitted before a date. We load recipe
# 25's four instruments:

# %%
repo = ParquetRepository()
config = load_config(CONFIG_DIR / "ch25_dynamic_optimisation.yaml")
CODES = list(config.instruments)
inputs = prepare_inputs(config, repo)
covariances = covariance_matrices(
    {c: i.adjusted for c, i in inputs.items()},
    {c: i.current for c, i in inputs.items()},
    {c: i.vol for c, i in inputs.items()},
)
print(
    "weekly matrices:",
    len(covariances.matrices),
    "| first fit date:",
    covariances.fit_dates[0].date(),
)
DAY = pd.Timestamp("2019-06-14")
matrix = covariances.most_recent_before(DAY)
vols = pd.Series(np.sqrt(np.diag(matrix)), index=CODES)
print("annual vols implied by the matrix:\n", vols.round(3))
corr = matrix / np.outer(vols, vols)
corr.round(2)

# %% [markdown]
# ### The one-day lag (NOTE-013)
#
# The optimiser reads each input as the last value **strictly before** the date. The helper is
# `values_before`. A toy shows its rule, including that it keeps NaN rows as stored:

# %%
series = pd.Series(
    [10.0, 11.0, np.nan, 13.0],
    index=pd.to_datetime(["2020-01-01", "2020-01-02", "2020-01-03", "2020-01-06"]),
)
asked = pd.DatetimeIndex(
    ["2020-01-01", "2020-01-02", "2020-01-03", "2020-01-04", "2020-01-06", "2020-01-07"]
)
pd.DataFrame({"value known before the date": values_before(series, asked)})

# %% [markdown]
# The date 2020-01-02 gets the value of 2020-01-01; the date 2020-01-04 (no row) gets the NaN of
# 2020-01-03, because that is the last row before it, as stored. So the position labelled day $t$
# uses only data before $t$ (no look-ahead). Then the P&L function earns a position from the *next*
# day (`position.shift(1)`), so a decision waits one day longer than in other recipes. This
# is the NOTE-013 lag. The NaN case is BUG-025: an interior gap in a price made the original
# treat the instrument as having no data, set it to zero for a day and buy it back. The engine
# now passes each series without its NaNs, so a gap holds the last known value:

# %%
pd.DataFrame(
    {"value known before the date (NaN rows dropped)": values_before(series.dropna(), asked)}
)

# %% [markdown]
# ### One day of recipe 25, rebuilt
#
# Recipe 25 (about 3 seconds) gives the engine's optimised positions. We rebuild `DAY` by calling
# `optimise_positions` ourselves with inputs read strictly before `DAY`, and the previous day's
# positions, and compare.

# %%
recipe = run_recipe("25")
backtest = recipe.backtest
held = backtest.traded_positions
optimal = {c: backtest.positions[c].dropna() for c in CODES}


def inputs_on(date: pd.Timestamp) -> dict:
    """Everything optimise_positions needs for one date (last values before it)."""

    def before(series: pd.Series) -> float:
        return float(values_before(series.dropna(), pd.DatetimeIndex([date])).iloc[0])

    return dict(
        optimal=pd.Series({c: before(optimal[c]) for c in CODES}),
        price=pd.Series({c: before(inputs[c].current) for c in CODES}),
        fx=pd.Series({c: before(inputs[c].fx) for c in CODES}),
        multiplier=pd.Series({c: float(inputs[c].multiplier) for c in CODES}),
        unit_cost=pd.Series(0.0, index=CODES),
        covariance=covariances.most_recent_before(date),
    )


day_inputs = inputs_on(DAY)
previous = held.shift(1).loc[DAY]
rebuilt = optimise_positions(**day_inputs, previous=previous, capital=config.capital)
pd.DataFrame(
    {
        "wanted (before DAY)": day_inputs["optimal"],
        "naive rounding": day_inputs["optimal"].round(),
        "optimise_positions": rebuilt,
        "engine (recipe 25)": held.loc[DAY],
    }
)

# %% [markdown]
# The rebuilt positions match the engine's (the next cell checks it for the whole table). The
# plain optimiser has no memory: with `cost_multiplier` 0 yesterday's positions are not used, so
# the answer does not change if we pretend we held something else.

# %%
print(
    "rebuilt equals engine on DAY:",
    bool(np.array_equal(rebuilt.to_numpy(), held.loc[DAY].to_numpy())),
)
other = optimise_positions(
    **day_inputs, previous=pd.Series(7.0, index=CODES), capital=config.capital
)
print(
    "same answer from a different previous position:",
    bool(np.array_equal(other.to_numpy(), rebuilt.to_numpy())),
)

# %% [markdown]
# ### Greedy against rounding, on many days
#
# The greedy search comes with no guarantee of beating rounding. We can measure it on this data.
# On every fifth date from the first one where all four covariances exist, take the same wanted
# positions and the same covariance matrix, and compare the tracking error of naive rounding with
# the optimiser's (starting from zero, no costs):

# %%
full = [d for d, m in zip(covariances.fit_dates, covariances.matrices) if m.notna().all().all()]
dates = common_index({c: optimal[c] for c in CODES})
sample = dates[dates > full[0] + pd.Timedelta(days=7)][::5]
rows = []
for date in sample:
    x = inputs_on(date)
    per_contract = pd.Series(
        weight_per_contract(x["price"], x["fx"], x["multiplier"], config.capital), index=CODES
    )
    sigma = x["covariance"].loc[CODES, CODES].to_numpy()
    wanted = (x["optimal"] * per_contract).to_numpy()
    greedy = optimise_positions(**x, previous=pd.Series(0.0, index=CODES), capital=config.capital)
    rows.append(
        {
            "date": date,
            "rounded": tracking_error(
                (x["optimal"].round() * per_contract).to_numpy(), wanted, sigma
            ),
            "greedy": tracking_error((greedy * per_contract).to_numpy(), wanted, sigma),
        }
    )
errors = pd.DataFrame(rows).set_index("date")
print(
    "dates compared:",
    len(errors),
    "| first:",
    errors.index[0].date(),
    "| last:",
    errors.index[-1].date(),
)
pd.Series(
    {
        "average tracking error, rounding": errors["rounded"].mean(),
        "average tracking error, greedy": errors["greedy"].mean(),
        "share of dates greedy lower": (errors["greedy"] < errors["rounded"] - 1e-12).mean(),
        "share of dates equal": ((errors["greedy"] - errors["rounded"]).abs() <= 1e-12).mean(),
        "share of dates greedy higher": (errors["greedy"] > errors["rounded"] + 1e-12).mean(),
    }
).round(4)

# %% [markdown]
# Read the shares. On some dates greedy and rounding choose the same portfolio, on some greedy is
# lower, and the last row shows it is also higher on some dates. That is a measurement on one
# history of four instruments and one set of dates, not a proof that the search beats rounding.
#
# ### The whole path: returns and trading
#
# Now the backtests. On the common sample of 06.1 (the days the optimised run has a return,
# NOTE-017), with the plain rounded run next to it. Sharpe ratios are noisy: the rough standard
# error of the previous notebook applies, and we print it.

# %%
plain = config.with_updates(position_management={"method": "none"})
rounded_run = run_backtest(plain.with_updates(round_positions=True), repo)
optimised_returns = recipe.outputs["perc_return_agg"]
common = optimised_returns.dropna().index
years = len(common) / 256
START = pd.Timestamp("2000-01-01")
table = {}
for name, returns, positions in [
    ("naively rounded", rounded_run.portfolio_returns, rounded_run.traded_positions),
    ("dynamic optimisation", optimised_returns, held),
]:
    stats = calculate_stats(returns.reindex(common).dropna())
    window = positions.loc[START:]
    table[name] = {
        "Sharpe (common sample)": stats["sharpe_ratio"],
        "rough standard error": float(np.sqrt((1 + stats["sharpe_ratio"] ** 2 / 2) / years)),
        "annual std": stats["ann_std"],
        "contracts traded": window.ffill().fillna(0).diff().abs().sum().sum(),
        "average instruments held": (window.loc[window.index >= full[0]].fillna(0) != 0)
        .sum(axis=1)
        .mean(),
    }
pd.DataFrame(table).T.round(3)

# %% [markdown]
# The Sharpe ratios differ by far less than their standard error, so the table cannot say which is
# better, and we do not claim it. The columns that differ plainly are mechanical: the number of
# contracts each run trades (compare the two counts), while the average number of instruments
# held (from the first day with all covariances; compare with 06.1's count) is close. Costs are
# in both runs.
#
# ### NOTE-013: what the lag costs, here
#
# To undo the lag we let the position labelled $t$ earn from day $t$ instead of $t+1$: shift the
# held positions one row back and recompute the returns. This is our approximation of the lag-free
# run on the common index; the bug log records the measurement on the original's own code.

# %%
shifted = held.shift(-1)
no_lag = aggregate_returns(
    pd.concat(compute_returns(config, inputs, {c: shifted[c] for c in CODES}), axis=1, sort=True)
)
print(
    "Sharpe, as the engine runs it :",
    round(calculate_stats(optimised_returns.reindex(common).dropna())["sharpe_ratio"], 4),
)
print(
    "Sharpe, lag undone (approx.)  :",
    round(calculate_stats(no_lag.reindex(common).dropna())["sharpe_ratio"], 4),
)
sharpe_engine = calculate_stats(optimised_returns.reindex(common).dropna())["sharpe_ratio"]
print(
    "rough standard error          :", round(float(np.sqrt((1 + sharpe_engine**2 / 2) / years)), 3)
)

# %% [markdown]
# The two Sharpe ratios differ by much less than the standard error (the prints above), so this is
# not evidence about the lag either way. The lag is kept because it guarantees no look-ahead; what
# it costs is a day of delay in every decision.
#
# ### NOTE-014: trades on closed markets
#
# The optimised positions live on the union of all calendars, so some trades fall on dates when
# that instrument has no price (a holiday in one market, an instrument whose data ended). The P&L
# there is NaN, and so the cost of those trades is never charged. We count them (the exchange rate
# is put on the position dates with `align_to_index`, which holds the last known rate across days
# that have none, as in the data tour):

# %%
rows = {}
for c in CODES:
    trades = held[c].ffill().fillna(0).diff().abs()
    unpriced = ~held.index.isin(inputs[c].current.index)
    cost = historic_costs(held[c], inputs[c].vol, inputs[c].cost_per_contract).fillna(0)
    fx = align_to_index(inputs[c].fx.dropna(), held.index)
    rows[c] = {
        "contracts traded": trades.sum(),
        "traded on dates with no price": trades[unpriced].sum(),
        "cost never charged ($)": float((cost[unpriced] * fx[unpriced]).sum()),
    }
pd.DataFrame(rows).T.round(1)

# %% [markdown]
# The table shows which instruments trade on dates without a price; the last column is the cost
# those trades would have had (deflated costs, converted to dollars), small next to the sums
# traded. It is kept as in the original (NOTE-014).

# %% [markdown]
# ## Two silent failures: BUG-023 and BUG-024
#
# Neither bug raises an error. Both produce all-zero positions, which look like "the strategy
# is flat today".
#
# ### BUG-023: one missing number zeroes everything
#
# In the original, an instrument with a missing optimal position was not recognised as "without
# data". The NaN enters the tracking error, which becomes NaN; and in the search every test
# "is the new value lower?" is False when a number is NaN, so the search stops at zero. The cell
# reproduces it with a copy of the loop that has no guard:

# %%
print("is NaN < 1?", bool(np.nan < 1.0), "| is 1 < NaN?", bool(1.0 < np.nan))


def unguarded_greedy(inputs: OptimisationInputs) -> np.ndarray:
    """The greedy loop with the objective computed directly (no finiteness check)."""

    def objective(w):
        gap = w - inputs.optimal_weights
        return float(gap @ inputs.covariance @ gap) ** 0.5

    step = inputs.weight_per_contract * inputs.direction
    w = np.zeros(len(step))
    best = objective(w)
    while True:
        chosen = None
        for i in range(len(step)):
            trial = w.copy()
            trial[i] += step[i]
            if objective(trial) < best:
                best, chosen = objective(trial), trial
        if chosen is None:
            return w
        w = chosen


broken = make_toy((1.4, 0.4), (0.20, 0.30), (0.16, 0.10), 0.8)
broken = OptimisationInputs(
    optimal_weights=np.array([0.28, np.nan]),
    previous_weights=broken.previous_weights,
    weight_per_contract=broken.weight_per_contract,
    direction=np.array([1.0, 1.0]),
    cost_per_weight=broken.cost_per_weight,
    covariance=broken.covariance,
)
print(
    "original-style loop, B's optimal weight missing:",
    unguarded_greedy(broken) / broken.weight_per_contract + 0.0,
)
try:
    greedy_weights(broken)
except ValueError as error:
    print("library greedy_weights raises:", error)

# %% [markdown]
# The original-style loop leaves **A** at zero too, although A's data is fine. The library has two
# defences. At the level of one date, `optimise_positions` treats an instrument with a missing
# optimal position as without data (position 0) and still optimises the others. Below that,
# `tracking_error` raises a `ValueError` when the variance is not finite instead of returning NaN
# (NOTE-019). The first cell below shows the day-level behaviour:

# %%
with_nan = day_inputs["optimal"].copy()
with_nan["US10"] = np.nan
without_us10 = optimise_positions(
    **{**day_inputs, "optimal": with_nan}, previous=previous, capital=config.capital
)
pd.DataFrame({"US10 optimal missing": without_us10, "all data present": rebuilt})

# %% [markdown]
# US10 is held at 0 and the other instruments are still optimised, as if US10 were absent (their
# positions change, as the table shows). The bug log records that
# the recipes were not affected, because in these data a NaN optimal position occurs only in the
# warm-up before any covariance exists, when no instrument has data anyway.
#
# ### BUG-024: a negative price reverses the direction
#
# In the original the search direction is the sign of the optimal *weight*, and each step is the
# weight per contract times that direction. With a negative price (crude oil, April 2020) the
# weight per contract is negative; the optimal weight of a long position is then negative too, so
# the direction is $-1$ and the step becomes positive: the search moves *away* from the optimum.
# The tracking error never improves and all positions stay at zero. We rebuild both rules on a
# two-asset toy in which asset A has a negative price:

# %%
price_a = -10.0
per_contract = np.array([1000.0 * price_a / 50_000, 0.30])  # asset A: negative weight per contract
wanted_contracts = np.array([1.4, 0.4])  # long both
bug_inputs = OptimisationInputs(
    optimal_weights=wanted_contracts * per_contract,
    previous_weights=np.zeros(2),
    weight_per_contract=per_contract,
    direction=np.sign(wanted_contracts * per_contract),  # the original: sign of the weight
    cost_per_weight=np.zeros(2),
    covariance=toy.covariance,
)
fixed_inputs = OptimisationInputs(
    optimal_weights=bug_inputs.optimal_weights,
    previous_weights=bug_inputs.previous_weights,
    weight_per_contract=per_contract,
    direction=np.sign(wanted_contracts),  # the fix: sign of the position
    cost_per_weight=bug_inputs.cost_per_weight,
    covariance=toy.covariance,
)
print("weight per contract of A:", per_contract[0])
print("original rule, contracts:", np.round(greedy_weights(bug_inputs) / per_contract, 3) + 0.0)
print("fixed rule, contracts   :", np.round(greedy_weights(fixed_inputs) / per_contract, 3))
print(
    "lowest price in the four instruments' data:",
    {c: float(inputs[c].current.min()) for c in CODES},
)

# %% [markdown]
# With the original's direction all positions stay at zero (asset B too, whose price is fine) and
# nothing says why; with the fixed direction asset A is held, and asset B is zero under both rules,
# because one contract of B overshoots its optimal weight. The last print shows why the recipes
# were never affected: none of the four instruments has a negative price.
#
# The lessons are about silent failure rather than about optimisers:
#
# - **A search that stops without moving is a result, not an error.** Print how many positions
#   changed, or assert that something is held when the forecasts are not flat.
# - **NaN breaks comparisons quietly.** `NaN < x` and `x < NaN` are both False.
# - **A sign taken from the wrong quantity looks right until the data does something unusual.**
#   Test with the unusual input (a negative price, a missing value), not only the typical one.

# %% [markdown]
# ## Experiment
#
# - Change the correlation in `make_toy` from 0.8 to 0 and to -0.5. When does the substitute
#   effect disappear? (Look at the weights table and at the sign of the cross term.)
# - Search random two-asset toys for cases in which greedy is more than 5% worse than brute
#   force. How common are they?
# - Run the greedy-versus-rounding comparison on dates from 2000 to 2014 (only some instruments
#   have covariances there; use the instruments that do).
# - Change `[::5]` to `[::1]` to compare on every date.

# %% [markdown]
# ## Pitfalls
#
# - **Greedy is not optimal.** It stops at the first point where no single step helps.
# - **Tracking error is measured with an estimated covariance.** A wrong correlation gives the
#   wrong substitutes (02.2).
# - **The lag is by design** (NOTE-013): a decision uses data before the date and earns the day
#   after.
# - **Trades on closed markets are free in the backtest** (NOTE-014), a small flattering effect.
# - **A search that returns zero is not a signal.** Check for silent failures (BUG-023, BUG-024).
# - **A Sharpe ratio comparison on four instruments proves nothing.** Do not read the backtest
#   table as a ranking.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - **Dynamic optimisation** looks for the whole-contract portfolio with the smallest **tracking
#   error** against the unrounded optimal portfolio, $\sqrt{g^\top\Sigma g}$ with $g = w - w^*$ in
#   weights.
# - The **greedy algorithm** starts at zero, adds the one contract that lowers the tracking error
#   most, and stops when none does; it is not guaranteed to find the best portfolio.
# - The **substitute effect**: a correlated instrument can make up for another's missing size,
#   so an instrument may be held although its own wanted position rounds to zero.
# - **NOTE-013**: each input is read strictly before the date, and P&L adds a day, so decisions lag.
#   **NOTE-014**: some trades fall on dates with no price and their cost is never charged.
# - **BUG-023** and **BUG-024** were silent failures that put positions at zero; neither affected
#   the recipes.
#
# ## Glossary terms
#
# - **Weight (of a position)**, **Tracking error (of a portfolio)**, **Gap portfolio**,
#   **Substitute effect**, **Dynamic optimisation**, **Silent failure**.
# - **Greedy algorithm**, **Covariance matrix** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 25.
# - Previous: 06.1, *Why integer contracts break small portfolios*.
# - Next: [06.3](06_3_costs_and_buffering.ipynb), *Dynamic optimisation with costs and buffering*.
