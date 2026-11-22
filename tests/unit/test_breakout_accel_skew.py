import numpy as np
import pandas as pd
import pytest
from scipy import stats

from afts3.config.models import RuleSpec
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.accel import accel
from afts3.forecasts.rules.breakout import BREAKOUT_SCALARS, breakout, breakout_raw
from afts3.forecasts.rules.skew import SKEW_SCALARS, skew, skew_raw
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import EWMAC_SCALARS, cap
from afts3.risk.volatility import VolEstimate


def _inputs(price: pd.Series, daily_vol: float = 1.0) -> RuleInputs:
    """Inputs whose daily price-terms vol is ``daily_vol`` (price-unit vol)."""
    vol = VolEstimate(pd.Series(daily_vol, price.index), price, False, False)
    return RuleInputs(price, price, vol)


def _rng_price(seed: int, n: int = 600) -> pd.Series:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-05", periods=n)
    return pd.Series(1000 + rng.normal(0, 5, n).cumsum(), idx)


def test_breakout_at_channel_top_is_plus_20_before_smoothing():
    idx = pd.bdate_range("2020-01-06", periods=30)
    price = pd.Series(np.arange(100.0, 130.0), idx)  # a new high every day
    # every row after the first sits at the top of its channel: 40 * (max - mid)
    # / (max - min) = 20; the first row has no channel (0 / 0)
    result = breakout_raw(price, 10)
    assert np.isnan(result.iloc[0])
    np.testing.assert_allclose(result.iloc[1:].to_numpy(), 20.0, rtol=1e-12)
    bottom = breakout_raw(-price, 10)
    np.testing.assert_allclose(bottom.iloc[1:].to_numpy(), -20.0, rtol=1e-12)


def test_breakout_flat_price_nan_not_inf():
    idx = pd.bdate_range("2020-01-06", periods=15)
    flat = pd.Series(100.0, idx)
    result = breakout_raw(flat, 10)
    # max == min in every window: 0 / 0 is NaN, as in the original, never inf
    assert result.isna().all()
    assert not np.isinf(result.to_numpy()).any()
    # a flat start followed by a move: NaN until the channel opens, then finite
    moved = pd.Series([100.0] * 5 + [101.0] * 10, idx)
    out = breakout_raw(moved, 10)
    assert out.iloc[:5].isna().all()
    assert np.isfinite(out.iloc[5:].to_numpy()).all()


def test_breakout_unknown_horizon_needs_scalar():
    price = _rng_price(1, 100)
    with pytest.raises(ValueError, match="scalar"):
        breakout(_inputs(price), horizon=15)
    explicit = breakout(_inputs(price), horizon=15, scalar=0.5)
    pd.testing.assert_series_equal(explicit, breakout_raw(price, 15) * 0.5)
    for horizon, scalar in BREAKOUT_SCALARS.items():
        pd.testing.assert_series_equal(
            breakout(_inputs(price), horizon=horizon),
            breakout_raw(price, horizon) * scalar,
        )


def test_breakout_has_no_rule_level_cap():
    price = _rng_price(2, 100)
    result = breakout(_inputs(price), horizon=10, scalar=5.0)
    assert result.abs().max() > 20  # 5 x a +-20 channel is not clipped


def _ewma(values: list[float], span: int) -> list[float]:
    """Adjusted exponentially weighted mean, one value per row, by definition."""
    alpha = 2 / (span + 1)
    out = []
    for t in range(len(values)):
        weights = [(1 - alpha) ** (t - i) for i in range(t + 1)]
        out.append(
            sum(w * v for w, v in zip(weights, values[: t + 1], strict=True))
            / sum(weights)
        )
    return out


def test_accel_hand_values():
    values = [100.0, 101.0, 103.0, 102.0, 106.0, 111.0, 109.0, 115.0, 118.0, 117.0]
    idx = pd.bdate_range("2020-01-06", periods=len(values))
    price = pd.Series(values, idx)
    fast, slow = _ewma(values, 2), _ewma(values, 8)
    # ewmac needs two observations; vol is 2 price units; EWMAC scalar for span 2
    scaled = [
        np.nan if t < 1 else (fast[t] - slow[t]) / 2.0 * EWMAC_SCALARS[2]
        for t in range(len(values))
    ]
    scalar = 1.5
    expected = [
        (
            np.nan
            if t < 3
            else float(np.clip((scaled[t] - scaled[t - 2]) * scalar, -20, 20))
        )
        for t in range(len(values))
    ]
    result = accel(_inputs(price, 2.0), fast_span=2, scalar=scalar)
    np.testing.assert_allclose(result.to_numpy(), expected, rtol=1e-12)
    # the EWMAC is not capped before the difference, only the result is
    big = accel(_inputs(price, 0.05), fast_span=2, scalar=scalar)
    assert big.abs().max() == 20


def test_accel_requires_scalar():
    with pytest.raises(ValueError, match="scalar"):
        RuleSpec(rule="accel", fast_span=16)
    with pytest.raises(ValueError, match="fast_span"):
        RuleSpec(rule="accel", scalar=1.87)
    RuleSpec(rule="accel", fast_span=16, scalar=1.87)


def test_skew_raw_hand_value():
    """Rolling skew of returns, bias-corrected as pandas does, negated.

    Horizon 5 gives an EWM span of int(5 / 4) = 1, i.e. alpha = 1: no smoothing, so
    the result is minus the sample skewness of each 5-return window.
    """
    idx = pd.bdate_range("2020-01-06", periods=10)
    price = pd.Series([100, 101, 99, 103, 102, 108, 107, 106, 110, 109.0], idx)
    returns = (price.diff() / price.shift(1)).to_numpy()
    result = skew_raw(price, price, 5)
    # the first return is NaN, so the first complete window ends at row 5
    assert result.iloc[:5].isna().all()
    for t in range(5, 10):
        expected = -stats.skew(returns[t - 4 : t + 1], bias=False)
        assert result.iloc[t] == pytest.approx(expected, rel=1e-9)


def test_skew_sign():
    # mostly small drifts down with rare large jumps up: positive return skew
    n = 200
    returns = np.full(n, -0.001)
    returns[10::20] = 0.03
    idx = pd.bdate_range("2020-01-06", periods=n)
    price = pd.Series(100 * np.cumprod(1 + returns), idx)
    forecast = skew(_inputs(price), horizon=60)
    assert (forecast.dropna() < 0).all()
    assert forecast.notna().any()
    # the mirror image (rare large drops) gives a positive forecast
    mirror = pd.Series(100 * np.cumprod(1 - returns), idx)
    assert (skew(_inputs(mirror), horizon=60).dropna() > 0).all()


def test_scalar_applied_once():
    price = _rng_price(3)
    inputs = _inputs(price)
    raw = skew_raw(price, price, 60)
    pd.testing.assert_series_equal(skew(inputs, horizon=60), cap(33.3 * raw))
    # an explicit scalar replaces the book value, it does not multiply it
    pd.testing.assert_series_equal(skew(inputs, horizon=60, scalar=10.0), cap(10 * raw))
    for horizon, scalar in SKEW_SCALARS.items():
        pd.testing.assert_series_equal(
            skew(inputs, horizon=horizon),
            cap(skew_raw(price, price, horizon) * scalar),
        )


def _unclipped(inputs: RuleInputs, fast_span: int) -> pd.Series:
    scaled = (
        ewmac(inputs.adjusted_price, fast_span, 4 * fast_span)
        / inputs.vol.daily_price_terms()
        * EWMAC_SCALARS[fast_span]
    )
    return scaled - scaled.shift(fast_span)


def test_accel_scalar_applied_once():
    inputs = _inputs(_rng_price(3))
    pd.testing.assert_series_equal(
        accel(inputs, fast_span=16, scalar=0.5),
        cap(_unclipped(inputs, 16) * 0.5),
    )


def test_skew_unknown_horizon_needs_scalar():
    price = _rng_price(4, 100)
    with pytest.raises(ValueError, match="scalar"):
        skew(_inputs(price), horizon=90)
    pd.testing.assert_series_equal(
        skew(_inputs(price), horizon=90, scalar=20.0),
        cap(skew_raw(price, price, 90) * 20.0),
    )
