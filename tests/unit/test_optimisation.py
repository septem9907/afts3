import numpy as np
import pandas as pd
import pytest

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


def _inputs(
    optimal,
    per_contract,
    covariance,
    previous=None,
    cost_per_weight=None,
    direction=None,
) -> OptimisationInputs:
    optimal = np.array(optimal, dtype=float)
    per_contract = np.array(per_contract, dtype=float)
    n = len(optimal)
    return OptimisationInputs(
        optimal_weights=optimal,
        previous_weights=np.zeros(n) if previous is None else np.array(previous),
        weight_per_contract=per_contract,
        direction=np.sign(optimal) if direction is None else np.array(direction),
        cost_per_weight=(
            np.zeros(n) if cost_per_weight is None else np.array(cost_per_weight)
        ),
        covariance=np.array(covariance, dtype=float),
    )


def _one(optimal, per_contract=0.1, variance=0.04, **kwargs) -> OptimisationInputs:
    return _inputs([optimal], [per_contract], [[variance]], **kwargs)


def test_tracking_error_hand_value():
    cov = np.diag([0.04, 0.01])
    assert tracking_error(np.array([0.1, 0.0]), np.zeros(2), cov) == pytest.approx(0.02)


def test_tracking_error_rounding_tolerance():
    gap = np.array([1.0, 0.0])
    other = np.zeros(2)
    assert tracking_error(gap, other, np.diag([-1e-14, 1.0])) == 0.0
    with pytest.raises(ValueError, match="negative"):
        tracking_error(gap, other, np.diag([-1e-6, 1.0]))


@pytest.mark.parametrize("optimal, expected", [(0.24, 0.2), (0.26, 0.3), (-0.24, -0.2)])
def test_greedy_rounds_single_asset(optimal, expected):
    out = greedy_weights(_one(optimal))
    assert out == pytest.approx([expected])


def test_greedy_uses_correlated_substitute():
    cov = 0.2 * 0.2 * np.array([[1.0, 0.95], [0.95, 1.0]])
    inputs = _inputs([0.2, 0.05], [0.5, 0.05], cov)
    contracts = greedy_weights(inputs) / inputs.weight_per_contract
    assert np.round(contracts).tolist() == [0, 5]
    # plain rounding of the optimal positions (0.4 and 1 contracts) gives 0 and 1
    assert np.round(inputs.optimal_weights / inputs.weight_per_contract).tolist() == [
        0,
        1,
    ]


def test_greedy_stops_at_single_step_optimum():
    rng = np.random.default_rng(7)
    for _ in range(20):
        factor = rng.normal(size=(4, 4))
        covariance = factor @ factor.T * 0.01
        per_contract = rng.uniform(0.02, 0.4, size=4)
        optimal = rng.normal(size=4) * 0.5
        inputs = _inputs(optimal, per_contract, covariance)
        weights = greedy_weights(inputs)
        best = tracking_error(weights, inputs.optimal_weights, covariance)
        for i in range(4):
            step = per_contract[i] * inputs.direction[i]
            tried = weights.copy()
            tried[i] += step
            assert tracking_error(tried, inputs.optimal_weights, covariance) >= best


def test_greedy_first_asset_wins_ties():
    # two identical, highly correlated assets: one contract of either is the best
    # single step and equally good; the first in the given (config) order gets it
    cov = 0.04 * np.array([[1.0, 0.95], [0.95, 1.0]])
    inputs = _inputs([0.05, 0.05], [0.1, 0.1], cov)
    assert greedy_weights(inputs) == pytest.approx([0.1, 0.0])
    swapped = _inputs([0.05, 0.05], [0.1, 0.1], cov)
    assert greedy_weights(swapped).argmax() == 0


def test_cost_penalty_hand_value():
    inputs = _one(0.3, cost_per_weight=[0.001])
    assert cost_penalty(np.array([0.1]), inputs, 50.0) == pytest.approx(0.005)
    assert cost_penalty(np.array([0.1]), inputs, 0.0) == 0.0


def test_costs_prevent_marginal_trade():
    inputs = _one(0.26, previous=[0.2], cost_per_weight=[0.001])
    assert greedy_weights(inputs, cost_multiplier=0.0) == pytest.approx([0.3])
    assert greedy_weights(inputs, cost_multiplier=50.0) == pytest.approx([0.2])


def test_buffer_adjustment_factor():
    assert buffer_adjustment_factor(0.02, 0.01) == pytest.approx(0.5)
    assert buffer_adjustment_factor(0.01, 0.01) == 0.0
    assert buffer_adjustment_factor(0.0, 0.01) == 0.0
    assert buffer_adjustment_factor(0.02, 0.0) == 1.0


def test_buffered_weights_hand_value():
    inputs = _one(0.3, variance=0.01)
    # tracking error 0.03, factor 2/3: trade 0.2 = two contracts
    out = buffered_weights(np.array([0.3]), inputs, buffer=0.01)
    assert out == pytest.approx([0.2])


def test_small_tracking_error_keeps_previous():
    inputs = _one(0.12, variance=0.01, previous=[0.1])
    out = buffered_weights(np.array([0.2]), inputs, buffer=0.05)
    assert out.tolist() == [0.1]


def test_zero_buffer_is_no_buffering():
    cov = np.diag([0.04, 0.09])
    inputs = _inputs([0.3, -0.2], [0.1, 0.05], cov, previous=[0.1, 0.0])
    optimised = np.array([0.3, -0.2])
    out = buffered_weights(optimised, inputs, buffer=0.0)
    assert out == pytest.approx(optimised)


def _day(optimal, price=10.0, fx=1.0, unit_cost=1.0, previous=None, **kwargs):
    """Two-instrument day: weight per contract 0.1 each (capital 100)."""
    names = ["A", "B", "C"][: len(optimal)]
    n = len(names)
    cov = np.full((n, n), 0.3 * 0.04)
    np.fill_diagonal(cov, 0.04)

    def column(value):
        values = value if isinstance(value, list) else [value] * n
        return pd.Series(values, index=names, dtype=float)

    return optimise_positions(
        optimal=column(optimal),
        previous=column(0.0 if previous is None else previous),
        price=column(price),
        fx=column(fx),
        multiplier=column(1.0),
        unit_cost=column(unit_cost),
        covariance=pd.DataFrame(cov, index=names, columns=names),
        capital=100.0,
        **kwargs,
    )


def test_nan_optimal_only_affects_its_instrument():
    reference = _day([2.4, 1.2])
    out = _day([2.4, float("nan"), 1.2])
    assert out["B"] == 0.0
    # the others are optimised as if the instrument were not there
    assert out[["A", "C"]].tolist() == reference.tolist()
    assert out["A"] != 0 and out["C"] != 0


def test_negative_price_keeps_direction():
    # weight per contract is -0.1: the position keeps the sign of the optimum
    assert _day([2.4], price=[-10.0])["A"] == 2.0
    assert _day([-2.4], price=[-10.0])["A"] == -2.0
    mixed = _day([2.4, -2.4], price=[10.0, -10.0])
    assert mixed["A"] > 0 and mixed["B"] < 0


def test_zero_price_is_without_data():
    out = _day([2.4, 2.4], price=[10.0, 0.0])
    assert out["B"] == 0.0
    assert np.isfinite(out.to_numpy()).all()
    assert out["A"] != 0.0


def test_no_data_keeps_previous():
    out = _day([float("nan")] * 2, previous=[3.0, -2.0])
    assert out.tolist() == [3.0, -2.0]


def test_missing_covariance_gives_zero():
    names = ["A", "B"]
    cov = pd.DataFrame([[0.04, np.nan], [np.nan, np.nan]], index=names, columns=names)
    ones = pd.Series([1.0, 1.0], index=names)
    out = optimise_positions(
        optimal=pd.Series([2.4, 2.4], index=names),
        previous=pd.Series([0.0, 5.0], index=names),
        price=ones * 10,
        fx=ones,
        multiplier=ones,
        unit_cost=ones,
        covariance=cov,
        capital=100.0,
    )
    assert out.tolist() == [2.0, 0.0]


# ---- the path over dates ----------------------------------------------------

DATES = pd.bdate_range("2024-01-01", periods=12)


def _path(optimal_values, buffer=0.0, cost_multiplier=0.0, dates=DATES):
    names = ["A", "B"]
    cov = pd.DataFrame([[0.04, 0.012], [0.012, 0.04]], index=names, columns=names)

    def series(values):
        return pd.Series(values, index=DATES, dtype=float)

    optimal = {n: series(optimal_values) for n in names}
    constant = {n: series(10.0) for n in names}
    return optimise_position_path(
        optimal=optimal,
        prices=constant,
        fx={n: series(1.0) for n in names},
        unit_costs={n: series(1.0) for n in names},
        multipliers={n: 1.0 for n in names},
        dates=dates,
        covariance_before=lambda date: cov,
        capital=100.0,
        cost_multiplier=cost_multiplier,
        tracking_error_buffer=buffer,
    )


def test_path_uses_only_earlier_data():
    flat = [0.0] * 6 + [4.0] * 6
    base = _path(flat)
    assert base.index.equals(DATES)
    assert list(base.columns) == ["A", "B"]
    # the jump is on index 6: it first shows on the next date
    assert (base.iloc[:7] == 0).all().all()
    assert (base.iloc[7:] != 0).all().all()
    # changing values on or after the jump date leaves earlier positions alone
    changed = _path([0.0] * 6 + [-3.0] * 6)
    assert changed.iloc[:7].equals(base.iloc[:7])
    assert not changed.iloc[7:].equals(base.iloc[7:])


def test_path_positions_are_whole_contracts():
    rng = np.random.default_rng(3)
    out = _path(rng.normal(size=12) * 3, buffer=0.01, cost_multiplier=50.0)
    values = out.to_numpy()
    assert (values == np.round(values)).all()
    assert not (np.signbit(values) & (values == 0)).any()


def test_path_feeds_previous_positions():
    # 4 contracts wanted: from zero the buffered path trades only part of it
    optimal = [0.0, 4.0, 4.0, 4.0, 2.4, 2.4] + [2.4] * 6
    buffered = _path(optimal, buffer=0.05)
    plain = _path(optimal)
    first = buffered["A"][buffered["A"] != 0].iloc[0]
    assert first == 2.0
    assert plain["A"].max() > first
    # when the target falls back to 2.4 (two contracts) the held 2 are kept;
    # starting each day from zero would give 0
    assert buffered["A"].iloc[-1] == 2.0
