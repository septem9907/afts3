import numpy as np
import pandas as pd
import pytest

from afts3.portfolio.allocation import allocate_between_strategies, allocation_weight


def _index(n: int) -> pd.DatetimeIndex:
    return pd.date_range("2020-01-01", periods=n, freq="B")


def test_weight_half_when_equal_returns():
    rng = np.random.default_rng(0)
    a = pd.Series(rng.normal(0, 0.01, 400), index=_index(400))
    weight = allocation_weight(a, a.copy(), risk_target=0.2, lag=0).dropna()
    assert len(weight) > 0
    assert np.allclose(weight, 0.5)


def test_weight_clipped_to_unit_interval():
    index = _index(400)
    big = pd.Series(0.05, index=index)
    zero = pd.Series(0.0, index=index)
    up = allocation_weight(big, zero, risk_target=0.2).dropna()
    down = allocation_weight(zero, big, risk_target=0.2).dropna()
    assert np.allclose(up, 1.0)
    assert np.allclose(down, 0.0)


def test_weight_is_lagged():
    index = _index(400)
    zero = pd.Series(0.0, index=index)
    jump = zero.copy()
    jump.iloc[300] = 0.1  # a jump in a on day t = 300
    now = allocation_weight(jump, zero, risk_target=0.2, lag=0)
    lagged = allocation_weight(jump, zero, risk_target=0.2, lag=1)
    assert now.iloc[299] == pytest.approx(0.5)
    assert now.iloc[300] > 0.5
    assert lagged.iloc[300] == pytest.approx(0.5)
    assert lagged.iloc[301] == pytest.approx(now.iloc[300])


def test_weight_smoothing_uses_span():
    index = _index(400)
    zero = pd.Series(0.0, index=index)
    step = zero.copy()
    step.iloc[300:] = 0.001
    weight = allocation_weight(step, zero, risk_target=0.2, smooth_span=30, lag=0)
    raw = (0.5 + (step - zero).rolling(256).sum() / 0.2 / 2).clip(0, 1)
    pd.testing.assert_series_equal(weight, raw.ewm(span=30).mean())
    assert not np.allclose(weight.dropna(), raw.ewm(com=30).mean().dropna())


def test_allocation_hand_values():
    index = _index(3)
    a = pd.Series(0.01, index=index)
    b = pd.Series(0.02, index=index)
    w = pd.Series(0.5, index=index)
    out = allocate_between_strategies(a, b, w)
    assert np.allclose(out, 0.007)  # 0.6*0.5*0.01 + 0.4*0.5*0.02


def test_leg_weights_never_sum_to_one():
    """NOTE-009: legs 0.6 w and 0.4 (1 - w) sum to 0.4 + 0.2 w, within [0.4, 0.6]."""
    index = _index(5)
    ones = pd.Series(1.0, index=index)
    zeros = pd.Series(0.0, index=index)
    for w, leg_a, leg_b in ((0.0, 0.0, 0.4), (1.0, 0.6, 0.0)):
        weight = pd.Series(w, index=index)
        # unit returns on one leg at a time expose that leg's weight
        assert np.allclose(allocate_between_strategies(ones, zeros, weight), leg_a)
        assert np.allclose(allocate_between_strategies(zeros, ones, weight), leg_b)
        both = allocate_between_strategies(ones, ones, weight)
        assert np.allclose(both, 0.4 + 0.2 * w)
        assert (both < 1).all()
