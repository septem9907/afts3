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


def test_costs_subtracted_in_instrument_currency_then_converted():
    idx = pd.date_range("2020", periods=3, freq="B")
    v = VolEstimate(pd.Series(1.0, idx), pd.Series(1.0, idx), False, False)
    out = perc_returns_with_costs(
        pd.Series([1.0, 1.0, 2.0], idx),
        pd.Series([100.0, 101.0, 103.0], idx),
        pd.Series(2.0, idx),
        5,
        1000.0,
        v,
        cost_per_contract=3.0,
    )
    # day 2: (2 points * 1 contract * 5 - 3 cost) * fx 2 / 1000
    assert out.iloc[1:].tolist() == pytest.approx([0.01, 0.014])


def test_gross_pnl_shared_with_perc_returns():
    from afts3.analytics.returns import perc_returns, price_point_pnl

    idx = pd.date_range("2020", periods=4, freq="B")
    position = pd.Series([1.0, -2.0, 3.0, 3.0], idx)
    price = pd.Series([100.0, 101.0, 99.0, 102.0], idx)
    points = price_point_pnl(position, price)
    assert np.isnan(points.iloc[0])
    assert points.iloc[1:].tolist() == pytest.approx([1.0, 4.0, 9.0])
    fx = pd.Series(2.0, idx)
    v = VolEstimate(pd.Series(1.0, idx), pd.Series(1.0, idx), False, False)
    no_cost = perc_returns_with_costs(position, price, fx, 5, 1000.0, v, 0.0)
    pd.testing.assert_series_equal(
        no_cost, perc_returns(position, price, fx, 5, 1000.0)
    )
