import pandas as pd
from tools.golden.fixture_io import read_fixture, write_fixture


def test_roundtrip(tmp_path):
    idx = pd.date_range("2020-01-01", periods=3, freq="B")
    s = pd.Series([1.0, float("nan"), 3.0], index=idx)
    df = pd.DataFrame({"a": [1.0, 2.0, 3.0]}, index=idx)
    write_fixture(
        tmp_path,
        "x",
        {"s": s, "df": df},
        {"daily": {"sharpe_ratio": 0.5}},
        {"workarounds": []},
    )
    fx = read_fixture(tmp_path, "x")
    pd.testing.assert_series_equal(
        fx.series("s"), s, check_names=False, check_freq=False
    )
    pd.testing.assert_frame_equal(fx.frame("df"), df, check_freq=False)
    assert fx.stats["daily"]["sharpe_ratio"] == 0.5
    assert sorted(fx.names()) == ["df", "s"]
