"""Store format helpers and ``write_store``."""

import numpy as np
import pandas as pd
import pytest

from afts3.integrations.pysystemtrade.formats import (
    contracts_to_int64,
    daily_index,
    fx_identifier,
    int64_to_contracts,
)
from afts3.integrations.pysystemtrade.store import write_store
from tests.fakes import FakeRepository


def _stamps(*times: str, unit: str = "ns") -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.to_datetime(list(times)).astype(f"datetime64[{unit}]"))


def test_daily_index_keeps_last_observation_per_day():
    idx = _stamps("2026-12-03 15:00", "2026-12-03 23:00", "2026-12-04 23:00")
    out = daily_index(pd.Series([1.0, 2.0, 3.0], index=idx))
    assert list(out.index) == [pd.Timestamp("2026-12-03"), pd.Timestamp("2026-12-04")]
    assert out.tolist() == [2.0, 3.0]
    assert out.index.name == "date" and str(out.index.dtype) == "datetime64[ns]"


def test_daily_index_sorts_before_keeping_last():
    idx = _stamps("2026-12-03 23:00", "2026-12-03 15:00")
    out = daily_index(pd.DataFrame({"a": [2.0, 1.0]}, index=idx))
    assert out["a"].tolist() == [2.0]


def test_daily_index_converts_us_unit_to_ns():
    idx = _stamps("2026-12-03", "2026-12-04", unit="us")
    assert str(idx.dtype) == "datetime64[us]"
    out = daily_index(pd.Series([1.0, 2.0], index=idx))
    assert str(out.index.dtype) == "datetime64[ns]"


def test_daily_index_refuses_tz_aware():
    idx = pd.DatetimeIndex(["2026-12-03"], tz="UTC")
    with pytest.raises(ValueError, match="tz-aware"):
        daily_index(pd.Series([1.0], index=idx))


def test_daily_index_refuses_missing_stamp():
    idx = pd.DatetimeIndex(["2026-12-03", pd.NaT])
    with pytest.raises(ValueError, match="missing time stamp"):
        daily_index(pd.Series([1.0, 2.0], index=idx))


@pytest.mark.parametrize("raw", ["", "nan", None, np.nan, pd.NA])
def test_contracts_to_int64_missing(raw):
    out = contracts_to_int64(pd.Series(["20221200", raw], dtype=object))
    assert str(out.dtype) == "Int64"
    assert out.iloc[0] == 20221200 and out.isna().tolist() == [False, True]


def test_contracts_to_int64_accepts_integral_numbers():
    out = contracts_to_int64(pd.Series([20221200.0, 20230300]))
    assert out.tolist() == [20221200, 20230300]


@pytest.mark.parametrize("bad", ["2022120", "202212000", "2022-12", "abc", 2022.5])
def test_contracts_to_int64_rejects_bad_value(bad):
    with pytest.raises(ValueError, match=str(bad)):
        contracts_to_int64(pd.Series([bad], dtype=object))


def test_int64_to_contracts_round_trip():
    ids = pd.Series(pd.array([20221200, None, 20230300], dtype="Int64"))
    text = int64_to_contracts(ids)
    assert text.tolist() == ["20221200", "", "20230300"]
    assert contracts_to_int64(text).equals(ids)


def test_fx_identifier():
    assert fx_identifier("EUR") == "EURUSD"
    assert fx_identifier("eur") == "EURUSD"


def test_write_store_layout(tmp_path):
    repo = FakeRepository()
    paths = write_store(repo, ["AAA"], tmp_path, ["EUR"])
    expected = [
        tmp_path / "futures_adjusted_prices" / "AAA.parquet",
        tmp_path / "futures_multiple_prices" / "AAA.parquet",
        tmp_path / "spotfx_prices" / "EURUSD.parquet",
    ]
    assert paths == expected and all(p.is_file() for p in paths)
    adjusted = pd.read_parquet(expected[0])
    assert adjusted.index.name == "index" and list(adjusted.columns) == ["price"]
    assert str(adjusted.index.dtype) == "datetime64[us]"
    multiple = pd.read_parquet(expected[1])
    assert multiple.index.name == "index"
    assert set(multiple.columns) == {
        "CARRY", "CARRY_CONTRACT", "PRICE", "PRICE_CONTRACT",
        "FORWARD", "FORWARD_CONTRACT",
    }  # fmt: skip
    assert multiple["PRICE"].dtype == "float64"
    assert multiple["PRICE_CONTRACT"].iloc[0] == "20200300"
    assert (multiple["FORWARD_CONTRACT"] == "").all()
    assert multiple["FORWARD"].isna().all()
    fx = pd.read_parquet(expected[2])
    assert list(fx.columns) == ["price"] and fx.index.name == "index"
