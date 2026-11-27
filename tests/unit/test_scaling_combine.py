import pandas as pd
import pytest

from afts3.forecasts.combine import combine_forecasts
from afts3.forecasts.scaling import CARRY_SCALAR, EWMAC_SCALARS, cap, get_fdm


def test_fdm_tables():
    assert get_fdm(3, "trend") == 1.08 and get_fdm(4, "carry") == 1.04
    assert get_fdm(23) == pytest.approx(1.55 + (1.69 - 1.55) / 3)
    assert get_fdm(50) == 2.0
    with pytest.raises(KeyError):
        get_fdm(7, "trend")


def test_scalars_and_cap():
    assert EWMAC_SCALARS[16] == 4.1 and CARRY_SCALAR == 30.0
    s = cap(pd.Series([-30.0, 5.0, 30.0]))
    assert s.tolist() == [-20.0, 5.0, 20.0]


def test_combine_caps_after_fdm():
    idx = pd.date_range("2020", periods=1, freq="B")
    out = combine_forecasts([pd.Series([19.0], idx), pd.Series([20.0], idx)], None, 1.5)
    assert out.iloc[0] == 20.0


def test_combine_equal_skips_nan():
    idx = pd.date_range("2020", periods=2, freq="B")
    a = pd.Series([1.0, float("nan")], idx)
    b = pd.Series([3.0, 4.0], idx)
    out = combine_forecasts([a, b], None, 1.0)
    assert out.tolist() == [2.0, 4.0]


def test_combine_weighted_renormalises():
    idx = pd.date_range("2020", periods=2, freq="B")
    a = pd.Series([1.0, float("nan")], idx)
    b = pd.Series([5.0, 4.0], idx)
    out = combine_forecasts([a, b], [0.75, 0.25], 1.0)
    assert out.tolist() == pytest.approx([2.0, 4.0])


def test_combine_forecasts_on_different_indexes_is_sorted_and_silent():
    import warnings

    late = pd.Series([1.0, 2.0], index=pd.to_datetime(["2020-01-03", "2020-01-04"]))
    early = pd.Series([3.0, 4.0], index=pd.to_datetime(["2020-01-01", "2020-01-03"]))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out = combine_forecasts([late, early], None, 1.0)
    assert out.index.is_monotonic_increasing and len(out) == 3
    assert out.tolist() == [3.0, 2.5, 2.0]
