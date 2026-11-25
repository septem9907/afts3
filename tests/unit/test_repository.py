import dataclasses

import pandas as pd
import pytest

from afts3.data.parquet import ParquetRepository
from afts3.timeseries import align_to_index


def test_daily_prices_shape():
    df = ParquetRepository().daily_prices("SP500_micro")
    assert list(df.columns) == ["adjusted", "current"]
    assert df.index.is_monotonic_increasing
    assert df.index.name == "date"
    assert df.index[0] == pd.Timestamp("1982-09-14")


def test_unknown_code_lists_available():
    with pytest.raises(KeyError, match="available: .*SP500_micro"):
        ParquetRepository().daily_prices("SP500")


def test_unknown_series_code_lists_canonical_form():
    with pytest.raises(KeyError, match="available: .*VIX_C1"):
        ParquetRepository().carry("nope")


def test_root_from_env_and_other_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert ParquetRepository().available("daily")
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("AFTS3_DATA", str(empty))
    assert ParquetRepository().available("daily") == []
    assert ParquetRepository().available("fx") == []


def test_missing_data_root_raises(tmp_path, monkeypatch):
    missing = tmp_path / "nope"
    with pytest.raises(FileNotFoundError, match="nope.*AFTS3_DATA"):
        ParquetRepository(missing)
    monkeypatch.setenv("AFTS3_DATA", str(missing))
    with pytest.raises(FileNotFoundError, match="AFTS3_DATA"):
        ParquetRepository()


def test_catalogue_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="catalogue.parquet"):
        ParquetRepository(tmp_path).catalogue()


def test_explicit_root_beats_env(tmp_path, monkeypatch):
    real = ParquetRepository().root
    monkeypatch.setenv("AFTS3_DATA", str(tmp_path))
    assert ParquetRepository(real).available("daily")


def test_lookup_case_insensitive():
    repo = ParquetRepository()
    assert repo.daily_prices("sp500_MICRO").equals(repo.daily_prices("SP500_micro"))


def test_usd_fx_is_constant_one():
    idx = pd.date_range("2000-01-03", periods=3, freq="B")
    assert align_to_index(ParquetRepository().fx_rate("USD"), idx).eq(1.0).all()


def test_eur_fx_series():
    s = ParquetRepository().fx_rate("EUR")
    assert s.index.name == "date" and s.dtype == "float64" and len(s) > 100


def test_hourly_and_carry_and_returns():
    repo = ParquetRepository()
    h = repo.hourly_prices("SP500_micro")
    assert isinstance(h, pd.Series) and h.index.name == "datetime"
    c = repo.carry("VIX_C1")
    assert c.index.name == "date" and {"price", "carry"} <= set(c.columns)
    r = repo.example_returns()
    assert r.index.name == "date" and r.shape[1] == 16


def test_available_lists_stems():
    repo = ParquetRepository()
    assert "sp500_micro" in repo.available("daily")
    assert "eurusd" in repo.available("fx")
    assert set(repo.available("hourly")) == {"sp500_micro", "us2", "us10"}


def test_catalogue_resolves_series_codes():
    cat = ParquetRepository().catalogue()
    assert cat.get("VIX_C2").instrument_code == "VIX"
    assert cat.get("SP500_micro").multiplier == 5
    bonds = {"US2", "US5", "US10", "BTP", "BUND", "EDOLLAR"}
    assert set(cat.by_asset_class("Bond")) >= bonds


def test_instrument_frozen_and_none_for_nan():
    cat = ParquetRepository().catalogue()
    assert len(cat.codes()) == 21 and len(cat.to_frame()) == 21
    ins = cat.get("SP500_micro")
    with pytest.raises(dataclasses.FrozenInstanceError):
        ins.multiplier = 1.0  # type: ignore[misc]
    nulls = [
        getattr(cat.get(c), f.name)
        for c in cat.codes()
        for f in dataclasses.fields(ins)
    ]
    assert not any(v is not None and pd.isna(v) for v in nulls)
    assert any(v is None for v in nulls)


def test_catalogue_unknown_code():
    with pytest.raises(KeyError):
        ParquetRepository().catalogue().get("NOPE")


def test_hourly_prices_keep_the_time_of_day():
    """BUG-027: the original parsed hourly stamps with the daily format."""
    h = ParquetRepository().hourly_prices("SP500_micro")
    assert h.index[0] == pd.Timestamp("2013-10-15 20:00:00")
    assert h.index[-1] == pd.Timestamp("2022-11-03 20:00:00")
    assert h.index.is_monotonic_increasing and h.index.is_unique
    assert len(set(h.index.hour)) > 1 and len(set(h.index.normalize())) < len(h)
