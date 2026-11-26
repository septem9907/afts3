from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import pytest

from afts3.reporting import __all__ as reporting_all
from afts3.reporting.report import (
    MAX_TABLE_ROWS,
    _output_table,
    _sample_line,
    format_cell,
    write_report,
)


@dataclass
class _Result:
    outputs: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)


def _returns(index):
    rng = np.random.default_rng(0)
    return pd.Series(rng.normal(0, 0.01, len(index)), index=index, name="r")


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, ""),
        (float("nan"), ""),
        (pd.NaT, ""),
        (True, "True"),
        (np.bool_(False), "False"),
        (3, "3"),
        (np.int64(7), "7"),
        (0.123456, "0.1235"),
        (np.float64(0.123456), "0.1235"),
        (pd.Timestamp("2022-08-26"), "2022-08-26"),
        (pd.Timestamp("2022-11-03 20:00"), "2022-11-03 20:00"),
        (pd.Timestamp("2022-11-03 00:30"), "2022-11-03 00:30"),
        (pd.Timestamp("2022-11-03 20:00:15"), "2022-11-03 20:00"),
        (pd.NA, ""),
        (np.datetime64("NaT", "ns"), ""),
        ("a|b", "a\\|b"),
        (("x", 1), "('x', 1)"),
    ],
    ids=lambda v: repr(v)[:20],
)
def test_format_cell(value, expected):
    assert format_cell(value) == expected


def test_reporting_exports():
    assert set(reporting_all) == {
        "write_report", "stats_table", "returns_frame", "format_cell",
        "plot_equity", "plot_drawdown",
    }  # fmt: skip


def test_report_sample_period(tmp_path):
    idx = pd.bdate_range("2020-01-01", periods=10)
    r = _returns(idx)
    r.iloc[0] = np.nan
    res = _Result({"perc_return_agg": r}, {"aggregate": {"sharpe_ratio": 0.5}})
    text = write_report(res, tmp_path, "T").read_text()
    sample = text.split("## Sample")[1].split("## Statistics")[0]
    assert "2020-01-02" in sample and "2020-01-14" in sample
    assert "- **Finite values**: 9" in sample and "00:00" not in sample


def test_sample_line_survives_object_dtype_with_na():
    idx = pd.bdate_range("2020-01-01", periods=4)
    r = pd.Series([0.01, pd.NA, -0.02, 0.0], index=idx, dtype=object, name="r")
    line = _sample_line(r)
    assert "- **Finite values**: 3" in line and "2020-01-06" in line


def test_report_sample_period_hourly(tmp_path):
    idx = pd.date_range("2022-11-03 14:00", periods=4, freq="h")
    res = _Result({"perc_return_agg": _returns(idx)}, {"aggregate": {"a": 1.0}})
    text = write_report(res, tmp_path, "T").read_text()
    assert "2022-11-03 14:00" in text and "2022-11-03 17:00" in text


def test_extra_stats_in_other_results(tmp_path):
    idx = pd.bdate_range("2020-01-01", periods=10)
    stats = {
        "aggregate": {"sharpe_ratio": 0.5, "skew": -0.1},
        "extra": {"turnover": 1.23456, "flag": True},
    }
    res = _Result({"perc_return_agg": _returns(idx)}, stats)
    text = write_report(res, tmp_path, "T").read_text()
    table = text.split("## Statistics")[1].split("## Other results")[0]
    other = text.split("## Other results")[1].split("##")[0]
    assert "extra" not in table and "turnover" not in table
    assert "| statistic | value |" in other
    assert "| turnover | 1.235 |" in other and "| flag | True |" in other


def test_outputs_shown_with_returns(tmp_path):
    idx = pd.bdate_range("2020-01-01", periods=10)
    outputs = {
        "perc_return_agg": _returns(idx),
        "weights": pd.DataFrame({"US10": [0.5]}, index=["w"]),
    }
    text = write_report(_Result(outputs, {"aggregate": {"a": 1.0}}), tmp_path, "T")
    body = text.read_text()
    assert "## Outputs" in body and "### weights" in body and "0.5" in body
    assert "perc_return_agg" not in body.split("## Outputs")[1]
    assert (tmp_path / "equity.png").exists()


def test_series_header_is_value(tmp_path):
    table = _output_table(pd.Series([1.0, 2.0], index=[2021, 2022], name="2022"))
    assert table.splitlines()[0] == "| index | value |"


def test_report_all_nan_returns(tmp_path):
    idx = pd.bdate_range("2020-01-01", periods=5)
    r = pd.Series(np.nan, index=idx, name="r")
    res = _Result({"perc_return_agg": r}, {"aggregate": {"a": float("nan")}})
    text = write_report(res, tmp_path, "T").read_text()
    assert "**Finite values**: 0" in text


def test_report_empty_output(tmp_path):
    outputs = {"empty": pd.DataFrame(), "none": pd.Series(dtype=float)}
    text = write_report(_Result(outputs, {"a": {"x": 1}}), tmp_path, "T").read_text()
    assert "### empty" in text and "*empty*" in text and "### none" in text


def test_report_odd_values_do_not_raise(tmp_path):
    times = [pd.Timestamp("2020-01-01"), pd.Timestamp("2020-01-02 10:00")]
    frame = pd.DataFrame(
        {
            "b": [True, False],
            "t": times,
            "s": ["a|b", None],
            "n": [pd.NaT, pd.Timestamp("2020-01-03")],
        }
    )
    text = write_report(_Result({"odd": frame}, {}), tmp_path, "T").read_text()
    assert "| 0 | True | 2020-01-01 | a\\|b |  |" in text
    assert "| 1 | False | 2020-01-02 10:00 |  | 2020-01-03 |" in text


def test_report_embeds_config(tmp_path):
    text = write_report(
        _Result({"x": pd.Series([1.0])}, {}), tmp_path, "T", config_text="a: 1\n"
    ).read_text()
    assert "## Config\n\n```yaml\na: 1\n```" in text


def test_rerun_overwrites_report(tmp_path):
    idx = pd.bdate_range("2020-01-01", periods=10)
    with_returns = _Result({"perc_return_agg": _returns(idx)}, {"a": {"x": 1.0}})
    write_report(with_returns, tmp_path, "First")
    (tmp_path / "notes.txt").write_text("keep")
    assert (tmp_path / "returns.parquet").exists()
    without = _Result({"t": pd.DataFrame({"a": [1]})}, {"a": {"x": 1.0}})
    path = write_report(without, tmp_path, "Second")
    assert path.read_text().startswith("# Second")
    names = {p.name for p in tmp_path.iterdir()}
    assert names == {"report.md", "notes.txt"}


def test_datetime_output_shows_last_rows():
    idx = pd.date_range("2020-01-01", periods=80, freq="D")
    table = _output_table(pd.Series(range(80), index=idx, name="x"))
    assert "2020-03-20" in table and "2020-01-01" not in table
    assert f"last {MAX_TABLE_ROWS} of 80 rows" in table


def test_other_output_shows_first_rows():
    table = _output_table(pd.DataFrame({"a": range(80)}))
    assert f"first {MAX_TABLE_ROWS} of 80 rows" in table
