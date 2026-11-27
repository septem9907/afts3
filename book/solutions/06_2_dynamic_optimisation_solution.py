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
import sys

sys.path.insert(0, "..")

# %%
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 06.2 Dynamic optimisation: solutions
#
# Worked answers to the exercises in `06_2_dynamic_optimisation`. Try them yourself first!

# %%
import itertools

import numpy as np

from afts3.trading.optimisation import OptimisationInputs, greedy_weights, tracking_error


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


GRID_MAX = 5


def te_of(contracts, inputs: OptimisationInputs) -> float:
    """Tracking error of whole contracts (in the direction of the optimum)."""
    weights = np.asarray(contracts) * inputs.weight_per_contract * inputs.direction
    return tracking_error(weights, inputs.optimal_weights, inputs.covariance)


toy2 = make_toy((2.9, 1.2), (0.16, 0.52), (0.24, 0.18), 0.9)

# %% [markdown]
# ### Exercise 1: one tracking error

# %%
w_two_a = np.array([2 * toy2.weight_per_contract[0], 0.0])
gap = w_two_a - toy2.optimal_weights
te_hold_two_a = float(np.sqrt(gap @ toy2.covariance @ gap))
print(gap, te_hold_two_a)

# %%
_checks.check_close(
    te_hold_two_a, tracking_error(w_two_a, toy2.optimal_weights, toy2.covariance), "te_hold_two_a"
)

# %% [markdown]
# Both gaps are negative (short of A and of B), so the cross term adds to the error.

# %% [markdown]
# ### Exercise 2: one greedy step

# %%
candidates = [te_of(np.eye(2)[i], toy2) for i in range(2)]
first_step = int(np.argmin(candidates))
first_step_te = candidates[first_step]
print(candidates, first_step, first_step_te)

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


# %%
def my_greedy(inputs: OptimisationInputs) -> list[int]:
    contracts = np.zeros(len(inputs.direction))
    best = te_of(contracts, inputs)
    while True:
        trials = []
        for i in range(len(contracts)):
            trial = contracts.copy()
            trial[i] += 1
            trials.append((te_of(trial, inputs), i, trial))
        value, _, trial = min(trials, key=lambda t: (t[0], t[1]))
        if value >= best:
            return [int(x) for x in contracts]
        contracts, best = trial, value


greedy_contracts = my_greedy(toy2)
greedy_te = te_of(greedy_contracts, toy2)
grid = {k: te_of(k, toy2) for k in itertools.product(range(GRID_MAX + 1), repeat=2)}
brute_contracts = list(min(grid, key=grid.get))
brute_te = grid[tuple(brute_contracts)]
te_ratio = greedy_te / brute_te
print(greedy_contracts, greedy_te, brute_contracts, brute_te, te_ratio)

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
# The ratio is above 1: on this toy greedy ends at a portfolio with a larger tracking error than
# the best one on the grid. The best combination is still reachable after B is added first; greedy
# misses it because its second step adds B again (the bigger immediate gain), which overshoots,
# and it never takes a contract back. One toy, so it shows that greedy can lose, not how often.
