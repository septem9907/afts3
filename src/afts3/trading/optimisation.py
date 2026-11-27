"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Dynamic optimisation of positions (chapter 25).

Rounding every position to whole contracts is poor when capital is small. The
optimiser instead looks for the whole-contract portfolio whose tracking error
against the unrounded optimal portfolio is smallest. Everything is measured in
*weights* (position value as a share of capital), so assets with very
different contract sizes can be compared. Optionally the search also pays a
cost penalty, and trades are buffered when the current portfolio already tracks
the optimum closely.

Inside the loops the numbers are plain numpy arrays, one entry per asset with
data on that date, always in the same order (the order of the configuration).
"""  # noqa: E501

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from afts3.risk.sizing import weight_per_contract
from afts3.timeseries import values_before

# A tracking-error variance this close below zero is rounding noise (a gap that
# is zero up to float error, a nearly singular covariance); below it is a bug.
VARIANCE_TOLERANCE = 1e-12


@dataclass(frozen=True, eq=False)
class OptimisationInputs:
    """Everything the search needs for one date, for the assets with data.

    All arrays have one entry per asset, in one fixed order; ``covariance`` is
    the matching square matrix. ``direction`` is the sign of the optimal
    *position* in contracts (BUG-024), and ``cost_per_weight`` is the cost of
    one contract in base currency, as a share of capital, per unit of weight.

    AFTS: ch25 · original: chapter25objects_and_functions.dataForSinglePeriodWithWeightsAsNp
    """  # noqa: E501

    optimal_weights: np.ndarray
    previous_weights: np.ndarray
    weight_per_contract: np.ndarray
    direction: np.ndarray
    cost_per_weight: np.ndarray
    covariance: np.ndarray


def tracking_error(
    weights: np.ndarray, other: np.ndarray, covariance: np.ndarray
) -> float:
    """Standard deviation of the gap between two weight vectors.

    ``sqrt(gap' Σ gap)``. A variance between ``-1e-12`` and zero is rounding
    noise and counts as zero; a more negative one raises ``ValueError``, and so
    does a variance that is not finite (a covariance or weight is missing), which
    must never end as a silent all-zero portfolio.

    AFTS: ch25 · original: chapter25.evaluate_tracking_error_for_weights
    """
    gap = weights - other
    variance = float(gap.dot(covariance).dot(gap))
    if not np.isfinite(variance):
        raise ValueError(
            "tracking-error variance is not finite: a covariance or weight is missing"
        )
    if variance < -VARIANCE_TOLERANCE:
        raise ValueError(f"negative tracking-error variance {variance:.3g}")
    if variance < 0:
        return 0.0
    return variance**0.5


def cost_penalty(
    weights: np.ndarray, inputs: OptimisationInputs, cost_multiplier: float
) -> float:
    """``cost_multiplier × Σ |(weights − previous) × cost_per_weight|``.

    AFTS: ch25 · original: chapter25_with_costs_and_buffering.calculate_cost_penalty
    """
    trades = weights - inputs.previous_weights
    return cost_multiplier * float(np.sum(np.abs(trades * inputs.cost_per_weight)))


def _objective(
    weights: np.ndarray, inputs: OptimisationInputs, cost_multiplier: float
) -> float:
    """Tracking error against the optimum plus the cost penalty."""
    error = tracking_error(weights, inputs.optimal_weights, inputs.covariance)
    return error + cost_penalty(weights, inputs, cost_multiplier)


def greedy_weights(
    inputs: OptimisationInputs, cost_multiplier: float = 0.0
) -> np.ndarray:
    """Greedy search for the best whole-contract weights.

    Start from zero weights. Each round tries adding one contract (in the
    direction of the optimal position) to each asset in turn and keeps the
    single step that lowers ``tracking_error + cost_penalty`` the most; the
    first asset wins ties. Stop when no step lowers it. With
    ``cost_multiplier`` 0 this is the plain chapter 25 algorithm. Run time grows
    with the number of contracts to buy (one contract per step, each step tries
    every asset), so a large capital is slow.

    AFTS: ch25 · original: chapter25.greedy_algo_across_integer_values and
    chapter25_with_costs_and_buffering.greedy_algo_across_integer_values_with_costs
    """
    step = inputs.weight_per_contract * inputs.direction
    weights = np.zeros(len(step))
    best_value = _objective(weights, inputs, cost_multiplier)
    while True:
        best_candidate = None
        for i in range(len(step)):
            candidate = weights.copy()
            candidate[i] += step[i]
            value = _objective(candidate, inputs, cost_multiplier)
            if value < best_value:
                best_value = value
                best_candidate = candidate
        if best_candidate is None:
            return weights
        weights = best_candidate


def buffer_adjustment_factor(tracking_error: float, buffer: float) -> float:
    """Share of the desired trades to make: 0 inside the buffer, up to 1.

    AFTS: ch25 · original:
    chapter25_with_costs_and_buffering.calculate_adjustment_factor_given_tracking_error
    """
    if tracking_error <= 0:
        return 0.0
    return max((tracking_error - buffer) / tracking_error, 0.0)


def buffered_weights(
    optimised: np.ndarray, inputs: OptimisationInputs, buffer: float
) -> np.ndarray:
    """Move from the previous weights towards ``optimised`` only if worthwhile.

    The tracking error of the previous weights against the *optimised* ones
    sets the factor. Factor 0 keeps the previous weights; otherwise the trades
    are scaled by the factor and rounded to whole contracts.

    AFTS: ch25 · original:
    chapter25_with_costs_and_buffering.calculate_optimised_weights_with_buffering
    """
    previous = inputs.previous_weights
    error = tracking_error(previous, optimised, inputs.covariance)
    factor = buffer_adjustment_factor(error, buffer)
    if factor <= 0:
        return previous
    per_contract = inputs.weight_per_contract
    trades = np.round(factor * (optimised - previous) / per_contract)
    return previous + trades * per_contract


def _check_settings(
    capital: float,
    multipliers: np.ndarray,
    cost_multiplier: float,
    tracking_error_buffer: float,
) -> None:
    """Raise ``ValueError`` naming the setting that cannot work."""
    if not (np.isfinite(capital) and capital > 0):
        raise ValueError(f"capital must be finite and positive, got {capital}")
    if not (np.isfinite(multipliers).all() and (multipliers > 0).all()):
        raise ValueError("multiplier must be finite and positive for every instrument")
    for name, value in (
        ("cost_multiplier", cost_multiplier),
        ("tracking_error_buffer", tracking_error_buffer),
    ):
        if not (np.isfinite(value) and value >= 0):
            raise ValueError(f"{name} must be finite and not negative, got {value}")


def _check_labels(argument: str, labels: pd.Index, names: list[str]) -> None:
    """Raise ``ValueError`` if an instrument is missing from ``labels``."""
    missing = [name for name in names if name not in labels]
    if missing:
        raise ValueError(f"{argument}: missing instruments {missing}")


def _optimise_arrays(
    optimal: np.ndarray,
    previous: np.ndarray,
    price: np.ndarray,
    fx: np.ndarray,
    multiplier: np.ndarray,
    unit_cost: np.ndarray,
    covariance: np.ndarray,
    capital: float,
    cost_multiplier: float,
    tracking_error_buffer: float,
) -> np.ndarray:
    """One date on plain arrays (one entry per instrument); see optimise_positions."""
    has_data = (
        np.isfinite(optimal)
        & np.isfinite(price)
        & (price != 0)
        & np.isfinite(fx)
        & (fx != 0)
        & np.isfinite(unit_cost)
        & np.isfinite(np.diagonal(covariance))
    )
    chosen = np.flatnonzero(has_data)
    if len(chosen) == 0:
        return previous.copy()

    per_contract = weight_per_contract(
        price[chosen], fx[chosen], multiplier[chosen], capital
    )
    inputs = OptimisationInputs(
        optimal_weights=optimal[chosen] * per_contract,
        previous_weights=previous[chosen] * per_contract,
        weight_per_contract=per_contract,
        direction=np.sign(optimal[chosen]),
        cost_per_weight=unit_cost[chosen] / capital / per_contract,
        covariance=covariance[np.ix_(chosen, chosen)],
    )
    weights = greedy_weights(inputs, cost_multiplier)
    if tracking_error_buffer > 0:
        weights = buffered_weights(weights, inputs, tracking_error_buffer)

    # whole contracts: removes float dust; "+ 0.0" turns -0.0 into 0.0
    contracts = np.round(weights / per_contract) + 0.0
    result = np.zeros(len(optimal))
    result[chosen] = contracts
    return result


def optimise_positions(
    optimal: pd.Series,
    previous: pd.Series,
    price: pd.Series,
    fx: pd.Series,
    multiplier: pd.Series,
    unit_cost: pd.Series,
    covariance: pd.DataFrame,
    capital: float,
    cost_multiplier: float = 0.0,
    tracking_error_buffer: float = 0.0,
) -> pd.Series:
    """Whole-contract positions for one date.

    Every argument is indexed by instrument in configuration order;
    ``unit_cost`` is the cost per contract in base currency. An instrument has
    data when its optimal position, price (non-zero), FX rate (non-zero) and
    unit cost are finite and its covariance diagonal is finite. Instruments without
    data get 0 (BUG-023: this includes a missing optimal position); if none has data
    the previous positions are returned unchanged. Parameters 0 give the
    plain chapter 25 algorithm; ``cost_multiplier`` 50 and
    ``tracking_error_buffer`` 0.01 give the chapter 25 variant with costs and
    buffering.

    Raises ``ValueError`` for a setting that cannot work (capital, a multiplier,
    ``cost_multiplier`` or ``tracking_error_buffer``), a non-finite ``previous``,
    an instrument missing from any argument, or a covariance that is missing
    between two instruments with data. The engine never passes the last one:
    ``covariance_from_correlation`` gives such a pair 0 (BUG-026); a direct call
    with a NaN pair still raises.

    AFTS: ch25 · original: chapter25.optimisation_for_single_period
    """
    names = list(optimal.index)
    for argument, series in (
        ("previous", previous),
        ("price", price),
        ("fx", fx),
        ("multiplier", multiplier),
        ("unit_cost", unit_cost),
    ):
        _check_labels(argument, series.index, names)
    _check_labels("covariance (rows)", covariance.index, names)
    _check_labels("covariance (columns)", covariance.columns, names)
    _check_settings(
        capital,
        multiplier.reindex(names).to_numpy(dtype=float),
        cost_multiplier,
        tracking_error_buffer,
    )
    if not np.isfinite(previous.reindex(names).to_numpy(dtype=float)).all():
        raise ValueError("previous positions must be finite")
    result = _optimise_arrays(
        optimal.to_numpy(dtype=float),
        previous.reindex(names).to_numpy(dtype=float),
        price.reindex(names).to_numpy(dtype=float),
        fx.reindex(names).to_numpy(dtype=float),
        multiplier.reindex(names).to_numpy(dtype=float),
        unit_cost.reindex(names).to_numpy(dtype=float),
        covariance.reindex(index=names, columns=names).to_numpy(dtype=float),
        capital,
        cost_multiplier,
        tracking_error_buffer,
    )
    return pd.Series(result, index=names)


def optimise_position_path(
    optimal: Mapping[str, pd.Series],
    prices: Mapping[str, pd.Series],
    fx: Mapping[str, pd.Series],
    unit_costs: Mapping[str, pd.Series],
    multipliers: Mapping[str, float],
    dates: pd.DatetimeIndex,
    covariance_before: Callable[[pd.Timestamp], pd.DataFrame],
    capital: float,
    cost_multiplier: float = 0.0,
    tracking_error_buffer: float = 0.0,
) -> pd.DataFrame:
    """Optimised positions on every date, each day starting from the last.

    ``optimal``, ``prices``, ``fx`` and ``unit_costs`` map instrument codes to
    series; the columns of the result follow the order of ``optimal``. Each
    input is read as the last value strictly before the date (NOTE-013), so
    the position labelled ``t`` uses only data before ``t``. The series are
    read once up front; ``covariance_before(date)`` gives that date's
    covariance matrix. ``ValueError`` as for ``optimise_positions``: a setting
    that cannot work, an instrument missing from a mapping or a matrix, or
    ``dates`` that are not in increasing order.

    AFTS: ch25 · original: chapter25.dynamically_optimise_positions
    """
    if not dates.is_monotonic_increasing:
        raise ValueError("dates must be monotonic increasing")
    names = list(optimal)
    for argument, mapping in (
        ("prices", prices),
        ("fx", fx),
        ("unit_costs", unit_costs),
        ("multipliers", multipliers),
    ):
        _check_labels(argument, pd.Index(list(mapping)), names)
    multiplier = np.array([multipliers[name] for name in names], dtype=float)
    _check_settings(capital, multiplier, cost_multiplier, tracking_error_buffer)

    def read(series: Mapping[str, pd.Series]) -> np.ndarray:
        columns = [values_before(series[name], dates).to_numpy() for name in names]
        return np.column_stack(columns)

    optimal_grid, price_grid = read(optimal), read(prices)
    fx_grid, cost_grid = read(fx), read(unit_costs)

    positions = np.zeros((len(dates), len(names)))
    previous = np.zeros(len(names))
    last_matrix = None
    covariance = np.empty((0, 0))
    for t, date in enumerate(dates):
        matrix = covariance_before(date)
        if matrix is not last_matrix:  # matrices change weekly: convert once
            _check_labels("covariance (rows)", matrix.index, names)
            _check_labels("covariance (columns)", matrix.columns, names)
            covariance = matrix.reindex(index=names, columns=names).to_numpy(float)
            last_matrix = matrix
        previous = _optimise_arrays(
            optimal_grid[t],
            previous,
            price_grid[t],
            fx_grid[t],
            multiplier,
            cost_grid[t],
            covariance,
            capital,
            cost_multiplier,
            tracking_error_buffer,
        )
        positions[t] = previous
    return pd.DataFrame(positions, index=dates, columns=names)
