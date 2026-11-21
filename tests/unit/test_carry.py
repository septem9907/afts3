import numpy as np
import pandas as pd
import pytest

from afts3.forecasts.rules.carry import (
    annualised_carry,
    contract_year_fraction,
    smoothed_carry,
    vol_adjusted_carry,
)
from afts3.risk.volatility import VolEstimate


@pytest.fixture
def carry_frame_200():
    rng = np.random.default_rng(3)
    idx = pd.date_range("2020", periods=200, freq="B")
    price = pd.Series(100 + np.cumsum(rng.normal(0, 0.5, 200)), idx)
    carry = price + rng.normal(0.2, 0.1, 200)
    return pd.DataFrame(
        {
            "price": price,
            "carry": carry,
            "price_contract": pd.array([20200300] * 200, "Int64"),
            "carry_contract": pd.array([20200600] * 200, "Int64"),
        },
        index=idx,
    )


@pytest.fixture
def vol_200(carry_frame_200):
    price = carry_frame_200["price"]
    return VolEstimate(pd.Series(0.01, price.index), price, True, False)


def test_annualised_carry_hand_example():
    df = pd.DataFrame(
        {
            "price": [100.0],
            "carry": [101.0],
            "price_contract": pd.array([20200300], "Int64"),
            "carry_contract": pd.array([20200600], "Int64"),
        },
        index=pd.to_datetime(["2020-01-02"]),
    )
    assert annualised_carry(df).iloc[0] == pytest.approx(-4.0)


def test_contract_year_fraction():
    out = contract_year_fraction(pd.Series([19821200, 19830300]))
    assert out.tolist() == pytest.approx([1983.0, 1983.25])


def test_smoothed_carry_uses_span(carry_frame_200, vol_200):
    base = vol_adjusted_carry(carry_frame_200, vol_200)
    out = smoothed_carry(carry_frame_200, vol_200, span=20)
    pd.testing.assert_series_equal(out, base.ewm(span=20).mean(), check_names=False)
    assert out.iloc[-1] != pytest.approx(base.ewm(com=20).mean().iloc[-1])


def test_vol_adjusted_carry_on_union_calendar(carry_frame_200, vol_200):
    sparse = carry_frame_200.iloc[::2]
    out = vol_adjusted_carry(sparse, vol_200)
    assert out.index.equals(sparse.index.union(vol_200.current_price.index))
