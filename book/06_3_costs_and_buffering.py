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
# # 06.3 Dynamic optimisation with costs and buffering
#
# ## Where this comes from
#
# The optimiser of 06.2 starts every day from zero and looks for the whole-contract portfolio
# closest to the wanted one. It has no memory: it does not know what you held yesterday, so
# it does not know that moving there costs money. A wanted position that wobbles a little
# from day to day can make it swap one contract for another again and again. Chapter 25's
# second script adds two brakes: a **cost penalty** inside the search, and a **tracking-error
# buffer** after it. This notebook explains both, measures what they do on one history, and
# tests a claim that is easy to miss: through the costs, the optimiser's decisions can depend on
# data from *after* the day they are made (NOTE-015).
#
# | | |
# |---|---|
# | AFTS chapter | 25 (dynamic optimisation with costs and buffering) |
# | Original files | `legacy/afts_original/chapter25_with_costs_and_buffering.py` (`greedy_algo_across_integer_values_with_costs`, `calculate_cost_penalty`, `calculate_optimised_weights_with_buffering`, `calculate_adjustment_factor_given_tracking_error`), `chapter25objects_and_functions.py` (`calculate_deflated_costs_dict`) |
# | `afts3` modules | `afts3.trading.optimisation` (`cost_penalty`, `greedy_weights`, `buffer_adjustment_factor`, `buffered_weights`, `optimise_positions`, `optimise_position_path`), `afts3.trading.costs` (`deflated_cost_per_contract`), `afts3.backtest.engine` (`dynamic_optimisation`) |
# | Recipe id | `25-costs-buffering` (`examples/configs/ch25_costs_and_buffering.yaml`) |
# | Bug-log entries | [NOTE-015](../docs/bug-log.md) (the cost look-ahead), [NOTE-017](../docs/bug-log.md) (compare on one sample), [NOTE-013](../docs/bug-log.md) and [NOTE-014](../docs/bug-log.md) (still true here), [NOTE-019](../docs/bug-log.md) (whole contracts, input checks) |
#
# What the original does, read from the code: the search is the one of 06.2, except that the
# number it tries to lower is the tracking error **plus** `50.0 * np.sum(cost_of_each_trade)`,
# where each trade is measured from yesterday's weights. Afterwards
# `calculate_optimised_weights_with_buffering` decides how much of the move to make. The factor
# `50.0` is an unnamed literal inside `calculate_cost_penalty`; the buffer is a local variable,
# `tracking_error_buffer = 0.01`, inside `calculate_adjustment_factor_given_tracking_error`. Neither
# has a comment. In `afts3` they are the configuration settings `cost_multiplier` and
# `tracking_error_buffer`, so that you can change them.

# %% [markdown]
# ## Why this matters
#
# 1. **Trading is not free, and a day-by-day optimiser forgets it.** The plain optimiser of 06.2
#    is right to say "this portfolio is closest to the target"; it never asks whether the move
#    from yesterday's portfolio is worth its cost. We measure how many contracts it trades and
#    what the two brakes change.
# 2. **Two different brakes with two different units.** One adds a cost to the number the search
#    lowers; the other skips or shrinks the trade afterwards. Mixing up their units (dollars,
#    shares of capital, contracts) is the easiest mistake here.
# 3. **A hidden look-ahead.** The cost per contract is scaled by volatility through history,
#    and the scaling divides by the *last* volatility in the data (NOTE-001). When that cost
#    only appears in a report the effect is small; when it enters a decision, as here, earlier
#    positions can change when later data arrives. We test it.

# %% [markdown]
# ## Learning objectives
#
# - Compute a **cost penalty** by hand, in contracts and in shares of capital, and say what the
#   multiplier does.
# - Compute the **adjustment factor** of the tracking-error buffer, and say which two portfolios
#   the buffer compares.
# - Measure how much trading the two brakes remove, on a toy and on one history, and show what
#   they cost in tracking error and what they do not prove about the Sharpe ratio.
# - Show, by cutting the data, that the cost variant looks ahead through the cost penalty (NOTE-015)
#   and that the plain optimiser does not.
# - Read a sensitivity table over `cost_multiplier` and `tracking_error_buffer` on a short
#   sample without over-reading it.
#
# ## Prerequisites
#
# - 06.2 (tracking error, the greedy search), 03.2 (cost per contract, cost deflation),
#   03.5 (buffering one position), 06.1 (common sample, noisy Sharpe ratios).

# %% [markdown]
# ## Intuition first
#
# ### Yesterday's portfolio matters
#
# Take the two-asset toy of 06.2 again (same weights per contract, same volatilities, same
# correlation) and add two things: what you **held yesterday**, and what one contract costs to
# trade. Yesterday you held one contract of A and one of B. Today the wanted positions have moved a
# little, to 1.6 contracts of A and 0.35 of B. The capital is 50 000, and trading one contract of A
# costs 8 dollars and one of B 14 dollars.

# %%
import itertools

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import covariance_matrices
from afts3.risk.sizing import weight_per_contract
from afts3.timeseries import align_to_index, values_before
from afts3.trading.costs import deflated_cost_per_contract
from afts3.trading.optimisation import (
    OptimisationInputs,
    buffer_adjustment_factor,
    buffered_weights,
    cost_penalty,
    greedy_weights,
    optimise_position_path,
    optimise_positions,
    tracking_error,
)

TOY_CAPITAL = 50_000


def make_toy(
    optimal_contracts, previous_contracts, per_contract, vols, corr, costs
) -> OptimisationInputs:
    """Two-asset inputs. Contracts times weight per contract give weights; costs are dollars."""
    optimal = np.array(optimal_contracts, dtype=float)
    previous = np.array(previous_contracts, dtype=float)
    per_contract = np.array(per_contract, dtype=float)
    vols = np.array(vols, dtype=float)
    covariance = np.outer(vols, vols) * np.array([[1.0, corr], [corr, 1.0]])
    return OptimisationInputs(
        optimal_weights=optimal * per_contract,
        previous_weights=previous * per_contract,
        weight_per_contract=per_contract,
        direction=np.sign(optimal),
        cost_per_weight=np.array(costs, dtype=float) / TOY_CAPITAL / per_contract,
        covariance=covariance,
    )


def as_contracts(weights, inputs: OptimisationInputs) -> np.ndarray:
    """Weights back to whole contracts (rounded to remove float dust)."""
    return np.round(np.asarray(weights) / inputs.weight_per_contract) + 0.0


toy = make_toy((1.6, 0.35), (1, 1), (0.20, 0.30), (0.16, 0.10), 0.8, (8, 14))
plain_toy = as_contracts(greedy_weights(toy), toy)
costly_toy = as_contracts(greedy_weights(toy, cost_multiplier=50), toy)
pd.DataFrame(
    {
        "contracts (A, B)": {
            "held yesterday": [1, 1],
            "plain greedy (06.2)": plain_toy.astype(int).tolist(),
            "greedy with cost penalty (multiplier 50)": costly_toy.astype(int).tolist(),
        },
        "contracts traded": {
            "held yesterday": 0,
            "plain greedy (06.2)": float(np.abs(plain_toy - 1).sum()),
            "greedy with cost penalty (multiplier 50)": float(np.abs(costly_toy - 1).sum()),
        },
    }
)

# %% [markdown]
# The plain search ignores yesterday and ends where 06.2's search would end; the search with the
# penalty compares each candidate with what you hold. Read the table: how many contracts
# change hands under each rule? The number each search lowers, for the two portfolios in question
# (the tracking error alone, and the tracking error plus the penalty):

# %%
rows = {}
for label, contracts in [
    ("hold yesterday's [1, 1]", np.array([1.0, 1.0])),
    ("plain greedy's result", plain_toy),
]:
    weights_ = contracts * toy.weight_per_contract
    error = tracking_error(weights_, toy.optimal_weights, toy.covariance)
    penalty_ = cost_penalty(weights_, toy, 50)
    rows[label] = {
        "tracking error": error,
        "cost penalty (50)": penalty_,
        "tracking error + penalty": error + penalty_,
    }
pd.DataFrame(rows).T

# %% [markdown]
# Without the penalty the plain result has the lower tracking error, which is why the plain search
# prefers it. With the penalty the sum is lower for yesterday's portfolio, so the search with
# costs keeps it. The next sections give the formula and the second brake, and what each gives up.

# %% [markdown]
# ## The maths, explained
#
# ### The cost penalty
#
# Write $n_i$ for the contracts of instrument $i$ in a candidate portfolio, $n_i^{\text{prev}}$ for
# yesterday's, $c_i$ for the **cost of trading one contract** (03.2) and $K$ for capital.
#
# $$ P = m \sum_i |n_i - n_i^{\text{prev}}| \,\frac{c_i}{K} $$
#
# - $|n_i - n_i^{\text{prev}}|$ is the number of contracts you would have to trade in instrument
#   $i$.
# - $c_i$ is in **base currency** (dollars here): the spread and commission of one contract,
#   already converted from the instrument's own currency with the FX rate, and, in chapter 25,
#   scaled through time in proportion to volatility (cost deflation, 03.2; see NOTE-015 below).
# - Dividing by capital $K$ turns dollars into a **fraction of capital**, the same unit as a
#   weight and as the tracking error. That is what lets the search add the two.
# - The library stores the cost "per unit of weight": $c_i/K$ divided by the weight per contract.
#   It multiplies a trade measured in *weights*, and the two ways of writing give the same
#   number (Exercise 1 asks for both).
# - $m$ is `cost_multiplier`, 50 in the original's script. The search now lowers
#   $\text{TE} + P$ instead of $\text{TE}$.
#
# Why a multiplier? The tracking error is a yearly standard deviation; the cost is paid once, in
# full, each time you trade. The code does not say why 50, and the original has no comment next to
# it. One reading is that a gap is lived with for as long as it lasts while a trade's cost is
# paid once, so the penalty is scaled up to make the two comparable; this is our reading, not
# the book's statement. What the number does is measurable: it sets how large a gain in
# tracking error a contract must buy. We look at that scale on real instruments below and at
# other values of $m$ in the sensitivity table.
#
# One detail of the search matters. It still starts from **zero** weights, and the penalty is
# measured from *yesterday's* weights. So the first candidate it sees is "sell everything", which
# pays a large penalty; the search then adds contracts, and each addition that rebuilds a
# yesterday position *lowers* the penalty.
#
# ### The tracking-error buffer
#
# After the search has produced the optimised weights $w^{\text{opt}}$, the buffer looks at how far
# yesterday's weights $w^{\text{prev}}$ are from them:
#
# $$ \text{TE}_{\text{prev}} = \sqrt{g^\top\Sigma\, g},\quad g = w^{\text{prev}} - w^{\text{opt}},
#    \qquad
#    f = \max\!\left(\frac{\text{TE}_{\text{prev}} - B}{\text{TE}_{\text{prev}}},\, 0\right) $$
#
# - $g$ is the gap between what you hold and the portfolio the search chose. Note which portfolio
#   that is: the **optimised** one (whole contracts, after the cost penalty), not the unrounded
#   wanted portfolio. The code `calculate_optimised_weights_with_buffering` passes
#   `optimised_weights` as the second argument of the tracking error.
# - $B$ is `tracking_error_buffer`, 0.01 in the original: one percent of capital per year.
# - $f$ is the **adjustment factor**, the share of the desired trade to make. Inside the buffer
#   ($\text{TE}_{\text{prev}} \le B$) it is 0 and you keep yesterday's portfolio. Far outside it
#   tends to 1. Just outside it is small.
# - The trade you make is $f$ times the desired trade, **rounded to whole contracts**:
#   $n^{\text{new}} = n^{\text{prev}} + \operatorname{round}\big(f\,(n^{\text{opt}} -
#   n^{\text{prev}})\big)$. A small factor on a one-contract trade rounds to nothing, so near the
#   edge of the buffer nothing is traded at all.
#
# This is the same idea as the buffer of 03.5 (do not trade for small gaps), measured with the
# tracking error of the whole portfolio instead of a band around each position. The factor as a
# function of the tracking error, for $B = 0.01$:

# %%
te_grid = np.linspace(0, 0.05, 101)
fig, ax = plt.subplots()
ax.plot(te_grid, [buffer_adjustment_factor(x, 0.01) for x in te_grid])
ax.axvline(0.01, color="grey", linestyle="--")
ax.set_xlabel("tracking error of yesterday's weights against the optimised weights")
ax.set_ylabel("adjustment factor f")
ax.set_title("The buffer: nothing inside it, a growing share outside")
plt.show()

# %% [markdown]
# The curve is flat at 0 up to the dashed line (the buffer) and then rises towards 1. A larger
# buffer moves the dashed line right and keeps you out of the market more often.
#
# We check the two comparisons on the toy of the introduction. On this day the search with costs
# chose the portfolio printed above; the table shows both tracking errors you could compute, and
# the one the buffer uses is the first. Here the first is zero: yesterday's portfolio is already the
# optimised one, so the buffer has nothing to do, although the unrounded wanted portfolio is not
# the same as yesterday's.

# %%
toy_optimised = greedy_weights(toy, cost_multiplier=50)
pd.Series(
    {
        "TE of yesterday vs the OPTIMISED weights (used by the buffer)": tracking_error(
            toy.previous_weights, toy_optimised, toy.covariance
        ),
        "TE of yesterday vs the UNROUNDED wanted weights": tracking_error(
            toy.previous_weights, toy.optimal_weights, toy.covariance
        ),
    }
)

# %% [markdown]
# ### A toy history: what the brakes do to trading, and what they cost
#
# One day tells little. We invent a 250-day history of the toy (clearly artificial): the wanted
# position of each asset wanders around a level with random noise. The same capital, weights per
# contract and costs as before. `optimise_position_path` (the function the engine calls) runs the
# four settings on it: nothing (the plain optimiser), the penalty alone, the buffer alone and both.
# For each we count contracts traded, the days on which anything was traded, the dollars spent
# on costs, and the **average tracking error** of the held portfolio against the wanted one (the
# wanted position the decision could see, which is yesterday's value).

# %%
rng = np.random.default_rng(7)
days = pd.bdate_range("2020-01-06", periods=250)
wanted = pd.DataFrame(
    {
        "A": 1.5 + 0.30 * rng.standard_normal(len(days)),
        "B": 0.5 + 0.15 * rng.standard_normal(len(days)),
    },
    index=days,
)
toy_per_contract = pd.Series({"A": 0.20, "B": 0.30})
toy_cost_dollars = pd.Series({"A": 8.0, "B": 14.0})
toy_covariance = pd.DataFrame(toy.covariance, index=["A", "B"], columns=["A", "B"])
toy_prices = {
    "A": pd.Series(100.0, index=days),
    "B": pd.Series(150.0, index=days),
}  # multiplier 100: 0.20 and 0.30 of 50 000
toy_fx = {k: pd.Series(1.0, index=days) for k in "AB"}
toy_costs = {k: pd.Series(toy_cost_dollars[k], index=days) for k in "AB"}


def toy_path(cost_multiplier: float, buffer: float) -> pd.DataFrame:
    """Held contracts on the toy history for one pair of settings."""
    return optimise_position_path(
        optimal={k: wanted[k] for k in "AB"},
        prices=toy_prices,
        fx=toy_fx,
        unit_costs=toy_costs,
        multipliers={"A": 100.0, "B": 100.0},
        dates=days,
        covariance_before=lambda date: toy_covariance,
        capital=TOY_CAPITAL,
        cost_multiplier=cost_multiplier,
        tracking_error_buffer=buffer,
    )


def contracts_traded(positions: pd.DataFrame) -> pd.DataFrame:
    """Contracts bought or sold each day.

    Rows with no position count as 0 and the first row trades from 0.
    """
    filled = positions.ffill().fillna(0)
    return filled.diff().fillna(filled).abs()


def average_te(positions: pd.DataFrame) -> float:
    """Average tracking error of held weights against the wanted weights the decision saw."""
    seen = wanted.shift(1).dropna()
    errors = [
        tracking_error(
            (positions.loc[d] * toy_per_contract).to_numpy(),
            (seen.loc[d] * toy_per_contract).to_numpy(),
            toy.covariance,
        )
        for d in seen.index
    ]
    return float(np.mean(errors))


toy_rows = {}
toy_held = {}
for name, (m, b) in {
    "plain optimiser": (0, 0),
    "cost penalty only (50)": (50, 0),
    "buffer only (0.01)": (0, 0.01),
    "both (50 and 0.01)": (50, 0.01),
}.items():
    held_toy = toy_path(m, b)
    toy_held[name] = held_toy
    trades = contracts_traded(held_toy)
    toy_rows[name] = {
        "contracts traded": trades.sum().sum(),
        "days with a trade": int((trades.sum(axis=1) > 0).sum()),
        "trading cost ($)": float((trades * toy_cost_dollars).sum().sum()),
        "average tracking error": average_te(held_toy),
    }
pd.DataFrame(toy_rows).T.round(4)

# %% [markdown]
# Read it across. Each brake lowers the number of contracts traded and the dollars spent on
# costs, and each raises the average tracking error: you pay for the saved costs with a portfolio
# that follows the wanted one less closely. The last two rows agree: with the penalty on, the buffer
# had nothing left to remove on this toy. Which setting is "best" depends on how you weigh
# a dollar of cost against a unit of tracking error, which is exactly what the multiplier and the
# buffer encode. A toy with invented wobble cannot say what the right values are. The plot shows
# A's position under the plain optimiser and under both brakes:

# %%
fig, ax = plt.subplots()
ax.step(days, toy_held["plain optimiser"]["A"], where="post", label="plain optimiser", alpha=0.8)
ax.step(
    days, toy_held["both (50 and 0.01)"]["A"], where="post", label="penalty and buffer", linewidth=2
)
ax.plot(
    wanted["A"].shift(1), color="grey", alpha=0.4, linewidth=0.8, label="wanted (as decided on)"
)
ax.set_ylabel("contracts of A")
ax.set_title("Toy history: the brakes hold a position through small moves")
ax.legend()
plt.show()

# %% [markdown]
# ## Build it yourself
#
# The two exercises use a second day, `toy2`: the same two assets, but the wanted positions are
# larger, 3.4 contracts of A and 1.3 of B, and yesterday you held one contract of each. Costs are 8
# and 14 dollars per contract, capital 50 000.

# %%
toy2 = make_toy((3.4, 1.3), (1, 1), (0.20, 0.30), (0.16, 0.10), 0.8, (8, 14))
print("optimal weights (A, B):", toy2.optimal_weights)
print("previous weights (A, B):", toy2.previous_weights)
print("weight per contract:", toy2.weight_per_contract)
print("cost per contract ($):", (8, 14), "| capital:", TOY_CAPITAL)

# %% [markdown]
# ### Exercise 1: a cost penalty
#
# A candidate portfolio holds 3 contracts of A and none of B (yesterday: one of each). With a
# `cost_multiplier` of 50:
#
# - set `trade_cost_dollars` to what trading from yesterday's portfolio to the candidate costs in
#   dollars (contracts traded times the cost per contract);
# - set `penalty` to the penalty $P$, as a number added to a tracking error.
#
# Work in contracts and dollars first, then divide by capital. You do not need weights.

# %%
candidate = np.array([3.0, 0.0])  # contracts of A and B
trade_cost_dollars = None  # TODO: dollars to trade from [1, 1] to the candidate
penalty = None  # TODO: 50 times that cost as a share of capital

# %%
_cand_weights = candidate * toy2.weight_per_contract
_check_dollars = (
    cost_penalty(_cand_weights, toy2, 50) * TOY_CAPITAL / 50
)  # via weights, then back to dollars
_checks.check_close(trade_cost_dollars, _check_dollars, "trade_cost_dollars")
_checks.check_close(penalty, cost_penalty(_cand_weights, toy2, 50), "penalty")

# %% [markdown]
# ### Exercise 2: the adjustment factor
#
# Suppose the search with costs ended at `optimised2` = 3 contracts of A and 1 of B. With a
# buffer of 0.03, set:
#
# - `te_prev` to the tracking error of yesterday's weights against the *optimised* weights;
# - `te_unrounded` to the tracking error of yesterday's weights against the *unrounded wanted*
#   weights;
# - `factor` to the adjustment factor;
# - `new_a` to the contracts of A you hold after the buffer (trade = factor times the desired trade,
#   rounded to whole contracts).

# %%
optimised2 = np.array([3.0, 1.0]) * toy2.weight_per_contract
BUFFER2 = 0.03
te_prev = None  # TODO: tracking error of toy2.previous_weights against optimised2
te_unrounded = None  # TODO: tracking error of toy2.previous_weights against toy2.optimal_weights
factor = None  # TODO: (te_prev - buffer) / te_prev, not below 0
new_a = None  # TODO: contracts of A after the buffer

# %%
_after = buffered_weights(optimised2, toy2, BUFFER2) / toy2.weight_per_contract
_checks.check_close(
    te_prev, tracking_error(toy2.previous_weights, optimised2, toy2.covariance), "te_prev"
)
_checks.check_close(
    te_unrounded,
    tracking_error(toy2.previous_weights, toy2.optimal_weights, toy2.covariance),
    "te_unrounded",
)
_checks.check_close(
    factor,
    buffer_adjustment_factor(
        tracking_error(toy2.previous_weights, optimised2, toy2.covariance), BUFFER2
    ),
    "factor",
)
_checks.check_close(new_a, _after[0], "new_a")

# %% [markdown]
# ## The library way
#
# ### Recipes 25 and 25-costs-buffering
#
# The engine runs the same search and buffer on four real instruments (S&P 500 micro, EUROSTX,
# US 10-year, US 2-year; capital 50 000). We run recipe 25 (the plain optimiser of 06.2) and
# recipe `25-costs-buffering` (`cost_multiplier` 50, `tracking_error_buffer` 0.01), a few seconds
# each, once each.

# %%
repo = ParquetRepository()
config = load_config(CONFIG_DIR / "ch25_costs_and_buffering.yaml")
CODES = list(config.instruments)
inputs = prepare_inputs(config, repo)
plain_recipe = run_recipe("25")
costly_recipe = run_recipe("25-costs-buffering")
management = costly_recipe.backtest.config.position_management
print(
    "settings of the cost-aware run:", management.cost_multiplier, management.tracking_error_buffer
)
print(
    "settings of the plain run     :",
    plain_recipe.backtest.config.position_management.cost_multiplier,
    plain_recipe.backtest.config.position_management.tracking_error_buffer,
)
held_plain = plain_recipe.backtest.traded_positions
held_costly = costly_recipe.backtest.traded_positions

# %% [markdown]
# ### What a contract costs, in the penalty's units
#
# The table follows one contract of each instrument from the catalogue's cost to the number the
# search sees, on a day (`DAY`). The columns, left to right: the cost per contract from the
# configuration; the cost deflated to that day's volatility and converted to dollars; that cost as a
# share of capital; the same times `cost_multiplier` (what one traded contract adds to the
# objective); and, for scale, the tracking error of being **one contract away** from the target in
# this instrument alone ($\sigma_i$ times the weight per contract).

# %%
DAY = pd.Timestamp("2019-06-14")
covariances = covariance_matrices(
    {c: i.adjusted for c, i in inputs.items()},
    {c: i.current for c, i in inputs.items()},
    {c: i.vol for c, i in inputs.items()},
)
unit_costs = {
    c: (
        deflated_cost_per_contract(inputs[c].vol, inputs[c].cost_per_contract) * inputs[c].fx
    ).dropna()
    for c in CODES
}


def before(series: pd.Series, date: pd.Timestamp) -> float:
    """Last value strictly before ``date`` (NaN rows dropped)."""
    return float(values_before(series.dropna(), pd.DatetimeIndex([date])).iloc[0])


matrix_day = covariances.most_recent_before(DAY)
rows = {}
for c in CODES:
    per = float(
        weight_per_contract(
            before(inputs[c].current, DAY),
            before(inputs[c].fx, DAY),
            inputs[c].multiplier,
            config.capital,
        )
    )
    dollars = before(unit_costs[c], DAY)
    rows[c] = {
        "catalogue cost per contract": inputs[c].cost_per_contract,
        "cost on DAY, base currency ($)": dollars,
        "as a share of capital": dollars / config.capital,
        "penalty per traded contract": management.cost_multiplier * dollars / config.capital,
        "TE of one contract away": float(np.sqrt(matrix_day.loc[c, c])) * abs(per),
    }
pd.DataFrame(rows).T

# %% [markdown]
# Compare the last two columns. The search takes a step when the tracking error it removes is larger
# than the penalty it adds. For every instrument here the penalty per contract is much smaller than
# the error of a one-contract gap, so the penalty does not stop a trade that closes a whole contract
# of gap; it stops trades that close only a small part of it, such as a contract that overshoots the
# target or a swap of one contract for another. The buffer, 0.01, is larger than the penalty of one
# contract of every instrument in the table. (These are single-day values: costs follow volatility
# through time, and the covariance matrix changes weekly.)
#
# ### One day, rebuilt, and then a run of days
#
# We rebuild the engine's positions by hand with the library pieces, to see the two brakes act. For
# each date the optimiser reads its inputs strictly before the date (06.2). From them we make the
# `OptimisationInputs` the search needs (this is what `optimise_positions` does internally), run the
# greedy search with costs, compute the buffer's factor, and compare with the engine.

# %%
optimal = {c: costly_recipe.backtest.positions[c].dropna() for c in CODES}


def day_problem(date: pd.Timestamp):
    """The inputs of one date, and yesterday's held positions (the engine's)."""
    wanted_contracts = pd.Series({c: before(optimal[c], date) for c in CODES})
    price = pd.Series({c: before(inputs[c].current, date) for c in CODES})
    fx = pd.Series({c: before(inputs[c].fx, date) for c in CODES})
    multiplier = pd.Series({c: float(inputs[c].multiplier) for c in CODES})
    unit = pd.Series({c: before(unit_costs[c], date) for c in CODES})
    matrix = covariances.most_recent_before(date)
    previous = held_costly.shift(1).loc[date]
    per = np.asarray(weight_per_contract(price, fx, multiplier, config.capital))
    problem = OptimisationInputs(
        optimal_weights=(wanted_contracts * per).to_numpy(),
        previous_weights=(previous * per).to_numpy(),
        weight_per_contract=per,
        direction=np.sign(wanted_contracts.to_numpy()),
        cost_per_weight=(unit / config.capital).to_numpy() / per,
        covariance=matrix.loc[CODES, CODES].to_numpy(),
    )
    arguments = dict(
        optimal=wanted_contracts,
        previous=previous,
        price=price,
        fx=fx,
        multiplier=multiplier,
        unit_cost=unit,
        covariance=matrix,
        capital=config.capital,
    )
    return problem, arguments


dates_shown = held_costly.loc["2019-03-26":"2019-04-01"].index.append(
    held_costly.loc["2020-11-03":"2020-11-11"].index
)
rows = {}
for date in dates_shown:
    problem, arguments = day_problem(date)
    searched = greedy_weights(problem, management.cost_multiplier)
    te_before = tracking_error(problem.previous_weights, searched, problem.covariance)
    factor_day = buffer_adjustment_factor(te_before, management.tracking_error_buffer)
    library = optimise_positions(
        **arguments,
        cost_multiplier=management.cost_multiplier,
        tracking_error_buffer=management.tracking_error_buffer,
    )
    plain_search = greedy_weights(problem)
    rows[date.date()] = {
        "plain search would trade": float(
            np.abs(as_contracts(plain_search, problem) - arguments["previous"].to_numpy()).sum()
        ),
        "search with costs would trade": float(
            np.abs(as_contracts(searched, problem) - arguments["previous"].to_numpy()).sum()
        ),
        "TE of yesterday vs searched": te_before,
        "factor": factor_day,
        "trades made (after buffer)": float(np.abs(library - arguments["previous"]).sum()),
        "library equals engine": bool(
            np.array_equal(library.to_numpy(), held_costly.loc[date].to_numpy())
        ),
    }
pd.DataFrame(rows).T

# %% [markdown]
# Each row is one date. There are two stretches of consecutive rows of the engine's index, picked
# by looking for days on which a brake acts: one in March-April 2019 and one in November 2020. The
# first two columns are the contracts the two searches would trade from yesterday's holdings;
# "trades made" is what remains after the buffer; the last column checks our rebuild against the
# engine on that date. Compare the first two columns: in the 2019 rows the plain search wants trades
# that the search with costs does not make, in the 2020 rows the two agree, so the penalty does not
# always turn a trade into holding. Compare the second and the fifth: where they differ the buffer
# acted (several 2020 rows), and where they agree it had nothing left to remove. A factor of 0
# means the portfolio from yesterday is kept whole.
#
# ### Trades saved, on one sample
#
# Now the whole history, the plain optimiser against the cost-aware one. Both start on the first
# date of the common sample printed below (NOTE-017 is not a problem *between these two*: they share
# their dates), and we compute their
# Sharpe ratios on the days both have a return. We print the rough standard error of a
# Sharpe ratio, as in 06.1, and count contracts and costs.

# %%
common = (
    plain_recipe.outputs["perc_return_agg"]
    .dropna()
    .index.intersection(costly_recipe.outputs["perc_return_agg"].dropna().index)
)
years = len(common) / 256


def cost_dollars(held: pd.DataFrame) -> float:
    """Dollars of cost of every contract traded (deflated costs, as the engine charges them)."""
    total = 0.0
    for c in CODES:
        trades = contracts_traded(held[[c]])[c]
        unit = align_to_index(unit_costs[c], trades.index).fillna(0)
        total += float((trades * unit).sum())
    return total


summary = {}
for name, recipe, held in [
    ("plain optimiser (recipe 25)", plain_recipe, held_plain),
    ("cost penalty and buffer (recipe 25-costs-buffering)", costly_recipe, held_costly),
]:
    stats = calculate_stats(recipe.outputs["perc_return_agg"].reindex(common))
    trades = contracts_traded(held)
    summary[name] = {
        "contracts traded": trades.sum().sum(),
        "days with a trade": int((trades.sum(axis=1) > 0).sum()),
        "cost of trading ($)": cost_dollars(held),
        "cost per year, share of capital": cost_dollars(held) / config.capital / years,
        "Sharpe (common sample)": stats["sharpe_ratio"],
        "rough standard error": float(np.sqrt((1 + stats["sharpe_ratio"] ** 2 / 2) / years)),
        "annual std": stats["ann_std"],
    }
print("common sample:", common[0].date(), "to", common[-1].date(), "|", len(common), "days")
pd.DataFrame(summary).T.round(4)

# %% [markdown]
# The mechanical columns say what the brakes do on this history: compare the contracts traded, the
# days with a trade and the cost of trading of the two rows. The Sharpe ratios differ by far less
# than their standard error, so this table cannot rank the two runs; the cost saving is real in the
# sense that fewer contracts trade at the same unit costs, but a four-instrument history measures
# the Sharpe ratio too loosely to say that the cost-aware run "does better". (The original script
# reports a higher Sharpe ratio for the cost variant; that is one history, and the same caveat
# applies.) The next plot shows the contracts traded add up through time:

# %%
fig, ax = plt.subplots()
for name, held in [("plain optimiser", held_plain), ("penalty and buffer", held_costly)]:
    ax.plot(contracts_traded(held).sum(axis=1).cumsum(), label=name)
ax.set_ylabel("contracts traded, cumulative")
ax.set_title("The brakes slow the trading, they do not stop it")
ax.legend()
plt.show()

# %% [markdown]
# ## NOTE-015: the cost penalty looks ahead
#
# The cost per contract on date $t$ is `cost x vol_t / vol_final` (cost deflation, 03.2). The
# divisor is the volatility on the **last day of the data**. For a *report* of costs that is a
# convenience. In the cost variant the penalty enters the decision, so a position chosen on date $t$
# can depend on volatility after $t$. To test it we cut the data: run the engine on prices that end
# earlier (2018, a date after which every instrument has data) and compare every position the
# shorter run holds with the same day's position in the full run. If decisions only used the past,
# the two would be identical. The helper `Window` is teaching code: a view of the repository whose
# prices end at a date.


# %%
class Window:
    """A repository view whose prices are cut to ``[start, end]`` (teaching code)."""

    def __init__(self, repo, start=None, end=None):
        self._repo, self._start, self._end = repo, start, end

    def __getattr__(self, name):
        return getattr(self._repo, name)

    def daily_prices(self, code):
        return self._repo.daily_prices(code).loc[self._start : self._end]


END = "2018-12-31"
short_repo = Window(repo, end=END)


def compare_with_cut(variant: dict, full_positions: pd.DataFrame | None = None):
    """Days on which the cut-data run differs from the full run, and days compared."""
    cfg = config.with_updates(position_management=variant)
    if full_positions is None:
        full_positions = run_backtest(cfg, repo).traded_positions
    short_positions = run_backtest(cfg, short_repo).traded_positions
    full_part = full_positions.loc[short_positions.index].ffill().fillna(0)
    short_part = short_positions.ffill().fillna(0)
    return (full_part != short_part).sum(), len(short_part)


outcomes = {
    "plain optimiser (0, 0)": compare_with_cut(
        {"cost_multiplier": 0, "tracking_error_buffer": 0}, held_plain
    ),
    "penalty only (50, 0)": compare_with_cut({"cost_multiplier": 50, "tracking_error_buffer": 0}),
    "penalty and buffer (50, 0.01)": compare_with_cut(
        {"cost_multiplier": 50, "tracking_error_buffer": 0.01}, held_costly
    ),
}
results = {name: counts for name, (counts, _) in outcomes.items()}
days_compared = {n for _, n in outcomes.values()}.pop()
print("days compared:", days_compared, "| the cut-data run ends", END)
pd.DataFrame(results).T

# %% [markdown]
# Each cell counts the days on which an instrument's position in the cut-data run differs from the
# same day in the full run. The plain optimiser shows no change at all: it is causal, as the
# bug log says. The rows with a cost penalty change. The buffer function does not use the costs (its
# arguments are the optimised weights, the day's inputs and the buffer), so the penalty is where the
# look-ahead enters; we did not run a buffer-only cut.
#
# What differs between the two runs' cost inputs? Volatility itself is computed from the past, so
# it is the same on every date up to the cut; the divisor is not:

# %%
cut_inputs = prepare_inputs(config, short_repo)
rows = {}
for c in CODES:
    full_vol = inputs[c].vol.daily_price_terms()
    cut_vol = cut_inputs[c].vol.daily_price_terms()
    rows[c] = {
        "largest difference in vol on the shared dates": float(
            (full_vol.loc[cut_vol.index] - cut_vol).abs().max()
        ),
        "final vol, full data": float(full_vol.iloc[-1]),
        "final vol, cut data": float(cut_vol.iloc[-1]),
        "ratio": float(full_vol.iloc[-1] / cut_vol.iloc[-1]),
    }
pd.DataFrame(rows).T

# %% [markdown]
# The first column is zero (or float noise): the volatility on each shared date is the same in both
# runs. Only the divisor changes, by the ratio in the last column, so every unit cost, on every
# date, is rescaled by a different factor for each instrument, and the penalty then weighs
# differently against the tracking error. That is the whole mechanism, and it needs no unusual
# events: any later data changes the last volatility.
#
# How much do the decisions matter for the results? We compare the cost-aware run's Sharpe
# ratio on the cut sample, using the full-data run and the cut-data run:

# %%
cut_costly = run_backtest(config, short_repo)
cut_days = cut_costly.portfolio_returns.dropna().index.intersection(
    costly_recipe.outputs["perc_return_agg"].dropna().index
)
cut_years = len(cut_days) / 256
rows = {}
for name, returns in [
    ("full-data run, restricted to the cut sample", costly_recipe.outputs["perc_return_agg"]),
    ("cut-data run", cut_costly.portfolio_returns),
]:
    stats = calculate_stats(returns.reindex(cut_days))
    rows[name] = {
        "Sharpe": stats["sharpe_ratio"],
        "rough standard error": float(np.sqrt((1 + stats["sharpe_ratio"] ** 2 / 2) / cut_years)),
    }
pd.DataFrame(rows).T.round(4)

# %% [markdown]
# The difference between the two Sharpe ratios is small next to the standard error, so on this
# sample the look-ahead does not show up as a flattering Sharpe ratio; what it does is make earlier
# decisions depend on later data, which a backtest meant to describe what was knowable at the time
# should avoid. The book's method keeps it, and so does `afts3`, as a documented choice (NOTE-015;
# the tests `test_cost_penalty_sees_final_vol` and `test_plain_optimiser_is_causal`). The same
# deflation divisor is also behind NOTE-001. To remove the look-ahead in your own copy you would
# divide by the volatility known on the date instead; we do not run that here.

# %% [markdown]
# ## Experiment: sensitivity to the two settings on a short sample
#
# How much do `cost_multiplier` and `tracking_error_buffer` matter? We run a grid on a short
# window of the data (prices from 2013 to 2018), so the numbers
# differ from the full-history table above (the volatility estimates, the covariance fits and
# the cost deflation all use only this window), and EUROSTX has prices only from the date printed
# below, so the common sample is shorter than the window. To compare runs we use the days on
# which all nine runs have a return, starting from the first date at which every instrument has a
# covariance estimate.

# %%
window_repo = Window(repo, start="2013-01-01", end="2018-12-31")
window_inputs = prepare_inputs(config, window_repo)
window_cov = covariance_matrices(
    {c: i.adjusted for c, i in window_inputs.items()},
    {c: i.current for c, i in window_inputs.items()},
    {c: i.vol for c, i in window_inputs.items()},
)
first_full = next(
    d for d, m in zip(window_cov.fit_dates, window_cov.matrices) if m.notna().all().all()
)
MULTIPLIERS, BUFFERS = [0, 50, 200], [0, 0.01, 0.03]
runs = {}
for m, b in itertools.product(MULTIPLIERS, BUFFERS):
    cfg = config.with_updates(
        position_management={"cost_multiplier": m, "tracking_error_buffer": b}
    )
    runs[(m, b)] = run_backtest(cfg, window_repo)
window_common = None
for result in runs.values():
    days_with_return = result.portfolio_returns.dropna().index
    days_with_return = days_with_return[days_with_return > first_full]
    window_common = (
        days_with_return if window_common is None else window_common.intersection(days_with_return)
    )
window_years = len(window_common) / 256
print("EUROSTX first price in the window:", window_inputs["EUROSTX"].adjusted.index[0].date())
print(
    "window sample:",
    window_common[0].date(),
    "to",
    window_common[-1].date(),
    "|",
    len(window_common),
    "days",
)

window_unit = {
    c: (
        deflated_cost_per_contract(window_inputs[c].vol, window_inputs[c].cost_per_contract)
        * window_inputs[c].fx
    ).dropna()
    for c in CODES
}
grid = {}
for (m, b), result in runs.items():
    trades = contracts_traded(result.traded_positions.loc[window_common[0] :])
    dollars = sum(
        float((trades[c] * align_to_index(window_unit[c], trades.index).fillna(0)).sum())
        for c in CODES
    )
    stats = calculate_stats(result.portfolio_returns.reindex(window_common))
    grid[(m, b)] = {
        "contracts traded": trades.sum().sum(),
        "cost per year (share of capital)": dollars / config.capital / window_years,
        "Sharpe": stats["sharpe_ratio"],
    }
grid = pd.DataFrame(grid).T
grid.index.names = ["cost_multiplier", "buffer"]
sharpe_se = float(np.sqrt((1 + grid["Sharpe"].mean() ** 2 / 2) / window_years))
print("rough standard error of a Sharpe ratio on this window:", round(sharpe_se, 3))
grid["contracts traded"].unstack().round(0)

# %% [markdown]
# Contracts traded, one row per `cost_multiplier` and one column per buffer. Read along a row to see
# the buffer's effect and down a column for the penalty's. The cost per year and the Sharpe ratio:

# %%
print("cost per year, share of capital")
print(grid["cost per year (share of capital)"].unstack().round(5))
print("\nSharpe ratio (common window sample)")
print(grid["Sharpe"].unstack().round(3))

# %% [markdown]
# The contract counts and costs fall as either setting rises; at the book's buffer of 0.01 the
# buffer alone removes little next to the penalty (compare the first two columns of each row), and a
# larger buffer removes more. The Sharpe ratios move by less than the standard error printed above,
# in no clear order, so the grid does not select a "best" pair. That is the honest reading of nine
# runs on a few years of four instruments: the settings trade tracking error for cost, and a
# backtest on one short history cannot say which trade-off pays. The book's pair (50 and 0.01) is
# one point on this grid, not a result of it.
#
# More to try:
#
# - Add a column for `tracking_error_buffer` 0.1 and a row for `cost_multiplier` 1000. What
#   happens to the contracts traded at the corner?
# - Start the window in 2010 instead of 2013. Do the contract counts keep their order?
# - In the toy history change the noise of A from 0.30 to 0.60. Which brake saves more contracts?
# - Cut the full data at another date in the NOTE-015 test (try 2016-12-31). Do the positions of the
#   plain optimiser change?

# %% [markdown]
# ## Pitfalls
#
# - **Units.** The cost penalty is a share of capital times a multiplier; the buffer is a yearly
#   tracking error. Neither is a number of contracts or dollars. Convert before comparing.
# - **The multiplier and the buffer are tuning constants.** The book's 50 and 0.01 come with no
#   derivation in the code, and nothing in this notebook estimates them. Treat the sensitivity
#   table as a picture of what they trade off.
# - **The buffer compares yesterday with the optimised portfolio**, not with the unrounded wanted
#   one, so a change in the wanted position that the search does not follow does not move it.
# - **Whole contracts after the factor.** A small factor on a one-contract trade rounds to
#   no trade, so right outside the buffer nothing happens.
# - **Look-ahead through costs** (NOTE-015). Backtests with the cost variant depend on the end of
#   the data; add data, and old positions can change.
# - **Four instruments, one history.** Differences of Sharpe ratios between settings are within
#   noise (NOTE-017: compare on one sample, and say how noisy it is).
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The **cost penalty** is `cost_multiplier` times the dollar cost of the trades from yesterday's
#   portfolio, as a share of capital; the search lowers tracking error plus penalty.
# - The **tracking-error buffer**: the tracking error of yesterday's weights against the
#   *optimised* weights sets an **adjustment factor** $f = \max((\text{TE}-B)/\text{TE}, 0)$; the
#   trade made is $f$ times the desired one, rounded to whole contracts.
# - Both brakes remove trades and raise the tracking error; their Sharpe effect on four instruments
#   is within noise.
# - **NOTE-015**: the cost penalty deflates costs by the final volatility, so decisions depend on
#   later data; the plain optimiser is causal, as the cut-data test shows.
#
# ## Glossary terms
#
# - **Cost penalty**, **Tracking-error buffer**, **Adjustment factor**.
# - **Tracking error (of a portfolio)**, **Cost per contract**, **Cost deflation**,
#   **Look-ahead (bias)**, **Common sample** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 25.
# - Previous: 06.2, *Dynamic optimisation*.
# - Next: [06.4](06_4_portfolio_risk.ipynb), *Portfolio risk with covariances, and Part VI wrap-up*.
