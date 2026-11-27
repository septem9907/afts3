import numpy as np
import pandas as pd
import pytest

from afts3.forecasts.registry import RuleInputs, get_rule
from afts3.forecasts.rules.prices import SECONDS_IN_YEAR, spot_trend, synthetic_spot
from afts3.risk.volatility import VolEstimate


def _carry(index, price, carry):
    return pd.DataFrame(
        {
            "price": price,
            "carry": carry,
            "price_contract": 20210300,
            "carry_contract": 20220300,
        },
        index=index,
    )


def test_synthetic_spot_hand_values():
    # annualised carry = (10 - 8) / 1 year = 2; the carry dates are one year apart
    d0 = pd.Timestamp("2021-01-01")
    d1 = d0 + pd.Timedelta(seconds=SECONDS_IN_YEAR)
    carry = _carry(pd.DatetimeIndex([d0, d1]), 10.0, 8.0)
    adjusted = pd.Series([100.0, 110.0], index=carry.index)
    spot = synthetic_spot(adjusted, carry)
    pd.testing.assert_series_equal(
        spot, pd.Series([100.0, 108.0], index=carry.index), check_names=False
    )


def test_synthetic_spot_union_index_and_nan_carry():
    d = pd.to_datetime(["2021-01-01", "2021-01-04", "2021-01-05"])
    carry = _carry(pd.DatetimeIndex([d[0], d[2]]), 10.0, 8.0)
    carry.iloc[1, carry.columns.get_loc("carry")] = np.nan
    adjusted = pd.Series([100.0, 101.0], index=pd.DatetimeIndex([d[0], d[1]]))
    spot = synthetic_spot(adjusted, carry)
    assert list(spot.index) == list(d)
    assert spot.iloc[0] == 100.0
    # NaN where the carry is NaN (2021-01-05) and where there is no price
    assert np.isnan(spot.iloc[2])
    assert np.isnan(spot.iloc[1])  # no carry stamp that day: no forward-fill


def test_spot_trend_needs_carry():
    entry = get_rule("spot_trend")
    assert entry.needs == frozenset({"carry"})
    idx = pd.date_range("2020", periods=300, freq="B")
    price = pd.Series(np.linspace(100, 200, 300), idx)
    vol = VolEstimate(pd.Series(0.01, idx), price, True, False)
    with pytest.raises(ValueError, match="carry"):
        spot_trend(RuleInputs(price, price, vol), fast_span=16)
