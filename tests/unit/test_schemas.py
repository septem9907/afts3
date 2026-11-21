import pandas as pd
import pytest

from afts3.data.schemas import CARRY, FX, SchemaError, validate


def test_validate_rejects_unsorted_time():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-02", "2020-01-01"]).astype(
                "datetime64[ns]"
            ),
            "rate": [1.0, 1.1],
        }
    )
    with pytest.raises(SchemaError, match="increasing"):
        validate(df, FX)


def test_validate_rejects_duplicate_and_null_time():
    dup = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-01", "2020-01-01"]).astype(
                "datetime64[ns]"
            ),
            "rate": [1.0, 1.1],
        }
    )
    with pytest.raises(SchemaError, match="duplicate"):
        validate(dup, FX)
    null = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-01", None]).astype("datetime64[ns]"),
            "rate": [1.0, 1.1],
        }
    )
    with pytest.raises(SchemaError, match="null"):
        validate(null, FX)


def test_validate_rejects_missing_column_and_wrong_dtype():
    dates = pd.to_datetime(["2020-01-01", "2020-01-02"]).astype("datetime64[ns]")
    with pytest.raises(SchemaError, match="missing"):
        validate(pd.DataFrame({"date": dates}), FX)
    with pytest.raises(SchemaError, match="dtype"):
        validate(pd.DataFrame({"date": dates, "rate": [1, 2]}), FX)


def test_validate_optional_columns_may_be_absent():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-01"]).astype("datetime64[ns]"),
            "price": [1.0],
            "carry": [1.0],
            "price_contract": pd.array([20200300], dtype="Int64"),
            "carry_contract": pd.array([20200600], dtype="Int64"),
        }
    )
    validate(df, CARRY)


def test_validate_rejects_wrong_time_resolution():
    df = pd.DataFrame(
        {"date": pd.to_datetime(["2020-01-01"]).astype("datetime64[us]"), "rate": [1.0]}
    )
    with pytest.raises(SchemaError, match="datetime64"):
        validate(df, FX)


def test_validate_rejects_stray_column():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-01"]).astype("datetime64[ns]"),
            "rate": [1.0],
            "extra": [2.0],
        }
    )
    with pytest.raises(SchemaError, match="unexpected"):
        validate(df, FX)


def test_validate_rejects_non_midnight_date_column():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-01 00:00", "2020-01-02 23:00"]).astype(
                "datetime64[ns]"
            ),
            "rate": [1.0, 1.1],
        }
    )
    with pytest.raises(SchemaError, match="midnight"):
        validate(df, FX)
