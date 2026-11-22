import numpy as np
import pandas as pd
import pytest

from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.trend import (
    adjusted_trend,
    double_v,
    ewmac,
    ewmac_forecast,
    scale_and_cap,
    trend_filter_position,
)
from afts3.forecasts.scaling import EWMAC_SCALARS, cap
from afts3.risk.volatility import VolEstimate


def test_ewmac_zero_for_flat_price():
    idx = pd.date_range("2020", periods=100, freq="B")
    assert ewmac(pd.Series(100.0, idx)).abs().max() == 0.0


def test_ewmac_forecast_scaled_and_capped():
    idx = pd.date_range("2020", periods=400, freq="B")
    price = pd.Series(np.linspace(100, 300, 400), idx)
    vol = VolEstimate(pd.Series(0.01, idx), price, True, False)
    f = ewmac_forecast(RuleInputs(price, price, vol), fast_span=16)
    raw = ewmac(price, 16, 64) / vol.daily_price_terms() * 4.1
    pd.testing.assert_series_equal(f, raw.clip(-20, 20), check_names=False)


def test_trend_filter_long_short_flips_sign():
    idx = pd.date_range("2020", periods=300, freq="B")
    price, avg = pd.Series(np.linspace(300, 100, 300), idx), pd.Series(10.0, idx)
    assert (trend_filter_position(price, avg, long_short=False).iloc[100:] == 0).all()
    assert (trend_filter_position(price, avg, long_short=True).iloc[100:] == -10).all()
    assert (avg == 10.0).all()


def test_double_v_hand_values():
    # NOTE-008: exactly +20 matches no mask and stays 20; -20 maps to 0
    f = pd.Series([-25, -15, -5, 0, 5, 15, 20, 25, np.nan, -20.0])
    expected = pd.Series([0, -10, -10, 0, 10, 10, 20, 0, np.nan, 0.0])
    pd.testing.assert_series_equal(double_v(f), expected)


def test_scale_and_cap():
    f = pd.Series([10.0, 16.0, -20.0])
    pd.testing.assert_series_equal(scale_and_cap(f), pd.Series([12.5, 18.75, -18.75]))


@pytest.mark.parametrize(
    "span,transform", [(2, double_v), (4, scale_and_cap), (8, cap), (64, scale_and_cap)]
)
def test_adjusted_trend_dispatch_by_span(span, transform):
    idx = pd.date_range("2020", periods=500, freq="B")
    rng = np.random.default_rng(span)
    price = pd.Series(100 + rng.normal(0, 1, 500).cumsum(), idx)
    vol = VolEstimate(pd.Series(0.01, idx), price, True, False)
    f = adjusted_trend(RuleInputs(price, price, vol), fast_span=span)
    scaled = (
        ewmac(price, span, 4 * span) / vol.daily_price_terms() * EWMAC_SCALARS[span]
    )
    pd.testing.assert_series_equal(f, transform(scaled), check_names=False)


def test_adjusted_trend_other_spans_cap_at_20():
    idx = pd.date_range("2020", periods=400, freq="B")
    price = pd.Series(np.linspace(100, 300, 400), idx)
    vol = VolEstimate(pd.Series(0.01, idx), price, True, False)
    f = adjusted_trend(RuleInputs(price, price, vol), fast_span=16)
    raw = ewmac(price, 16, 64) / vol.daily_price_terms() * 4.1
    pd.testing.assert_series_equal(f, raw.clip(-20, 20), check_names=False)
