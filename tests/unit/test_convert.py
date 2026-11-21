import pandas as pd
import pytest

from afts3.data.convert import build_catalogue, convert_all
from afts3.data.schemas import (
    CARRY,
    CATALOGUE,
    DAILY_PRICES,
    EXAMPLE_RETURNS,
    FX,
    HOURLY_PRICES,
    validate,
)
from tests.conftest import REPO_ROOT

CSV_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "csv"


def test_carry_keeps_partial_rows(tmp_path):
    convert_all(CSV_FIXTURES, tmp_path, allow_missing=True)
    df = pd.read_parquet(tmp_path / "carry" / "us10.parquet")
    validate(df, CARRY)
    assert str(df["price_contract"].dtype) == "Int64"
    assert "forward" in df.columns  # us10 has FORWARD
    assert len(df) == 30  # no rows dropped
    assert df["carry"].isna().any()


def test_daily_renames_underlying_and_handles_column_order(tmp_path):
    convert_all(CSV_FIXTURES, tmp_path, allow_missing=True)
    df = pd.read_parquet(tmp_path / "prices" / "daily" / "us5.parquet")
    assert list(df.columns) == ["date", "adjusted", "current"]
    validate(df, DAILY_PRICES)


def test_other_tables_convert_and_validate(tmp_path):
    written = convert_all(CSV_FIXTURES, tmp_path, allow_missing=True)
    names = {p.relative_to(tmp_path).as_posix() for p in written}
    assert "prices/daily/sp500_micro.parquet" in names
    assert "prices/hourly/sp500_micro.parquet" in names
    assert "carry/sp500_micro.parquet" in names
    assert "fx/eurusd.parquet" in names
    assert "instruments/catalogue.parquet" in names
    validate(
        pd.read_parquet(tmp_path / "prices" / "hourly" / "sp500_micro.parquet"),
        HOURLY_PRICES,
    )
    validate(pd.read_parquet(tmp_path / "fx" / "eurusd.parquet"), FX)
    validate(
        pd.read_parquet(tmp_path / "returns" / "example_instrument_returns.parquet"),
        EXAMPLE_RETURNS,
    )
    validate(pd.read_parquet(tmp_path / "instruments" / "catalogue.parquet"), CATALOGUE)


def test_catalogue_contains_series_and_config_codes():
    cat = build_catalogue(CSV_FIXTURES / "instrument_config.csv")
    validate(cat, CATALOGUE)
    assert cat["instrument_code"].is_unique and len(cat) == 21
    row = cat.set_index("instrument_code").loc["US10"]
    assert row["multiplier"] == 1000 and row["ib_symbol"] == "ZN"
    assert row["sr_cost"] > 0


def test_convert_all_strict_names_missing_files(tmp_path):
    with pytest.raises(FileNotFoundError, match=r"us2\.csv") as exc:
        convert_all(CSV_FIXTURES, tmp_path)
    assert "vix3_carry.csv" in str(exc.value)


def test_fx_late_stamps_floored_to_date_keep_last(tmp_path):
    csv = tmp_path / "eur_fx.csv"
    csv.write_text(
        "index,price\n"
        "2019-10-23,1.10\n"
        "2019-10-24 00:00:00,1.11\n"
        "2019-10-24 23:00:00,1.12\n"
        "2019-10-25 23:00:00,1.13\n"
    )
    from afts3.data.convert import _fx

    df = _fx(csv)
    assert df["date"].tolist() == list(
        pd.to_datetime(["2019-10-23", "2019-10-24", "2019-10-25"])
    )
    assert df["rate"].tolist() == [1.10, 1.12, 1.13]


def test_stored_eur_fx_dates_are_all_midnight():
    from afts3.data.parquet import ParquetRepository

    idx = ParquetRepository().fx_rate("EUR").index
    assert (idx == idx.normalize()).all()
