"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

The chapter 25 greedy search written the plain way, as a reference for tests.

``reference_greedy_weights`` computes the whole tracking error and the whole cost
penalty again for every contract it tries. That is slow and easy to check by eye.
``afts3.trading.optimisation.greedy_weights`` must buy exactly the same contracts.
The formulas are written out here, not imported, so that a mistake in the library
cannot also change the reference.
"""  # noqa: E501

import numpy as np

from afts3.trading.optimisation import OptimisationInputs


def reference_objective(
    weights: np.ndarray, inputs: OptimisationInputs, cost_multiplier: float
) -> float:
    """``sqrt(gap' Σ gap) + cost_multiplier × Σ |trade × cost_per_weight|``.

    AFTS: ch25 · original: chapter25_with_costs_and_buffering.evaluate_with_costs_and_buffering
    """  # noqa: E501
    gap = weights - inputs.optimal_weights
    variance = float(gap.dot(inputs.covariance).dot(gap))
    if not np.isfinite(variance):
        raise ValueError(
            "tracking-error variance is not finite: a covariance or weight is missing"
        )
    if variance < -1e-12:
        raise ValueError(f"negative tracking-error variance {variance:.3g}")
    error = 0.0 if variance < 0 else variance**0.5
    trades = weights - inputs.previous_weights
    penalty = float(np.sum(np.abs(trades * inputs.cost_per_weight)))
    return error + cost_multiplier * penalty


def reference_greedy_weights(
    inputs: OptimisationInputs, cost_multiplier: float = 0.0
) -> np.ndarray:
    """Greedy search from zero: each round keeps the best single contract.

    The first asset wins ties; the search stops when no contract lowers the
    objective.

    AFTS: ch25 · original: chapter25.greedy_algo_across_integer_values and
    chapter25_with_costs_and_buffering.greedy_algo_across_integer_values_with_costs
    """
    step = inputs.weight_per_contract * inputs.direction
    weights = np.zeros(len(step))
    best_value = reference_objective(weights, inputs, cost_multiplier)
    while True:
        best_candidate = None
        for i in range(len(step)):
            candidate = weights.copy()
            candidate[i] += step[i]
            value = reference_objective(candidate, inputs, cost_multiplier)
            if value < best_value:
                best_value = value
                best_candidate = candidate
        if best_candidate is None:
            return weights
        weights = best_candidate
