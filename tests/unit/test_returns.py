import numpy as np
import pandas as pd
import pytest

from afts3.analytics.returns import aggregate_returns, perc_returns


def test_perc_returns_hand_example():
    idx = pd.date_range("2020", periods=3, freq="B")
    out = perc_returns(
        pd.Series([1.0, 1.0, 2.0], idx),
        pd.Series([100.0, 101.0, 103.0], idx),
        pd.Series(1.0, idx),
        multiplier=5,
        capital=1000.0,
    )
    assert np.isnan(out.iloc[0]) and out.iloc[1:].tolist() == pytest.approx(
        [0.005, 0.01]
    )


def test_aggregate_returns_union_dates():
    a = pd.Series([0.01, 0.02], index=pd.to_datetime(["2020-01-01", "2020-01-02"]))
    b = pd.Series([0.03], index=pd.to_datetime(["2020-01-03"]))
    agg = aggregate_returns(pd.concat({"a": a, "b": b}, axis=1))
    assert agg.tolist() == pytest.approx([0.01, 0.02, 0.03])
