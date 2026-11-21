import numpy as np
import pandas as pd
import pytest

from afts3.backtest.pnl import perc_returns_with_costs
from afts3.risk.volatility import VolEstimate


def test_returns_with_costs_hand_example():
    idx = pd.date_range("2020", periods=3, freq="B")
    v = VolEstimate(pd.Series(1.0, idx), pd.Series(1.0, idx), False, False)
    out = perc_returns_with_costs(
        pd.Series([1.0, 1.0, 2.0], idx),
        pd.Series([100.0, 101.0, 103.0], idx),
        pd.Series(1.0, idx),
        5,
        1000.0,
        v,
        cost_per_contract=1.0,
    )
    assert np.isnan(out.iloc[0])
    assert out.iloc[1:].tolist() == pytest.approx([0.005, 0.009])
