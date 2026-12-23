from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from afts3.trading.optimisation import (
    REFRESH_STEPS,
    OptimisationInputs,
    _extra_cost,
    _objective,
    buffer_adjustment_factor,
    buffered_weights,
    cost_penalty,
    greedy_weights,
    optimise_position_path,
    optimise_positions,
    tracking_error,
)
from tests.reference_greedy import reference_greedy_weights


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


def _random_correlation(rng: np.random.Generator, n: int) -> np.ndarray:
    """A random correlation matrix with a few common factors, exactly symmetric."""
    factors = rng.normal(size=(n, max(1, n // 2)))
    covariance = factors @ factors.T + np.diag(rng.uniform(0.2, 2.0, size=n))
    vol = np.sqrt(np.diag(covariance))
    correlation = covariance / np.outer(vol, vol)
    correlation = (correlation + correlation.T) / 2
    np.fill_diagonal(correlation, 1.0)
    return correlation


def _random_case(seed: int, n: int, cost_multiplier: float) -> OptimisationInputs:
    """Vols 5% to 40%, contract weights from 0.1% to 10%, long and short."""
    rng = np.random.default_rng([seed, n, int(cost_multiplier)])
    vol = rng.uniform(0.05, 0.40, size=n)
    per_contract = np.exp(rng.uniform(np.log(0.001), np.log(0.1), size=n))
    optimal = rng.normal(0.0, 0.8 / np.sqrt(n), size=n)
    previous = cost = None
    if cost_multiplier:
        held = np.round(optimal / per_contract * rng.uniform(0.3, 1.6, size=n))
        previous = held * per_contract
        cost = np.exp(rng.uniform(np.log(1e-6), np.log(1e-3), size=n))
    return _inputs(
        optimal,
        per_contract,
        _random_correlation(rng, n) * np.outer(vol, vol),
        previous=previous,
        cost_per_weight=cost,
    )


def _contracts(weights: np.ndarray, inputs: OptimisationInputs) -> list[float]:
    return np.round(weights / inputs.weight_per_contract).tolist()


def _assert_matches_reference(
    inputs: OptimisationInputs, cost_multiplier: float
) -> int:
    """Both searches buy the same whole contracts; return how many they bought."""
    expected = reference_greedy_weights(inputs, cost_multiplier)
    actual = greedy_weights(inputs, cost_multiplier)
    assert _contracts(actual, inputs) == _contracts(expected, inputs)
    return int(np.abs(_contracts(expected, inputs)).sum())


@pytest.mark.parametrize("cost_multiplier", [0.0, 50.0])
@pytest.mark.parametrize("n", [2, 5, 10, 30])
def test_greedy_matches_the_reference_search(n, cost_multiplier):
    # 8 x 25 = 200 random cases
    bought = [
        _assert_matches_reference(
            _random_case(seed, n, cost_multiplier), cost_multiplier
        )
        for seed in range(25)
    ]
    # some searches are long enough to recompute the running sums on the way
    assert max(bought) > REFRESH_STEPS
    assert min(bought) >= 1


def _tied_case(kind: str, seed: int, n: int) -> OptimisationInputs:
    """A case in which candidates tie, so rounding decides in the reference."""
    rng = np.random.default_rng([seed, n])
    vol = rng.uniform(0.05, 0.40, size=n)
    per_contract = np.exp(rng.uniform(np.log(0.01), np.log(0.1), size=n))
    contracts = rng.integers(0, 8, size=n) * rng.choice([-1.0, 1.0], size=n)
    correlation = np.eye(n)
    if kind.startswith("half"):  # one contract more or less is equally good
        contracts = contracts + 0.5
    if kind.endswith("correlated"):
        correlation = _random_correlation(rng, n)
    if kind == "twins":  # every asset twice: equal rows, equal optimum
        first = np.arange(n) // 2
        correlation = np.where(first[:, None] == first, 0.95, 0.0)
        np.fill_diagonal(correlation, 1.0)
        vol, per_contract = vol[first], per_contract[first]
        contracts = contracts[first] + 0.3
    if kind == "perfect":  # any asset can stand in for any other
        correlation = np.ones((n, n))
        vol, per_contract = np.full(n, vol[0]), np.full(n, per_contract[0])
    return _inputs(
        contracts * per_contract,
        per_contract,
        correlation * np.outer(vol, vol),
    )


@pytest.mark.parametrize(
    "kind",
    ["half", "half correlated", "whole", "whole correlated", "twins", "perfect"],
)
def test_greedy_breaks_ties_as_the_reference_search(kind):
    for n in (2, 5, 10):
        for seed in range(20):
            _assert_matches_reference(_tied_case(kind, seed, n), 0.0)


def _cost_equals_risk(
    wanted: int, previous: int, vol: float, multiplier: float = 1.0
) -> OptimisationInputs:
    """One asset; towards ``previous`` a contract saves the cost it adds in risk.

    Up to ``wanted`` contracts each one lowers the tracking error by 0.1 x vol, and
    beyond it raises it by as much. The trading cost per contract is also 0.1 x vol.
    """
    return _inputs(
        [wanted * 0.1],
        [0.1],
        [[vol**2]],
        previous=[previous * 0.1],
        cost_per_weight=[vol / multiplier],
    )


@pytest.mark.parametrize("multiplier", [1.0, 50.0])
def test_greedy_breaks_ties_between_cost_and_risk_as_the_reference_search(multiplier):
    # buying one more contract or stopping is equally good in many of these cases
    for vol in (0.1, 0.2):
        for wanted in range(1, 13):
            for previous in range(0, 25, 3):
                inputs = _cost_equals_risk(wanted, previous, vol, multiplier)
                _assert_matches_reference(inputs, multiplier)


def test_greedy_at_the_optimum_allows_for_rounding_in_the_current_variance():
    # at 11 contracts the tracking error is zero up to rounding, and the next contract
    # costs in risk what it saves in trading cost: the current variance decides how
    # large the rounding can be, not only the variances of the candidates
    _assert_matches_reference(_cost_equals_risk(11, 33, vol=0.2), 1.0)


def test_greedy_allows_for_the_rounding_of_an_idle_holding_with_a_large_cost():
    # closing the second asset's holding costs 1e15. Next to that number the tracking
    # error is lost in rounding, although no candidate trades that asset
    inputs = _inputs(
        [0.31, 0.0],
        [0.1, 0.1],
        0.04 * np.eye(2),
        previous=[0.0, 1.0],
        cost_per_weight=[0.0, 1e15],
    )
    _assert_matches_reference(inputs, 1.0)


def test_greedy_allows_for_the_rounding_of_a_large_cost():
    # the second asset's holding costs 1e15 to close. Next to that number a tracking
    # error of 0.06 is lost in rounding, so in the full sum no contract is better
    inputs = _inputs(
        [0.31, 0.0],
        [0.1, 0.1],
        0.04 * np.eye(2),
        previous=[0.0, 1e12],
        cost_per_weight=[0.0, 1e3],
    )
    assert _assert_matches_reference(inputs, 1.0) == 0
    assert _contracts(greedy_weights(inputs, 0.0), inputs) == [3, 0]


def test_greedy_buys_nothing_when_the_cost_penalty_overflows():
    # the penalty is infinite with or without one more contract: none is better
    inputs = _inputs(
        [0.35, 0.75],
        [0.1, 0.1],
        0.04 * np.eye(2),
        previous=[0.0, 0.6],
        cost_per_weight=[1e9, 1e9],
    )
    assert cost_penalty(np.zeros(2), inputs, 1e300) == float("inf")
    assert _assert_matches_reference(inputs, 1e300) == 0


def test_greedy_identical_assets_first_wins():
    # two assets with equal rows: they tie in every round, and the first in the
    # given order gets the odd contract
    cov = 0.04 * np.array([[1.0, 0.5], [0.5, 1.0]])
    for wanted, expected in ((0.05, [1, 0]), (0.15, [2, 1]), (0.25, [3, 2])):
        inputs = _inputs([wanted, wanted], [0.1, 0.1], cov)
        assert _contracts(greedy_weights(inputs), inputs) == expected
        assert _contracts(reference_greedy_weights(inputs), inputs) == expected


def test_greedy_stops_at_an_exact_tie_with_the_current_weights():
    # half a contract is wanted: 0 and 1 contract are equally good, so none is bought
    inputs = _one(0.5, per_contract=1.0, variance=0.25)
    assert greedy_weights(inputs).tolist() == [0.0]
    assert reference_greedy_weights(inputs).tolist() == [0.0]


def test_greedy_does_not_buy_an_asset_without_direction():
    # its step is zero: one "contract" more changes nothing, so it never helps
    cov = 0.04 * np.array([[1.0, 0.3], [0.3, 1.0]])
    inputs = _inputs([0.0, 0.31], [0.1, 0.1], cov)
    assert _contracts(greedy_weights(inputs), inputs) == [0, 3]
    nothing_wanted = _inputs([0.0, 0.0], [0.1, 0.1], cov)
    assert greedy_weights(nothing_wanted).tolist() == [0.0, 0.0]


def test_greedy_with_nothing_to_buy_still_checks_its_inputs():
    no_assets = _inputs([], [], np.zeros((0, 0)))
    missing_pair = np.array([[0.04, np.nan], [np.nan, 0.04]])
    no_direction = _inputs([0.3, 0.2], [0.1, 0.1], missing_pair, direction=[0.0, 0.0])
    for search in (reference_greedy_weights, greedy_weights):
        assert search(no_assets).tolist() == []
        with pytest.raises(ValueError, match="variance is not finite"):
            search(no_direction)


def test_greedy_accepts_a_covariance_that_is_not_symmetric():
    # only gap' Σ gap counts: the two off-diagonal entries act through their mean
    cov = 0.04 * np.array([[1.0, 0.9], [0.1, 1.0]])
    mean = 0.04 * np.array([[1.0, 0.5], [0.5, 1.0]])
    for wanted in ([0.75, 0.32], [0.21, -0.84], [0.44, 1.37]):
        lopsided = _inputs(wanted, [0.1, 0.03], cov)
        bought = _contracts(greedy_weights(lopsided), lopsided)
        assert bought == _contracts(reference_greedy_weights(lopsided), lopsided)
        even = _inputs(wanted, [0.1, 0.03], mean)
        assert bought == _contracts(greedy_weights(even), even)


def test_greedy_scores_few_candidates_in_full(monkeypatch):
    # only candidates that rounding could reorder are scored with the whole formula;
    # if many were, the contracts would still be right but the search slow
    calls = []

    def counted(*args):
        calls.append(args)
        return _objective(*args)

    monkeypatch.setattr("afts3.trading.optimisation._objective", counted)
    inputs = _random_case(seed=1, n=10, cost_multiplier=50.0)
    bought = np.abs(_contracts(greedy_weights(inputs, 50.0), inputs)).sum()
    assert bought > 100
    assert 1 <= len(calls) <= bought / 10


def test_greedy_recomputes_its_running_sums(monkeypatch):
    # the bound on rounding holds for REFRESH_STEPS contracts, so the sums must be
    # computed from scratch that often: then the cost changes of all assets at once
    recomputed = []

    def counted(trade, step, cost_per_weight):
        if np.ndim(trade) == 1:
            recomputed.append(len(trade))
        return _extra_cost(trade, step, cost_per_weight)

    monkeypatch.setattr("afts3.trading.optimisation._extra_cost", counted)
    inputs = _random_case(seed=1, n=10, cost_multiplier=50.0)
    bought = int(np.abs(_contracts(greedy_weights(inputs, 50.0), inputs)).sum())
    assert bought > 2 * REFRESH_STEPS
    assert len(recomputed) == 1 + bought // REFRESH_STEPS


NOT_FINITE = [float("nan"), float("inf"), float("-inf")]


def _broken(
    field: str, position: int | tuple[int, int], value: float
) -> OptimisationInputs:
    """A good three-asset case with one number of one input replaced."""
    good = _random_case(seed=1, n=3, cost_multiplier=50.0)
    array = getattr(good, field).copy()
    array[position] = value
    return replace(good, **{field: array})


NOT_FINITE_VARIANCE = [
    pytest.param(
        _broken(field, position, value),
        "is not finite",
        id=f"{field}-{position}-{value}",
    )
    for value in NOT_FINITE
    for field, position in (
        ("optimal_weights", 1),
        ("weight_per_contract", 2),
        ("direction", 2),
        ("covariance", (1, 1)),
        ("covariance", (0, 2)),
    )
]
# A correlation of 2 is impossible. At zero weights the variance is still positive
# (0.0013); it turns negative for a candidate of the second round.
IMPOSSIBLE = _inputs(
    [0.3, 0.05], [0.1, 0.1], 0.04 * np.array([[1.0, -2.0], [-2.0, 1.0]])
)


@pytest.mark.parametrize(
    "inputs, message",
    [
        *NOT_FINITE_VARIANCE,
        pytest.param(IMPOSSIBLE, "negative tracking-error variance", id="negative"),
    ],
)
def test_greedy_refuses_a_non_finite_or_negative_variance(inputs, message):
    for multiplier in (0.0, 50.0):
        with pytest.raises(ValueError, match=message) as expected:
            reference_greedy_weights(inputs, multiplier)
        with pytest.raises(ValueError, match=message) as raised:
            greedy_weights(inputs, multiplier)
        assert str(raised.value) == str(expected.value)


def test_greedy_warns_about_an_infinite_cost():
    # zero trades times an infinite cost is not a number: numpy's warning is the only
    # sign of it, because the result is an ordinary portfolio of zeros
    inputs = _inputs([0.3], [0.1], [[0.04]], cost_per_weight=[float("inf")])
    for search in (reference_greedy_weights, greedy_weights):
        with pytest.warns(RuntimeWarning, match="invalid value"):
            assert search(inputs, 50.0).tolist() == [0.0]


@pytest.mark.parametrize("value", NOT_FINITE)
@pytest.mark.parametrize("field", ["cost_per_weight", "previous_weights"])
def test_greedy_buys_nothing_when_the_cost_is_unknown(field, value):
    # the cost penalty is NaN or infinite for every candidate, so none is better
    inputs = _broken(field, 1, value)
    for multiplier in (0.0, 50.0):
        for search in (reference_greedy_weights, greedy_weights):
            assert search(inputs, multiplier).tolist() == [0.0, 0.0, 0.0]


def test_cost_penalty_hand_value():
    inputs = _one(0.3, cost_per_weight=[0.001])
    assert cost_penalty(np.array([0.1]), inputs, 50.0) == pytest.approx(0.005)
    assert cost_penalty(np.array([0.1]), inputs, 0.0) == 0.0


def test_cost_penalty_sums_absolute_trades_from_previous():
    inputs = _inputs(
        [0.3, -0.3],
        [0.1, 0.1],
        np.eye(2),
        previous=[0.3, -0.1],
        cost_per_weight=[0.001, -0.002],
    )
    # trades -0.2 and -0.1; |trade x cost| = 0.0002 + 0.0002; times 50
    weights = np.array([0.1, -0.2])
    assert cost_penalty(weights, inputs, 50.0) == pytest.approx(0.02)


def test_costs_prevent_marginal_trade():
    inputs = _one(0.26, previous=[0.2], cost_per_weight=[0.001])
    assert greedy_weights(inputs, cost_multiplier=0.0) == pytest.approx([0.3])
    assert greedy_weights(inputs, cost_multiplier=50.0) == pytest.approx([0.2])


def test_costs_prevent_marginal_sale():
    # selling from 0.4 to 0.3 gains tracking error 0.012 - 0.008 but costs 0.005;
    # the cost is measured from the previous holding, not from zero
    inputs = _one(0.34, previous=[0.4], cost_per_weight=[0.001])
    assert greedy_weights(inputs, cost_multiplier=0.0) == pytest.approx([0.3])
    assert greedy_weights(inputs, cost_multiplier=50.0) == pytest.approx([0.4])


def test_buffer_adjustment_factor():
    assert buffer_adjustment_factor(0.02, 0.01) == pytest.approx(0.5)
    assert buffer_adjustment_factor(0.01, 0.01) == 0.0
    assert buffer_adjustment_factor(0.0, 0.01) == 0.0
    assert buffer_adjustment_factor(0.02, 0.0) == 1.0
    assert buffer_adjustment_factor(0.005, 0.01) == 0.0


def test_buffered_weights_hand_value():
    inputs = _one(0.3, variance=0.01)
    # tracking error 0.03, factor 2/3: trade 0.2 = two contracts
    out = buffered_weights(np.array([0.3]), inputs, buffer=0.01)
    assert out == pytest.approx([0.2])
    # buffer 0.0075: factor 0.75, trade 2.25 contracts, rounded to 2
    rounded = buffered_weights(np.array([0.3]), inputs, buffer=0.0075)
    assert rounded == pytest.approx([0.2])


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


def _day(
    optimal, price=10.0, fx=1.0, unit_cost=1.0, previous=None, multiplier=1.0, **kwargs
):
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
        multiplier=column(multiplier),
        unit_cost=column(unit_cost),
        covariance=pd.DataFrame(cov, index=names, columns=names),
        **{"capital": 100.0, **kwargs},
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


def test_zero_fx_and_nan_cost_are_without_data():
    out = _day([2.4, 2.4, 2.4], fx=[1.0, 0.0, 1.0], unit_cost=[1.0, 1.0, float("nan")])
    assert out["B"] == 0.0 and out["C"] == 0.0 and out["A"] != 0.0


def test_infinite_price_is_without_data_others_still_optimised():
    out = _day([2.4, 2.4], price=[10.0, float("inf")])
    assert out["B"] == 0.0 and out["A"] == 2.0


def test_costs_drive_the_outcome_hand_value():
    # capital 1000, price 10, fx 2: weight per contract 0.02; unit cost 5 in base
    # currency: cost per weight 5 / 1000 / 0.02 = 0.25. Holding 3, optimum 3.6:
    # tracking error 0.004 |3.6 - c|, penalty m x 0.005 |c - 3|. m = 0 buys a
    # fourth contract (0.0016 < 0.0024); m = 1 does not (0.0016 + 0.005 > 0.0024).
    names = ["A"]
    kwargs = dict(
        optimal=pd.Series([3.6], index=names),
        previous=pd.Series([3.0], index=names),
        price=pd.Series([10.0], index=names),
        fx=pd.Series([2.0], index=names),
        multiplier=pd.Series([1.0], index=names),
        unit_cost=pd.Series([5.0], index=names),
        covariance=pd.DataFrame([[0.04]], index=names, columns=names),
        capital=1000.0,
    )
    assert optimise_positions(**kwargs)["A"] == 4.0
    assert optimise_positions(**kwargs, cost_multiplier=1.0)["A"] == 3.0


def test_result_is_whole_contracts_without_float_dust():
    # three contracts of weight 0.1 sum to 0.30000000000000004; /0.1 is not 3.0
    out = _day([3.0])
    assert out["A"] == 3.0
    assert out["A"] == int(out["A"])


def test_result_is_never_negative_zero():
    # price < 0: weight per contract -0.1, no step helps, 0.0 / -0.1 is -0.0
    out = _day([0.2], price=[-10.0])
    assert out["A"] == 0.0 and not np.signbit(out["A"])


def test_nan_off_diagonal_covariance_is_an_error():
    names = ["A", "B"]
    cov = pd.DataFrame([[0.04, np.nan], [np.nan, 0.04]], index=names, columns=names)
    ones = pd.Series([1.0, 1.0], index=names)
    with pytest.raises(ValueError, match="not finite"):
        optimise_positions(
            pd.Series([2.4, 2.4], index=names),
            ones * 0,
            ones * 10,
            ones,
            ones,
            ones,
            cov,
            100.0,
        )


def test_settings_that_cannot_work_raise():
    with pytest.raises(ValueError, match="previous"):
        _day([2.4, 2.4], previous=[float("nan"), 0.0])
    with pytest.raises(ValueError, match="multiplier"):
        _day([2.4, 2.4], multiplier=[0.0, 1.0])
    with pytest.raises(ValueError, match="multiplier"):
        _day([2.4, 2.4], multiplier=[float("nan"), 1.0])
    with pytest.raises(ValueError, match="cost_multiplier"):
        _day([2.4], cost_multiplier=-1.0)
    with pytest.raises(ValueError, match="tracking_error_buffer"):
        _day([2.4], tracking_error_buffer=-0.01)
    with pytest.raises(ValueError, match="capital"):
        _day([2.4], capital=0.0)


def test_missing_label_raises():
    names = ["A", "B"]
    full = pd.Series([1.0, 1.0], index=names)
    cov = pd.DataFrame(np.eye(2), index=names, columns=names)
    short = full.iloc[:1]
    for argument in ("previous", "price", "fx", "multiplier", "unit_cost"):
        args = dict(
            optimal=full,
            previous=full * 0,
            price=full * 10,
            fx=full,
            multiplier=full,
            unit_cost=full,
            covariance=cov,
            capital=100.0,
        )
        args[argument] = short
        with pytest.raises(ValueError, match=argument):
            optimise_positions(**args)
    with pytest.raises(ValueError, match="covariance"):
        optimise_positions(
            full, full * 0, full * 10, full, full, full, cov.iloc[:1, :1], 100.0
        )


# ---- the path over dates ----------------------------------------------------

DATES = pd.bdate_range("2024-01-01", periods=12)


def _path(
    optimal_values,
    buffer=0.0,
    cost_multiplier=0.0,
    price_values=10.0,
    fx_values=1.0,
    cost_values=1.0,
    covariance_before=None,
):
    names = ["A", "B"]
    cov = pd.DataFrame([[0.04, 0.012], [0.012, 0.04]], index=names, columns=names)

    def series(values):
        return pd.Series(values, index=DATES, dtype=float)

    return optimise_position_path(
        optimal={n: series(optimal_values) for n in names},
        prices={n: series(price_values) for n in names},
        fx={n: series(fx_values) for n in names},
        unit_costs={n: series(cost_values) for n in names},
        multipliers={n: 1.0 for n in names},
        dates=DATES,
        covariance_before=covariance_before or (lambda date: cov),
        capital=100.0,
        cost_multiplier=cost_multiplier,
        tracking_error_buffer=buffer,
    )


def _jump(before, after):
    """A series that changes on index 6 (the jump date)."""
    return [before] * 6 + [after] * 6


def test_path_uses_only_earlier_data():
    base = _path(_jump(0.0, 4.0))
    assert base.index.equals(DATES)
    assert list(base.columns) == ["A", "B"]
    # the jump is on index 6: it first shows on the next date
    assert (base.iloc[:7] == 0).all().all()
    assert (base.iloc[7:] != 0).all().all()


NAN = float("nan")
# 4 contracts wanted, then 6 from index 5, then 2 from index 8
WANTED = [4.0] * 5 + [6.0] * 3 + [2.0] * 4


@pytest.mark.parametrize(
    "change",
    [
        dict(optimal_values=WANTED[:6] + [-3.0] * 6),
        dict(price_values=_jump(10.0, 0.0)),
        dict(price_values=_jump(10.0, NAN)),
        dict(fx_values=_jump(1.0, 0.0)),
        dict(fx_values=_jump(1.0, NAN)),
        dict(cost_values=_jump(1.0, NAN)),
    ],
    ids=["optimal", "price 0", "price nan", "fx 0", "fx nan", "cost nan"],
)
def test_path_input_changes_on_a_date_act_from_the_next_date(change):
    # every input is read strictly before the date. The changed input starts on
    # index 6; the wanted position changes on index 5, so index 6 already trades
    # on the old data and later dates hold (no data) or follow the new optimum.
    base = _path(WANTED)
    changed = _path(**{"optimal_values": WANTED, **change})
    assert base["A"].iloc[6] == 6.0 and base["A"].iloc[5] == 4.0
    assert changed.iloc[:7].equals(base.iloc[:7])
    assert not changed.iloc[7:].equals(base.iloc[7:])


def test_path_asks_for_the_covariance_before_each_date():
    names = ["A", "B"]
    good = pd.DataFrame(np.eye(2) * 0.04, index=names, columns=names)
    bad = good * np.nan
    asked = []

    def covariance_before(date):
        asked.append(date)
        return good if date < DATES[6] else bad

    out = _path([4.0] * 12, covariance_before=covariance_before)
    assert asked == list(DATES)
    # without a covariance nobody has data: positions are held
    assert (out.iloc[6:] == out.iloc[5]).all().all()
    assert (out.iloc[5] != 0).all()


def test_path_rejects_missing_instrument_and_bad_settings():
    with pytest.raises(ValueError, match="multipliers"):
        optimise_position_path(
            optimal={"A": pd.Series(1.0, index=DATES)},
            prices={"A": pd.Series(1.0, index=DATES)},
            fx={"A": pd.Series(1.0, index=DATES)},
            unit_costs={"A": pd.Series(1.0, index=DATES)},
            multipliers={},
            dates=DATES,
            covariance_before=lambda date: pd.DataFrame(),
            capital=100.0,
        )
    with pytest.raises(ValueError, match="covariance"):
        _path([4.0] * 12, covariance_before=lambda date: pd.DataFrame())
    with pytest.raises(ValueError, match="tracking_error_buffer"):
        _path([4.0] * 12, buffer=-1.0)


def test_path_positions_are_whole_contracts():
    rng = np.random.default_rng(3)
    out = _path(rng.normal(size=12) * 3, buffer=0.01, cost_multiplier=50.0)
    values = out.to_numpy()
    assert (values == np.round(values)).all()
    assert not (np.signbit(values) & (values == 0)).any()


def test_path_has_no_float_dust_and_no_negative_zero():
    # 3 contracts at weight per contract 0.1 would be 3.0000000000000004
    out = _path([3.0] * 12)
    assert out["A"].iloc[-1] == 3.0
    # negative price: weight per contract -0.1, held weight 0.0 / -0.1 is -0.0
    negative = _path([0.2] * 12, price_values=-10.0)
    assert (negative == 0).all().all()
    assert not np.signbit(negative.to_numpy()).any()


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


def test_path_rejects_dates_out_of_order():
    names = ["A", "B"]
    cov = pd.DataFrame(np.eye(2) * 0.04, index=names, columns=names)
    shuffled = DATES[::-1]
    with pytest.raises(ValueError, match="monotonic"):
        optimise_position_path(
            optimal={n: pd.Series(2.0, index=DATES) for n in names},
            prices={n: pd.Series(10.0, index=DATES) for n in names},
            fx={n: pd.Series(1.0, index=DATES) for n in names},
            unit_costs={n: pd.Series(1.0, index=DATES) for n in names},
            multipliers={n: 1.0 for n in names},
            dates=shuffled,
            covariance_before=lambda date: cov,
            capital=100.0,
        )
