import numpy as np
import pandas as pd

from afts3.trading.buffering import buffer_band, buffer_position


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


def test_buffer_band_edges():
    idx = pd.date_range("2020", periods=5, freq="B")
    optimal = pd.Series([10.0, 20.0, 30.4, 40.0, 50.0], idx)
    average = pd.Series([10.0, -20.0, 10.0, np.nan, 100.0], idx)
    lower, upper = buffer_band(optimal, average, 0.10)
    # band = |average| * 0.1 = [1, 2, 1, NaN, 10]: the NaN band on a row with a finite
    # optimal position repeats the edges of the row before (not 40, not 41/39)
    assert upper.tolist() == [11.0, 22.0, 31.0, 31.0, 60.0]
    assert lower.tolist() == [9.0, 18.0, 29.0, 29.0, 40.0]
    assert lower.index.equals(idx) and upper.index.equals(idx)


def test_buffer_band_nan_optimal_forward_filled_and_leading_nan_stays():
    idx = pd.date_range("2020", periods=3, freq="B")
    lower, upper = buffer_band(
        pd.Series([np.nan, 5.0, np.nan], idx), pd.Series(10.0, idx), 0.10
    )
    assert np.isnan(lower.iloc[0]) and np.isnan(upper.iloc[0])
    assert lower.iloc[1:].tolist() == [4.0, 4.0]
    assert upper.iloc[1:].tolist() == [6.0, 6.0]


def test_buffer_position_stays_within_buffer_band_edges():
    """buffer_position stays inside the edges buffer_band returns."""
    idx = pd.date_range("2020", periods=300, freq="B")
    rng = np.random.default_rng(7)
    optimal = pd.Series(rng.normal(0, 3, 300).cumsum(), idx)
    average = pd.Series(rng.uniform(5, 15, 300), idx)
    lower, upper = buffer_band(optimal, average, 0.2)
    out = buffer_position(optimal, average, 0.2)
    assert ((out >= lower) & (out <= upper)).iloc[1:].all()
    assert out.iloc[0] == optimal.iloc[0]
