from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from tools.golden.fixture_io import read_fixture, write_fixture

from tests.golden import assert_matches_golden

DAYS = pd.bdate_range("2020-01-01", periods=5)


def _golden(tmp_path):
    series = pd.Series([1.0, np.nan, 3.0, 4.0, 5.0], index=DAYS)
    write_fixture(tmp_path, "r", {"x": series}, {"g": {"a": 1.0}}, {})
    return read_fixture(tmp_path, "r"), series


def _result(series):
    return SimpleNamespace(outputs={"x": series}, stats={"g": {"a": 1.0}})


def test_exact_match_with_extra_nan_rows_passes(tmp_path):
    golden, series = _golden(tmp_path)
    extra = pd.Series([np.nan], index=pd.DatetimeIndex(["2019-01-01"]))
    assert_matches_golden(_result(pd.concat([extra, series])), golden)


def test_missing_golden_date_fails(tmp_path):
    golden, series = _golden(tmp_path)
    with pytest.raises(AssertionError, match="missing"):
        assert_matches_golden(_result(series.iloc[1:]), golden)


def test_extra_non_nan_row_fails(tmp_path):
    golden, series = _golden(tmp_path)
    extra = pd.Series([9.0], index=pd.DatetimeIndex(["2021-01-01"]))
    with pytest.raises(AssertionError, match="outside the golden index"):
        assert_matches_golden(_result(pd.concat([series, extra])), golden)


def test_string_columns_compared_exactly(tmp_path):
    frame = pd.DataFrame({"s": ["a|b", "c"], "x": [1.0, 2.0]})
    write_fixture(tmp_path, "r", {"t": frame}, {}, {})
    golden = read_fixture(tmp_path, "r")
    assert_matches_golden(SimpleNamespace(outputs={"t": frame}, stats={}), golden)
    wrong = frame.assign(s=["a|b", "d"])
    with pytest.raises(AssertionError, match="s"):
        assert_matches_golden(SimpleNamespace(outputs={"t": wrong}, stats={}), golden)
    near = frame.assign(x=[1.0, 2.1])
    with pytest.raises(AssertionError):
        assert_matches_golden(SimpleNamespace(outputs={"t": near}, stats={}), golden)


def test_unpriced_rows_ok_skips_nan_on_unpriced_dates_only(tmp_path):
    golden, series = _golden(tmp_path)  # golden holds 1, NaN, 3, 4, 5
    priced = DAYS.delete(2)  # the instrument has no price on DAYS[2]
    actual = series.copy()
    actual.iloc[2] = np.nan  # the port has NaN where it has no price
    assert_matches_golden(_result(actual), golden, unpriced_rows_ok={"x": priced})


def test_unpriced_rows_ok_still_fails_on_nan_at_priced_date(tmp_path):
    golden, series = _golden(tmp_path)
    actual = series.copy()
    actual.iloc[2] = np.nan  # DAYS[2] is priced: a real regression
    with pytest.raises(AssertionError):
        assert_matches_golden(_result(actual), golden, unpriced_rows_ok={"x": DAYS})


def test_single_column_output_with_other_column_name_compares(tmp_path):
    golden, series = _golden(tmp_path)
    frame = series.to_frame("other")
    result = SimpleNamespace(outputs={"x": frame}, stats={"g": {"a": 1.0}})
    assert_matches_golden(result, golden)
    frame.iloc[0, 0] = 99.0
    with pytest.raises(AssertionError):
        assert_matches_golden(result, golden)


def test_skip_stats_by_name_and_by_group_pair(tmp_path):
    series = pd.Series([1.0, 2.0], index=DAYS[:2])
    stats = {"g": {"a": 1.0}, "h": {"a": 1.0}}
    write_fixture(tmp_path, "r", {"x": series}, stats, {})
    golden = read_fixture(tmp_path, "r")

    def result(g_a, h_a):
        return SimpleNamespace(
            outputs={"x": series}, stats={"g": {"a": g_a}, "h": {"a": h_a}}
        )

    with pytest.raises(AssertionError, match="g.a"):
        assert_matches_golden(result(9.0, 1.0), golden)
    assert_matches_golden(result(9.0, 9.0), golden, skip_stats={"a"})
    assert_matches_golden(result(9.0, 1.0), golden, skip_stats={("g", "a")})
    # a pair skips only its own group
    with pytest.raises(AssertionError, match="h.a"):
        assert_matches_golden(result(9.0, 9.0), golden, skip_stats={("g", "a")})
