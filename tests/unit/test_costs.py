import numpy as np
import pandas as pd
import pytest

from afts3.risk.volatility import VolEstimate
from afts3.trading.costs import deflated_cost_per_contract, historic_costs


def test_deflated_costs_scale_with_vol():
    idx = pd.date_range("2020", periods=3, freq="B")
    v = VolEstimate(
        pd.Series([1.0, 2.0, 4.0], idx),
        pd.Series(1.0, idx),
        use_perc_returns=False,
        annualised=False,
    )
    assert deflated_cost_per_contract(v, 8.0).tolist() == [2.0, 4.0, 8.0]


def test_historic_costs_use_rounded_trades():
    idx = pd.date_range("2020", periods=3, freq="B")
    v = VolEstimate(pd.Series(1.0, idx), pd.Series(1.0, idx), False, False)
    c = historic_costs(pd.Series([0.4, 1.6, 1.7], idx), v, 10.0)
    assert np.isnan(c.iloc[0]) and c.iloc[1:].tolist() == [20.0, 0.0]


def test_deflated_costs_empty_vol_is_an_error():
    empty = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    v = VolEstimate(empty, empty, use_perc_returns=False, annualised=False)
    with pytest.raises(ValueError, match="no data"):
        deflated_cost_per_contract(v, 8.0)
