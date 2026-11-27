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
# # 06.3 Dynamic optimisation with costs and buffering: solutions
#
# Worked answers to the exercises in `06_3_costs_and_buffering`. Try them yourself first!

# %%
import numpy as np

from afts3.trading.optimisation import (
    OptimisationInputs,
    buffer_adjustment_factor,
    buffered_weights,
    cost_penalty,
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


toy2 = make_toy((3.4, 1.3), (1, 1), (0.20, 0.30), (0.16, 0.10), 0.8, (8, 14))

# %% [markdown]
# ### Exercise 1: a cost penalty

# %%
candidate = np.array([3.0, 0.0])  # contracts of A and B
trade_cost_dollars = abs(3 - 1) * 8 + abs(0 - 1) * 14  # 2 contracts of A, 1 of B
penalty = 50 * trade_cost_dollars / TOY_CAPITAL
print(trade_cost_dollars, penalty)

# %%
_cand_weights = candidate * toy2.weight_per_contract
_check_dollars = (
    cost_penalty(_cand_weights, toy2, 50) * TOY_CAPITAL / 50
)  # via weights, then back to dollars
_checks.check_close(trade_cost_dollars, _check_dollars, "trade_cost_dollars")
_checks.check_close(penalty, cost_penalty(_cand_weights, toy2, 50), "penalty")

# %% [markdown]
# Contracts first, dollars next, capital last: the cost in dollars divided by capital is a
# share of capital, and the multiplier scales it to the units of the tracking error. The search
# would add this number to the candidate's tracking error.

# %% [markdown]
# ### Exercise 2: the adjustment factor

# %%
optimised2 = np.array([3.0, 1.0]) * toy2.weight_per_contract
BUFFER2 = 0.03
te_prev = tracking_error(toy2.previous_weights, optimised2, toy2.covariance)
te_unrounded = tracking_error(toy2.previous_weights, toy2.optimal_weights, toy2.covariance)
factor = max((te_prev - BUFFER2) / te_prev, 0.0)
desired_a = 3 - 1  # contracts of A the search wants to add
new_a = 1 + round(factor * desired_a)
print(te_prev, te_unrounded, factor, new_a)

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
# The buffer compares yesterday with the optimised weights, so `te_prev` is the number that sets the
# factor; `te_unrounded` is larger here and would give a larger factor, which is why it matters
# which of the two the code uses. The factor is a little over a half, the desired trade of A is two
# contracts, and half of two rounds to one: the buffer lets one of the two trades through. B's
# desired trade is zero, so it stays at one contract.
