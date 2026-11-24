import numpy as np
import pandas as pd
import pytest

from afts3.risk.sizing import (
    average_position,
    minimum_capital,
    position_fixed_risk,
    position_from_forecast,
    position_variable_risk,
    weight_per_contract,
)
from afts3.risk.turnover import annual_turnover
from afts3.risk.volatility import VolEstimate


def _vol(idx, v=0.16, p=4000.0):
    return VolEstimate(pd.Series(v, idx), pd.Series(p, idx), True, True)


def test_position_variable_risk_hand_example():
    idx = pd.date_range("2020", periods=1, freq="B")
    vol = VolEstimate(pd.Series([0.16], idx), pd.Series([4000.0], idx), True, True)
    pos = position_variable_risk(100_000, 0.2, pd.Series([1.0], idx), 5, vol)
    assert pos.iloc[0] == pytest.approx(6.25)


def test_zero_vol_gives_nan_position():
    idx = pd.date_range("2020", periods=2, freq="B")
    vol = VolEstimate(
        pd.Series([0.0, 0.1], idx), pd.Series([100.0, 100.0], idx), True, True
    )
    pos = position_variable_risk(1e5, 0.2, pd.Series(1.0, idx), 5, vol)
    assert np.isnan(pos.iloc[0]) and np.isfinite(pos.iloc[1])


def test_minimum_capital():
    assert minimum_capital(5, 4000, 1, 0.16, 0.2) == pytest.approx(64_000)
    assert minimum_capital(5, 4000, 1, 0.16, 0.2, contracts=1) == pytest.approx(16_000)
    assert minimum_capital(
        5, 4000, 1, 0.16, 0.2, idm=1.5, weight=0.5, contracts=1
    ) == pytest.approx(21_333.333, rel=1e-6)


def test_fixed_risk_and_average_position():
    idx = pd.date_range("2020", periods=1, freq="B")
    fx = pd.Series([1.0], idx)
    assert position_fixed_risk(
        100_000, 0.2, pd.Series([4000.0], idx), fx, 5, 0.16
    ).iloc[0] == pytest.approx(6.25)
    avg = average_position(100_000, 0.2, 2.0, 0.5, fx, 5, _vol(idx))
    assert avg.iloc[0] == pytest.approx(6.25)


def test_position_from_forecast():
    idx = pd.date_range("2020", periods=2, freq="B")
    out = position_from_forecast(
        pd.Series([10.0, -20.0], idx), pd.Series([4.0, 4.0], idx)
    )
    assert out.tolist() == [4.0, -8.0]


def test_annual_turnover():
    idx = pd.date_range("2020", periods=3, freq="B")
    pos = pd.Series([1.0, 2.0, 1.0], idx)
    avg = pd.Series([2.0, 2.0, 2.0], idx)
    assert annual_turnover(pos, avg) == pytest.approx(0.5 * 256)


def test_weight_per_contract_hand_value():
    assert weight_per_contract(4000, 1, 5, 50_000) == pytest.approx(0.4)
    series = weight_per_contract(pd.Series([4000.0, -10.0]), 1.0, 5, 50_000)
    assert series.tolist() == pytest.approx([0.4, -0.001])
