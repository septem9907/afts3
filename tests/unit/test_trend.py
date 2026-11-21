import numpy as np
import pandas as pd

from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.trend import ewmac, ewmac_forecast, trend_filter_position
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
