import pandas as pd

from afts3.reporting.report import MAX_TABLE_ROWS, _output_table


def test_datetime_output_shows_last_rows():
    idx = pd.date_range("2020-01-01", periods=80, freq="D")
    table = _output_table(pd.Series(range(80), index=idx, name="x"))
    assert "2020-03-20" in table and "2020-01-01" not in table
    assert f"last {MAX_TABLE_ROWS} of 80 rows" in table


def test_other_output_shows_first_rows():
    table = _output_table(pd.DataFrame({"a": range(80)}))
    assert f"first {MAX_TABLE_ROWS} of 80 rows" in table
