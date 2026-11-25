import numpy as np
import pandas as pd
import pytest

from afts3.portfolio.correlation import CovarianceList
from afts3.portfolio.risk import portfolio_risk, position_weights

DATES = pd.date_range("2020-01-06", periods=4, freq="D")


def _cov(vol_a: float, vol_b: float, corr: float) -> pd.DataFrame:
    cov = corr * vol_a * vol_b
    return pd.DataFrame(
        [[vol_a**2, cov], [cov, vol_b**2]], index=["A", "B"], columns=["A", "B"]
    )


def _list(matrices, fit_dates) -> CovarianceList:
    return CovarianceList(list(matrices), pd.DatetimeIndex(fit_dates))


def _weights(a, b, dates=DATES) -> pd.DataFrame:
    return pd.DataFrame({"A": a, "B": b}, index=dates, dtype=float)


def test_position_weights_hand_value():
    prices = {"A": pd.Series([100.0, 110.0], index=DATES[:2])}
    fx = {"A": pd.Series([2.0], index=DATES[:1])}
    positions = {"A": pd.Series([3.0, -1.0], index=DATES[:2])}
    out = position_weights(positions, prices, fx, {"A": 5.0}, capital=10_000.0)
    # 3 contracts x 5 x 100 x 2 / 10 000 = 0.3; -1 x 5 x 110 x 2 (FX held) / 10 000
    assert list(out.columns) == ["A"]
    assert list(out.index) == list(DATES[:2])
    assert out["A"].tolist() == pytest.approx([0.3, -0.11])


def test_position_weights_holds_last_position_after_it_ends():
    prices = {
        "A": pd.Series(100.0, index=DATES),
        "B": pd.Series(10.0, index=DATES),
    }
    fx = {"A": pd.Series(1.0, index=DATES), "B": pd.Series(1.0, index=DATES)}
    positions = {
        "B": pd.Series([2.0, 4.0], index=DATES[:2]),
        "A": pd.Series(1.0, index=DATES),
    }
    out = position_weights(positions, prices, fx, {"A": 1.0, "B": 1.0}, 1000.0)
    assert list(out.columns) == ["B", "A"]  # `positions` order
    assert out["B"].tolist() == pytest.approx([0.02, 0.04, 0.04, 0.04])


def test_portfolio_risk_two_assets():
    weights = _weights([0.5] * 4, [0.5] * 4)
    fit = [DATES[0] - pd.Timedelta(days=1)]
    for corr, expected in [(0.0, np.sqrt(0.01 + 0.0025)), (1.0, 0.15)]:
        cov = _list([_cov(0.2, 0.1, corr)], fit)
        assert portfolio_risk(weights, cov).tolist() == pytest.approx([expected] * 4)
    assert expected == pytest.approx(0.15)
    short = _weights([0.5] * 4, [-0.5] * 4)
    cov = _list([_cov(0.2, 0.1, 1.0)], fit)
    assert portfolio_risk(short, cov).tolist() == pytest.approx([0.05] * 4)


def test_unknown_covariance_for_held_asset_is_nan():
    nan_row = _cov(0.2, 0.1, 0.0)
    nan_row.loc["B", :] = np.nan
    nan_row.loc[:, "B"] = np.nan
    cov = _list([nan_row], [DATES[0] - pd.Timedelta(days=1)])
    weights = _weights([0.5, 0.5, 0.5, 0.5], [0.5, 0.0, np.nan, 0.5])
    out = portfolio_risk(weights, cov)
    assert np.isnan(out.iloc[0]) and np.isnan(out.iloc[3])
    # B flat or missing: only A counts
    assert out.iloc[1] == pytest.approx(0.1) and out.iloc[2] == pytest.approx(0.1)


def test_flat_portfolio_has_zero_risk():
    weights = _weights([0.0, np.nan, 0.0, 0.0], [0.0, np.nan, np.nan, 0.0])
    unknown = _list([_cov(0.2, 0.1, 0.0) * np.nan], [DATES[0] - pd.Timedelta(days=9)])
    out = portfolio_risk(weights, unknown)
    assert out.tolist() == [0.0, 0.0, 0.0, 0.0]
    assert out.index.equals(weights.index)


def test_risk_uses_covariance_before_date():
    # fitted on DATES[1]: it applies from DATES[2] on, not on DATES[1] itself
    fits = [DATES[0] - pd.Timedelta(days=1), DATES[1]]
    cov = _list([_cov(0.2, 0.1, 1.0), _cov(0.4, 0.2, 1.0)], fits)
    out = portfolio_risk(_weights([0.5] * 4, [0.5] * 4), cov)
    assert out.tolist() == pytest.approx([0.15, 0.15, 0.3, 0.3])


def test_missing_column_raises():
    cov = _list([_cov(0.2, 0.1, 0.0)], [DATES[0]])
    with pytest.raises(ValueError, match="C"):
        portfolio_risk(pd.DataFrame({"C": [1.0]}, index=DATES[:1]), cov)


def test_no_fit_date_before_the_date_is_nan_not_the_later_matrix():
    # the only matrix is fitted after the first two days: using it would look ahead
    cov = _list([_cov(0.2, 0.1, 1.0)], [DATES[2]])
    weights = _weights([0.5, 0.0, 0.5, 0.5], [0.5, 0.0, 0.5, 0.5])
    out = portfolio_risk(weights, cov)
    assert np.isnan(out.iloc[0])
    assert out.iloc[1] == 0.0  # flat day
    assert np.isnan(out.iloc[2])  # fitted ON the date: not strictly before
    assert out.iloc[3] == pytest.approx(0.15)


def test_empty_covariance_list_raises():
    empty = _list([], pd.DatetimeIndex([]))
    with pytest.raises(ValueError, match="empty covariance list"):
        portfolio_risk(_weights([0.5] * 4, [0.5] * 4), empty)


def test_weight_columns_follow_label_order_not_matrix_order():
    cov = _list([_cov(0.2, 0.1, 0.0)], [DATES[0] - pd.Timedelta(days=1)])
    weights = pd.DataFrame({"B": [1.0], "A": [0.0]}, index=DATES[:1])
    # all in B (vol 0.1); reading the matrix in its own order would give 0.2
    assert portfolio_risk(weights, cov).iloc[0] == pytest.approx(0.1)


def test_negative_variance_tolerance():
    fit = [DATES[0] - pd.Timedelta(days=1)]
    tiny = pd.DataFrame([[-1e-14]], index=["A"], columns=["A"])
    weights = pd.DataFrame({"A": [1.0]}, index=DATES[:1])
    assert portfolio_risk(weights, _list([tiny], fit)).iloc[0] == 0.0
    bad = pd.DataFrame([[-1e-6]], index=["A"], columns=["A"])
    with pytest.raises(ValueError, match="negative variance"):
        portfolio_risk(weights, _list([bad], fit))


def test_infinite_weight_raises():
    cov = _list([_cov(0.2, 0.1, 0.0)], [DATES[0] - pd.Timedelta(days=1)])
    with pytest.raises(ValueError, match="infinite"):
        portfolio_risk(_weights([np.inf] * 4, [0.5] * 4), cov)


def _universe_with_a_missing_pair():
    """A ends in 2000-06, B starts in 2001-01 (a pair with no overlap); C, D run on."""
    from afts3.portfolio.correlation import covariance_matrices
    from afts3.risk.volatility import VolEstimate

    rng = np.random.default_rng(3)
    full = pd.bdate_range("1999-06-01", "2002-12-31")
    spans = {
        "A": full[full <= "2000-06-30"],
        "B": full[full >= "2001-01-01"],
        "C": full,
        "D": full,
    }
    adjusted = {
        k: pd.Series(100 + rng.normal(size=len(i)).cumsum(), index=i)
        for k, i in spans.items()
    }
    current = {k: v + 50 for k, v in adjusted.items()}
    vols = {
        k: VolEstimate(pd.Series(10.0, index=spans[k]), current[k], True, True)
        for k in spans
    }
    return covariance_matrices(adjusted, current, vols)


def test_portfolio_risk_with_a_missing_pair():
    """BUG-026: instruments with data get a finite risk next to a missing pair."""
    covariances = _universe_with_a_missing_pair()
    dates = pd.bdate_range("2001-09-03", periods=5)
    weights = pd.DataFrame(0.0, index=dates, columns=list("ABCD"))
    weights["C"] = 0.5
    weights["D"] = 0.5
    risk = portfolio_risk(weights, covariances)
    assert np.isfinite(risk).all() and (risk > 0).all()
    both = weights.assign(A=0.1, B=0.1)  # holding the pair itself
    assert np.isfinite(portfolio_risk(both, covariances)).all()
