"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Dynamic optimisation of positions (chapter 25).

Rounding every position to whole contracts is poor when capital is small. The
optimiser instead looks for the whole-contract portfolio whose tracking error
against the unrounded optimal portfolio is smallest. Everything is measured in
*weights* (position value as a share of capital), so assets with very
different contract sizes can be compared. Optionally the search also pays a
cost penalty, and trades are buffered when the current portfolio already tracks
the optimum closely.

The search buys one contract at a time. It does not compute the tracking error again
for every contract it could buy: it keeps the variance and what one more contract of
each asset would add to it, and updates both after each purchase.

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
# Contracts the greedy search buys before it computes its running sums again from
# scratch, so that rounding cannot build up without limit.
REFRESH_STEPS = 256
# Rounding in those sums, as a share of the largest size their terms can have; see
# ``_rounding_noise``.
ROUNDING = 1e-12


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


def _extra_cost(
    trade: np.ndarray | float,
    step: np.ndarray | float,
    cost_per_weight: np.ndarray | float,
) -> np.ndarray | float:
    """How one more contract changes an asset's trading cost (one asset or all)."""
    return abs((trade + step) * cost_per_weight) - abs(trade * cost_per_weight)


def _best_in_full(
    assets: np.ndarray,
    weights: np.ndarray,
    step: np.ndarray,
    inputs: OptimisationInputs,
    cost_multiplier: float,
) -> int | None:
    """The asset whose next contract lowers the objective most, scored in full.

    Tries one more contract of each of ``assets`` in turn; the first wins ties.
    ``None`` when no contract gives a lower objective than ``weights``.
    """
    best_value = _objective(weights, inputs, cost_multiplier)
    best_asset = None
    for i in assets:
        candidate = weights.copy()
        candidate[i] += step[i]
        value = _objective(candidate, inputs, cost_multiplier)
        if value < best_value:
            best_value = value
            best_asset = i
    return best_asset


def _rounding_noise(
    inputs: OptimisationInputs,
    weights: np.ndarray,
    step: np.ndarray,
    cost_multiplier: float,
) -> tuple[float, float]:
    """How far rounding can move a variance and a cost penalty, until the next refresh.

    Each addition or multiplication is off by at most 1.1e-16 of its result. No result
    can be larger than the same formula with every term positive and as large as it can
    get, so that formula, times a small share, bounds the error. The share is
    ``ROUNDING``: in the worst case 256 purchases and 100 assets take about 2000
    roundings, 2e-13 in all, the rounding of a full calculation included.

    "As large as it can get" is ``size``: before the next refresh neither the gap
    (weights less optimal weights) nor the trade (weights less previous weights) of an
    asset can be larger. The result is infinite or NaN if an input is.
    """
    size = (
        np.abs(inputs.optimal_weights)
        + np.abs(inputs.previous_weights)
        + np.abs(weights)
        + REFRESH_STEPS * np.abs(step)
    )
    largest_variance = size.dot(np.abs(inputs.covariance)).dot(size)
    largest_penalty = abs(cost_multiplier) * size.dot(np.abs(inputs.cost_per_weight))
    return ROUNDING * largest_variance, ROUNDING * largest_penalty


def greedy_weights(
    inputs: OptimisationInputs, cost_multiplier: float = 0.0
) -> np.ndarray:
    """Greedy search for the best whole-contract weights.

    Start from zero weights. Each round tries adding one contract (in the
    direction of the optimal position) to each asset in turn and keeps the
    single step that lowers ``tracking_error + cost_penalty`` the most; the
    first asset wins ties. Stop when no step lowers it. With
    ``cost_multiplier`` 0 this is the plain chapter 25 algorithm.

    One more contract of asset ``i`` adds ``2 × step × (Σ gap)[i] + step² × Σ[i, i]``
    to the variance ``gap' Σ gap``. The search keeps these additions and updates them
    after each purchase, so it scores all assets together: one array operation per
    contract bought, not one tracking error per asset. Only candidates closer than
    rounding can decide are scored in full, so the contracts are those of the full
    calculation. Run time still grows with the number of contracts to buy, so a
    large capital is slow.

    AFTS: ch25 · original: chapter25.greedy_algo_across_integer_values and
    chapter25_with_costs_and_buffering.greedy_algo_across_integer_values_with_costs
    """
    previous, cost_per_weight = inputs.previous_weights, inputs.cost_per_weight
    step = inputs.weight_per_contract * inputs.direction
    weights = np.zeros(len(step))
    _objective(weights, inputs, cost_multiplier)  # raises if the inputs are unusable
    if not step.any():
        return weights  # nothing to buy

    # An infinite input gives NaN in the sums below, without numpy's warning. Step 3
    # then scores every asset in full: ``_objective`` raises, or warns where numpy does.
    with np.errstate(invalid="ignore", over="ignore"):
        # gap' Σ gap depends only on the symmetric part of Σ; an exactly symmetric Σ
        # (all that ``covariance_matrices`` produces) is left unchanged
        covariance = (inputs.covariance + inputs.covariance.T) / 2
        # row i: what buying one contract of asset i adds to ``extra_variance``
        variance_moves = 2 * np.outer(step, step) * covariance
    bought = 0
    while True:
        # 1. Refresh: now and then compute the running sums again from scratch
        if bought % REFRESH_STEPS == 0:
            with np.errstate(invalid="ignore", over="ignore"):
                gap = weights - inputs.optimal_weights
                covariance_gap = covariance.dot(gap)
                variance = gap.dot(covariance_gap)
                extra_variance = (
                    2 * step * covariance_gap + step**2 * covariance.diagonal()
                )
                extra_cost = cost_multiplier * _extra_cost(
                    weights - previous, step, cost_per_weight
                )
                variance_noise, cost_noise = _rounding_noise(
                    inputs, weights, step, cost_multiplier
                )

        # 2. Score all assets together: the variance after one more contract of each
        variances = variance + extra_variance
        smallest = min(variances.min(), variance)

        # 3. Decide: take a clear winner, stop, or score the close candidates in full
        if smallest > variance_noise and cost_noise < np.inf:
            # the objective less the trading cost so far, the same for every asset
            values = np.sqrt(variances) + extra_cost
            best = values.argmin()
            lowest, current = values[best], variance**0.5
            # an error e in a variance v changes its square root by at most e / √v;
            # two values are compared, so twice the error of one
            tolerance = 2 * (variance_noise / smallest**0.5 + cost_noise)
            if lowest > current + tolerance:
                return weights
            close = values <= lowest + tolerance
            clear = lowest < current - tolerance and np.count_nonzero(close) == 1
        else:
            # a variance near zero or below it, or an input that is not finite: let
            # ``tracking_error`` tell rounding from an error
            close = np.ones(len(step), dtype=bool)
            clear = False
        if not clear:
            best = _best_in_full(
                np.flatnonzero(close), weights, step, inputs, cost_multiplier
            )
            if best is None:
                return weights

        # 4. Buy one contract of the best asset and update the running sums
        weights[best] += step[best]
        variance = variances[best]
        extra_variance += variance_moves[best]
        extra_cost[best] = cost_multiplier * _extra_cost(
            weights[best] - previous[best], step[best], cost_per_weight[best]
        )
        bought += 1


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
