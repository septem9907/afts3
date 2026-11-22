import numpy as np
import pandas as pd
import pytest

from afts3.portfolio.correlation import (
    CovarianceList,
    correlation_at_date,
    covariance_from_correlation,
    diversification_multiplier,
    exponential_correlations,
    shrink_correlation,
    weekly_percentage_returns,
)


def _walks(keys=("A", "B"), seed=5, n=300):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2001-01-01", periods=n * 7, freq="D")
    prices = {
        k: pd.Series(100 + rng.normal(size=len(idx)).cumsum() * 0.3, index=idx)
        for k in keys
    }
    return prices


def test_diversification_multiplier_hand_values():
    w = pd.Series([0.5, 0.5], index=["A", "B"])
    eye = pd.DataFrame([[1.0, 0.0], [0.0, 1.0]], index=["A", "B"], columns=["A", "B"])
    half = pd.DataFrame([[1.0, 0.5], [0.5, 1.0]], index=["A", "B"], columns=["A", "B"])
    assert diversification_multiplier(w, eye) == pytest.approx(2**0.5)
    assert diversification_multiplier(w, half) == pytest.approx(1 / 0.75**0.5)
    one = pd.Series([1.0], index=["A"])
    assert diversification_multiplier(one, eye.loc[["A"], ["A"]]) == 1.0


def test_shrink_correlation():
    c = pd.DataFrame([[1.0, 0.6], [0.6, 1.0]], index=list("AB"), columns=list("AB"))
    s = shrink_correlation(c, offdiag=0.0, shrinkage=0.5)
    assert s.loc["A", "B"] == pytest.approx(0.3) and s.loc["A", "A"] == 1.0
    assert shrink_correlation(c, shrinkage=1.0).loc["A", "B"] == 0.0
    assert shrink_correlation(c, shrinkage=0.0).loc["A", "B"] == 0.6


def test_covariance_from_correlation_hand_values():
    c = pd.DataFrame([[1.0, 0.5], [0.5, 1.0]], index=list("AB"), columns=list("AB"))
    cov = covariance_from_correlation(c, pd.Series({"A": 0.1, "B": 0.2}))
    assert cov.loc["A", "A"] == pytest.approx(0.01)
    assert cov.loc["A", "B"] == pytest.approx(0.01)
    assert cov.loc["B", "B"] == pytest.approx(0.04)


def test_covariance_nan_for_asset_without_data():
    c = pd.DataFrame(np.eye(3), index=list("ABC"), columns=list("ABC"))
    cov = covariance_from_correlation(c, pd.Series({"A": 0.1, "B": np.nan, "C": 0.2}))
    assert cov.loc["B"].isna().all() and cov["B"].isna().all()
    assert np.isfinite(cov.loc[["A", "C"], ["A", "C"]].to_numpy()).all()
    assert list(cov.columns) == list("ABC")


def test_correlation_at_date_uses_strictly_earlier_rows():
    prices = _walks()
    rets = weekly_percentage_returns(prices, prices)
    exp = exponential_correlations(rets)
    cols = ["A", "B"]
    d = rets.index[100]
    prev = rets.index[99]
    got = correlation_at_date(exp, d, cols)
    pd.testing.assert_frame_equal(
        got,
        pd.DataFrame(exp.loc[prev].to_numpy(), index=cols, columns=cols),
    )
    at_d = pd.DataFrame(exp.loc[d].to_numpy(), index=cols, columns=cols)
    assert not np.allclose(got.to_numpy(), at_d.to_numpy())
    assert correlation_at_date(exp, rets.index[0], cols).isna().all().all()


def test_most_recent_before_falls_back_to_first():
    t0, t1 = pd.Timestamp("2020-01-01"), pd.Timestamp("2020-01-08")
    m0, m1 = pd.DataFrame([[1.0]]), pd.DataFrame([[2.0]])
    cl = CovarianceList([m0, m1], pd.DatetimeIndex([t0, t1]))
    one = pd.Timedelta(days=1)
    assert cl.most_recent_before(t0 - one) is m0
    assert cl.most_recent_before(t1 + one) is m1
    assert cl.most_recent_before(t1) is m0


def test_weekly_returns_columns_in_input_order():
    prices = _walks(keys=("Z", "A"))
    rets = weekly_percentage_returns(prices, prices)
    assert list(rets.columns) == ["Z", "A"]
