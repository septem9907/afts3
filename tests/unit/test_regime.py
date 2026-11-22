import time

import numpy as np
import pandas as pd

from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.regime import (
    ewmac_vol_regime,
    expanding_quantile,
    normalised_vol,
    regime_multiplier,
    vol_attenuation,
)
from afts3.forecasts.rules.trend import ewmac
from afts3.risk.volatility import VolEstimate


def _reference_quantile(data_series):
    """Copy of the original quadratic loop (chapter13.quantile_of_points_in_data_series)."""  # noqa: E501
    numpy_series = np.array(data_series)
    results = []
    for irow in range(len(data_series)):
        current_value = numpy_series[irow]
        count_less_than = (numpy_series < current_value)[:irow].sum()
        results.append(count_less_than / (irow + 1))
    return pd.Series(results, index=data_series.index)


def test_expanding_quantile_matches_loop():
    rng = np.random.default_rng(3)
    values = rng.normal(size=500)
    values[rng.choice(500, 20, replace=False)] = np.nan
    series = pd.Series(values, index=pd.date_range("2000", periods=500, freq="B"))
    pd.testing.assert_series_equal(
        expanding_quantile(series), _reference_quantile(series)
    )


def test_expanding_quantile_with_ties_and_leading_nan():
    series = pd.Series([np.nan, 1.0, 1.0, 2.0, np.nan, 0.5, 1.0])
    pd.testing.assert_series_equal(
        expanding_quantile(series), _reference_quantile(series)
    )


def _time_quantile(n: int) -> float:
    rng = np.random.default_rng(0)
    idx = pd.date_range("1900", periods=n, freq="B")
    series = pd.Series(rng.normal(size=n), idx)
    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        expanding_quantile(series)
        best = min(best, time.perf_counter() - start)
    return best


def test_vol_regime_runs_fast():
    rng = np.random.default_rng(0)
    idx = pd.date_range("1970", periods=12_000, freq="B")
    vol = pd.Series(0.15 + 0.05 * np.abs(rng.normal(size=12_000)), idx)
    start = time.perf_counter()
    vol_attenuation(vol)
    assert time.perf_counter() - start < 2.0


def test_expanding_quantile_is_not_quadratic():
    # a per-row array conversion took 1.3 s (12k) and 21 s (48k); this takes ~0.01 s
    # and ~0.1 s, so absolute bounds with a wide margin catch any quadratic version
    small, large = _time_quantile(12_000), _time_quantile(48_000)
    assert small < 0.3
    assert large < 2.0


def test_regime_multiplier_bounds():
    out = regime_multiplier(pd.Series([0.0, 1.0, np.nan]))
    pd.testing.assert_series_equal(out, pd.Series([2.0, 0.5, 1.0]))


def test_normalised_vol_uses_rolling_mean():
    vol = pd.Series([1.0, 2.0, 3.0, 4.0])
    out = normalised_vol(vol, window=2, min_periods=2)
    assert np.isnan(out.iloc[0])
    assert out.iloc[3] == 4.0 / 3.5


def test_attenuation_uses_vol():
    # BUG-016: the attenuation depends on the vol series only, not on prices
    rng = np.random.default_rng(1)
    idx = pd.date_range("2000", periods=600, freq="B")
    vol = pd.Series(0.15 + 0.05 * np.abs(rng.normal(size=600)), idx)
    expected = vol_attenuation(vol)
    assert expected.nunique() > 50  # varies with vol
    for seed in (5, 6):
        steps = np.random.default_rng(seed).normal(size=600)
        price = pd.Series(100 + np.cumsum(steps), idx)
        inputs = RuleInputs(price, price, VolEstimate(vol, price, True, True))
        raw = ewmac(price, 64, 256) / inputs.vol.daily_price_terms() * 1.91
        ratio = ewmac_vol_regime(inputs, fast_span=64) / raw
        live = raw.abs() < 20  # not capped
        live &= raw.abs() > 1e-9
        pd.testing.assert_series_equal(
            ratio[live].dropna(), expected[live].dropna(), check_names=False
        )
        assert live.sum() > 100
