import numpy as np
import pandas as pd
import pytest

from afts3.risk.volatility import (
    VolEstimate,
    blended_vol,
    daily_returns,
    fixed_vol,
    percentage_returns,
)


def test_blended_vol_formula():
    rng = np.random.default_rng(1)
    idx = pd.date_range("2000", periods=3000, freq="B")
    price = pd.Series(100 + rng.normal(0, 1, 3000).cumsum(), idx)
    v = blended_vol(price, price)
    ewma = percentage_returns(price, price).ewm(span=32).std() * 16
    expected = 0.3 * ewma.rolling(2560, min_periods=1).mean() + 0.7 * ewma
    pd.testing.assert_series_equal(v.values, expected, check_names=False)
    assert v.annualised and v.use_perc_returns


def test_vol_price_terms_roundtrip():
    idx = pd.date_range("2020", periods=2, freq="B")
    v = VolEstimate(
        pd.Series([0.16, 0.32], idx), pd.Series([100.0, 50.0], idx), True, True
    )
    assert v.daily_price_terms().tolist() == pytest.approx([1.0, 1.0])
    assert v.annual_price_terms().tolist() == pytest.approx([16.0, 16.0])


def test_price_terms_daily_absolute():
    idx = pd.date_range("2020", periods=2, freq="B")
    v = VolEstimate(
        pd.Series([1.0, 2.0], idx), pd.Series([100.0, 50.0], idx), False, False
    )
    assert v.daily_price_terms().tolist() == [1.0, 2.0]
    assert v.annual_price_terms().tolist() == pytest.approx([16.0, 32.0])


def test_returns_and_fixed_vol():
    idx = pd.date_range("2020", periods=4, freq="B")
    adj = pd.Series([10.0, 11.0, 12.0, 11.0], idx)
    cur = pd.Series([100.0, 100.0, 110.0, 120.0], idx)
    assert daily_returns(adj).iloc[1:].tolist() == [1.0, 1.0, -1.0]
    pr = percentage_returns(adj, cur)
    assert pr.iloc[2] == pytest.approx(1.0 / 100.0)
    assert fixed_vol(adj, cur, lookback=3) == pytest.approx(pr.tail(3).std() * 16)
