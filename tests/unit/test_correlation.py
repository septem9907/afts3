import numpy as np
import pandas as pd
import pytest

from afts3.portfolio import correlation
from afts3.portfolio.correlation import (
    DATA_START,
    CovarianceList,
    common_index,
    correlation_at_date,
    covariance_from_correlation,
    covariance_matrices,
    diversification_multiplier,
    exponential_correlations,
    shrink_correlation,
    weekly_index,
    weekly_percentage_returns,
)
from afts3.risk.volatility import VolEstimate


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


def test_weekly_index_starts_on_or_after_data_start():
    idx = pd.bdate_range("1999-06-01", periods=600)
    s = pd.Series(np.arange(600.0), index=idx)
    grid = weekly_index({"A": s})
    assert grid[0] >= DATA_START
    assert (grid[1:] - grid[:-1] == pd.Timedelta(days=7)).all()
    assert grid[0] - DATA_START < pd.Timedelta(days=7)


def test_weekly_returns_match_reindex_ffill_for_nan_free_inputs():
    idx = pd.bdate_range("1999-06-01", periods=600)
    rng = np.random.default_rng(3)
    adj = {"A": pd.Series(100 + rng.normal(size=600).cumsum(), index=idx)}
    cur = {"A": pd.Series(100 + rng.normal(size=600).cumsum(), index=idx)}
    grid = weekly_index(adj)
    ref = adj["A"].reindex(grid, method="ffill").diff() / cur["A"].reindex(
        grid, method="ffill"
    ).shift(1)
    got = weekly_percentage_returns(adj, cur)["A"]
    pd.testing.assert_series_equal(got, ref, check_names=False)


def _cov_inputs():
    idx = pd.bdate_range("1999-06-01", periods=600)
    rng = np.random.default_rng(7)
    adj = {
        k: pd.Series(100 + rng.normal(size=600).cumsum(), index=idx)
        for k in ["Z", "A", "M"]
    }
    cur = {k: v + 50 for k, v in adj.items()}
    vols = {
        k: VolEstimate(
            pd.Series(rng.uniform(5, 20, size=600), index=idx), cur[k], True, True
        )
        for k in adj
    }
    return adj, cur, vols


def test_covariance_matrices_dates_labels_and_no_leak():
    adj, cur, vols = _cov_inputs()
    cl = covariance_matrices(adj, cur, vols)
    grid = weekly_index(adj)
    assert cl.fit_dates.equals(grid) and len(cl.matrices) == len(grid)
    for m in cl.matrices:
        assert list(m.columns) == ["Z", "A", "M"] and list(m.index) == ["Z", "A", "M"]
    k = 60
    d = grid[k]
    bumped = dict(vols)
    v = vols["Z"].values.copy()  # noqa: PD011
    v[v.index >= d] = v[v.index >= d] * 10
    bumped["Z"] = VolEstimate(v, cur["Z"], True, True)
    cl2 = covariance_matrices(adj, cur, bumped)
    pd.testing.assert_frame_equal(cl.matrices[k], cl2.matrices[k])
    assert not cl.matrices[k + 1].equals(cl2.matrices[k + 1])


def test_covariance_matrices_rejects_mismatched_keys():
    adj, cur, vols = _cov_inputs()
    vols.pop("M")
    with pytest.raises(ValueError):
        covariance_matrices(adj, cur, vols)


def test_covariance_matrices_rejects_wrong_vol_units():
    adj, cur, vols = _cov_inputs()
    vols["A"] = VolEstimate(vols["A"].values, cur["A"], False, True)
    with pytest.raises(ValueError, match="A"):
        covariance_matrices(adj, cur, vols)
    vols["A"] = VolEstimate(vols["A"].values, cur["A"], True, False)
    with pytest.raises(ValueError, match="A"):
        covariance_matrices(adj, cur, vols)


def test_correlation_at_date_reordered_columns_keep_labels():
    adj, cur, _ = _cov_inputs()
    weekly = weekly_percentage_returns(adj, cur)
    exp_corr = exponential_correlations(weekly)
    date = weekly.index[60]
    base = correlation_at_date(exp_corr, date, ["Z", "A", "M"])
    reordered = correlation_at_date(exp_corr, date, ["A", "M", "Z"])
    assert list(reordered.columns) == ["A", "M", "Z"]
    pd.testing.assert_frame_equal(reordered, base.loc[["A", "M", "Z"], ["A", "M", "Z"]])
    with pytest.raises(ValueError, match="Q"):
        correlation_at_date(exp_corr, date, ["A", "Q"])


def test_common_index_union_from_start():
    a = pd.Series(1.0, index=pd.to_datetime(["1999-12-31", "2000-01-01", "2000-01-03"]))
    b = pd.Series(1.0, index=pd.to_datetime(["2000-01-02", "2000-01-03"]))
    out = common_index({"a": a, "b": b})
    assert list(out) == list(pd.to_datetime(["2000-01-01", "2000-01-02", "2000-01-03"]))
    later = common_index({"a": a, "b": b}, start=pd.Timestamp("2000-01-03"))
    assert list(later) == [pd.Timestamp("2000-01-03")]


def test_covariance_keeps_a_nan_pair_local():
    """BUG-026: one missing pair is 0 (the shrinkage prior); nothing else changes."""
    names = list("ABC")
    nan = np.nan
    c = pd.DataFrame(
        [[1.0, nan, 0.4], [nan, 1.0, 0.5], [0.4, 0.5, 1.0]], index=names, columns=names
    )
    cov = covariance_from_correlation(c, pd.Series({"A": 0.1, "B": 0.2, "C": 0.3}))
    assert cov.loc["A", "B"] == 0.0 and cov.loc["B", "A"] == 0.0
    assert cov.loc["A", "C"] == pytest.approx(0.4 * 0.1 * 0.3)
    assert cov.loc["B", "C"] == pytest.approx(0.5 * 0.2 * 0.3)
    assert np.diag(cov.to_numpy()) == pytest.approx([0.01, 0.04, 0.09])
    assert np.isfinite(cov.to_numpy()).all()


def test_covariance_nan_diagonal_stays_nan_without_spreading():
    names = list("ABC")
    c = pd.DataFrame(np.eye(3), index=names, columns=names)
    c.loc["B", "B"] = np.nan  # B has one non-NaN? no: B has none -> without data
    c.loc["B", "A"] = c.loc["A", "B"] = np.nan
    c.loc["B", "C"] = c.loc["C", "B"] = np.nan
    cov = covariance_from_correlation(c, pd.Series(0.1, index=names))
    assert cov.loc["B"].isna().all() and cov["B"].isna().all()
    assert np.isfinite(cov.loc[["A", "C"], ["A", "C"]].to_numpy()).all()


def _four_instruments():
    """Four walks with a common factor and gaps, by name in configuration order.

    Z runs from 2000 to 2005, alone for the first three months. M starts in April
    2000; its vol starts ten weeks later and is missing in March 2004. A starts in
    October 2000 and ends in June 2002. B starts in January 2003, three years late,
    so it never overlaps A.
    """
    rng = np.random.default_rng(11)
    days = pd.bdate_range("2000-01-03", "2005-12-30")
    common = rng.normal(size=len(days))
    spans = {
        "Z": ("2000-01-03", "2005-12-30"),
        "M": ("2000-04-03", "2005-12-30"),
        "A": ("2000-10-02", "2002-06-28"),
        "B": ("2003-01-06", "2005-12-30"),
    }
    adj, cur, vols = {}, {}, {}
    for name, (first, last) in spans.items():
        steps = 0.5 * common + rng.normal(size=len(days))
        walk = pd.Series(200 + 0.5 * steps.cumsum(), index=days)
        adj[name] = walk.loc[first:last]
        cur[name] = adj[name] + 50
        vol = pd.Series(rng.uniform(0.1, 0.3, size=len(days)), index=days)
        vols[name] = vol.loc[first:last]
    vols["M"].loc[:"2000-06-09"] = np.nan
    vols["M"].loc["2004-03"] = np.nan
    vols = {name: VolEstimate(vol, cur[name], True, True) for name, vol in vols.items()}
    return adj, cur, vols


def _per_date(vols, exp_corr):
    """Shrunk correlation, sigma and covariance of every week, one date at a time.

    The slow way, from the three public functions; sigma is the last vol strictly
    before the date.
    """
    names = list(vols)
    out = []
    for date in exp_corr.index.unique(level=0):
        corr = shrink_correlation(
            correlation_at_date(exp_corr, date, names), offdiag=0.0, shrinkage=0.5
        )
        sigma = pd.Series(np.nan, index=names)
        for name in names:
            vol = vols[name].values  # noqa: PD011
            known = vol[vol.index < date]
            if len(known):
                sigma[name] = known.iloc[-1]
        out.append((corr, sigma, covariance_from_correlation(corr, sigma)))
    return out


def _assert_equal_to_per_date(got, per_date):
    """Same labels, same missing entries, values within a relative 1e-12."""
    assert len(got.matrices) == len(got.fit_dates) == len(per_date) > 0
    for matrix, (_, _, want) in zip(got.matrices, per_date, strict=True):
        pd.testing.assert_frame_equal(matrix, want, rtol=1e-12, atol=0)


def test_covariance_matrices_match_the_per_date_functions():
    adj, cur, vols = _four_instruments()
    weekly = weekly_percentage_returns(adj, cur)
    per_date = _per_date(vols, exponential_correlations(weekly))

    # the data really holds every case, otherwise the comparison proves little
    known_corr = pd.DataFrame([c.notna().sum() for c, _, _ in per_date])
    sigma = pd.DataFrame([s for _, s, _ in per_date])
    has_data = pd.DataFrame([np.diag(m) for _, _, m in per_date]).notna()
    has_data.columns = list(adj)
    assert set(has_data.sum(axis=1)) == {0, 1, 2, 3, 4}
    assert not has_data.iloc[0].any()
    alone = (known_corr["Z"] == 1) & sigma["Z"].notna()
    assert alone.any() and not has_data.loc[alone, "Z"].any()
    no_vol = (known_corr["M"] >= 2) & sigma["M"].isna()
    middle = no_vol & has_data["M"].cummax()
    assert middle.any() and has_data["M"].iloc[-1]
    pair = pd.Series([c.loc["A", "B"] for c, _, _ in per_date])
    missing_pair = pair.isna() & has_data["A"] & has_data["B"]
    assert missing_pair.any()

    got = covariance_matrices(adj, cur, vols)
    assert got.fit_dates.equals(weekly.index)
    _assert_equal_to_per_date(got, per_date)
    for week in np.flatnonzero(missing_pair):
        assert got.matrices[week].loc["A", "B"] == 0.0


def test_covariance_matrices_of_one_instrument_are_nan():
    """One instrument never has two correlations, so it never has data (NOTE-016)."""
    adj, cur, vols = ({"Z": one["Z"]} for one in _cov_inputs())
    exp_corr = exponential_correlations(weekly_percentage_returns(adj, cur))
    assert (exp_corr["Z"].dropna() == 1).all() and exp_corr["Z"].notna().sum() > 50
    got = covariance_matrices(adj, cur, vols)
    _assert_equal_to_per_date(got, _per_date(vols, exp_corr))
    for matrix in got.matrices:
        assert list(matrix.index) == list(matrix.columns) == ["Z"]
        assert np.isnan(matrix.loc["Z", "Z"])


def test_covariance_matrices_treat_odd_values_like_the_per_date_functions(monkeypatch):
    """Infinite and zero vols, an infinite correlation and a missing diagonal."""
    adj, cur, vols = _cov_inputs()
    vol = {name: one.values.copy() for name, one in vols.items()}  # noqa: PD011
    vol["Z"].iloc[300:340] = np.inf
    vol["A"].iloc[320:360] = 0.0
    vols = {name: VolEstimate(vol[name], cur[name], True, True) for name in vol}
    exp_corr = exponential_correlations(weekly_percentage_returns(adj, cur))
    weeks = exp_corr.index.unique(level=0)
    exp_corr.loc[(weeks[60], "M"), "M"] = np.nan
    exp_corr.loc[(weeks[70], "Z"), "M"] = np.inf
    exp_corr.loc[(weeks[70], "M"), "Z"] = np.inf
    monkeypatch.setattr(correlation, "exponential_correlations", lambda _: exp_corr)

    with np.errstate(invalid="ignore"):  # infinity times zero
        per_date = _per_date(vols, exp_corr)
        got = covariance_matrices(adj, cur, vols)
    _assert_equal_to_per_date(got, per_date)
    # week 61 reads the correlations of week 60: only the diagonal entry is missing
    no_diagonal = got.matrices[61]
    assert np.isnan(no_diagonal.loc["M", "M"])
    assert no_diagonal.isna().sum().sum() == 1
    assert np.isinf(got.matrices[71].loc["Z", "M"])
    both = [
        week
        for week, (_, sigma, _) in enumerate(per_date)
        if np.isinf(sigma["Z"]) and sigma["A"] == 0
    ]
    assert both
    for week in both:
        assert np.isinf(got.matrices[week].loc["Z", "Z"])
        assert got.matrices[week].loc["Z", "A"] == 0


@pytest.mark.parametrize(
    "broken",
    [
        lambda exp_corr: exp_corr.drop(index=exp_corr.index[30:33]),
        lambda exp_corr: exp_corr.sort_index(level=1),
        lambda exp_corr: exp_corr.sort_index(),
        lambda exp_corr: exp_corr.sort_index(axis=1),
    ],
    ids=[
        "one week missing",
        "sorted by instrument",
        "instruments in another order within each week",
        "columns in another order",
    ],
)
def test_covariance_matrices_need_one_block_per_week(monkeypatch, broken):
    adj, cur, vols = _cov_inputs()
    whole = exponential_correlations(weekly_percentage_returns(adj, cur))
    exp_corr = broken(whole)
    assert not exp_corr.equals(whole)
    monkeypatch.setattr(correlation, "exponential_correlations", lambda _: exp_corr)
    with pytest.raises(ValueError, match="one block per week"):
        covariance_matrices(adj, cur, vols)


def test_covariance_matrices_can_be_changed_one_at_a_time():
    adj, cur, vols = _cov_inputs()
    untouched = covariance_matrices(adj, cur, vols).matrices
    got = covariance_matrices(adj, cur, vols).matrices
    got[60].loc["Z", "A"] = 99.0
    got[60].index.name = "mine"
    assert got[60].loc["Z", "A"] == 99.0
    for matrix in got:  # row by row in memory: another order changes last digits
        assert matrix.to_numpy().flags.c_contiguous
    for week in (59, 61):
        pd.testing.assert_frame_equal(got[week], untouched[week], check_exact=True)
