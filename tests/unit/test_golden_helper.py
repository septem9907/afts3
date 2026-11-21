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
