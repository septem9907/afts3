import numpy as np
import pandas as pd

from afts3.trading.buffering import buffer_position


def test_buffer_hand_example():
    idx = pd.date_range("2020", periods=4, freq="B")
    out = buffer_position(pd.Series([0.0, 3.4, 3.6, 2.0], idx), pd.Series(10.0, idx))
    assert out.tolist() == [0.0, 2.0, 3.0, 3.0]


def test_buffer_starts_at_zero_when_first_value_nan():
    idx = pd.date_range("2020", periods=3, freq="B")
    out = buffer_position(pd.Series([np.nan, 5.0, 5.0], idx), pd.Series(10.0, idx))
    assert out.tolist() == [0.0, 4.0, 4.0]


def test_buffered_position_within_band():
    idx = pd.date_range("2020", periods=500, freq="B")
    optimal = pd.Series(np.random.default_rng(2).normal(0, 1, 500).cumsum(), idx)
    out = buffer_position(optimal, pd.Series(10.0, idx))
    upper, lower = (optimal + 1.0).round(), (optimal - 1.0).round()
    assert ((out >= lower) & (out <= upper)).iloc[1:].all()


def test_buffer_aligns_average_position_with_extra_dates():
    idx = pd.date_range("2020", periods=4, freq="B")
    wide = pd.date_range("2019-12-30", periods=8, freq="B")
    out = buffer_position(pd.Series([0.0, 3.4, 3.6, 2.0], idx), pd.Series(10.0, wide))
    assert out.index.equals(idx)
    assert out.tolist() == [0.0, 2.0, 3.0, 3.0]
