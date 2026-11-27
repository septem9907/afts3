import pandas as pd
import pytest

from afts3.data.parquet import ParquetRepository
from afts3.timeseries import align_to_index, known_next_day, values_before


def test_usd_placeholder_aligned_to_real_dates_is_all_one():
    repo = ParquetRepository()
    idx = repo.daily_prices("SP500_micro").index
    out = align_to_index(repo.fx_rate("USD"), idx)
    assert out.index.equals(idx)
    assert out.notna().all() and out.eq(1.0).all()


def test_eur_fx_aligned_to_eurostx_dates():
    repo = ParquetRepository()
    fx = repo.fx_rate("EUR")
    idx = repo.daily_prices("EUROSTX").index
    out = align_to_index(fx, idx)
    after = idx >= fx.index[0]
    assert out[after].notna().all()
    assert out[~after].isna().all()
    for d in idx[after][::500]:
        assert out[d] == fx[fx.index <= d].iloc[-1]


def test_target_before_first_value_is_nan():
    s = pd.Series([1.0, 2.0], index=pd.to_datetime(["2020-01-02", "2020-01-06"]))
    idx = pd.to_datetime(["2020-01-01", "2020-01-02", "2020-01-03", "2020-01-07"])
    out = align_to_index(s, idx)
    assert pd.isna(out.iloc[0])
    assert out.iloc[1:].tolist() == [1.0, 1.0, 2.0]


def test_values_before_is_strict_and_keeps_nan():
    s = pd.Series(
        [1.0, float("nan"), 3.0],
        index=pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]),
    )
    dates = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"])
    out = values_before(s, pd.DatetimeIndex(dates))
    assert out.index.equals(pd.DatetimeIndex(dates))
    assert out.isna().tolist() == [True, False, True, False]
    assert out.iloc[1] == 1.0 and out.iloc[3] == 3.0


def test_values_before_needs_monotonic_index():
    s = pd.Series([1.0, 2.0], index=pd.to_datetime(["2024-01-02", "2024-01-01"]))
    with pytest.raises(ValueError, match="monotonic"):
        values_before(s, pd.DatetimeIndex(["2024-01-03"]))


def test_known_next_day_shifts_stamps_not_values():
    daily = pd.Series(
        [1.0, 2.0, 3.0],
        index=pd.to_datetime(["2020-01-01", "2020-01-02", "2020-01-06"]),
    )
    out = known_next_day(daily)
    assert list(out.index) == list(
        pd.to_datetime(["2020-01-02", "2020-01-03", "2020-01-07"])
    )
    assert out.tolist() == [1.0, 2.0, 3.0]
    assert daily.index[0] == pd.Timestamp("2020-01-01")  # input untouched


def test_known_next_day_weekend_uses_friday():
    # Thu 2020-01-02, Fri 2020-01-03, Mon 2020-01-06
    daily = pd.Series(
        [1.0, 2.0, 3.0],
        index=pd.to_datetime(["2020-01-02", "2020-01-03", "2020-01-06"]),
    )
    hourly = pd.DatetimeIndex(
        ["2020-01-05 22:00", "2020-01-06 10:00", "2020-01-07 01:00"]
    )
    out = align_to_index(known_next_day(daily), hourly)
    assert out.tolist() == [2.0, 2.0, 3.0]


def test_align_to_index_rejects_mixed_time_zones():
    aware = pd.Series([1.0], index=pd.DatetimeIndex(["2020-01-01"], tz="UTC"))
    naive_target = pd.DatetimeIndex(["2020-01-02 12:00"])
    with pytest.raises(ValueError, match="UTC.*None"):
        align_to_index(aware, naive_target)
    naive = pd.Series([1.0], index=pd.DatetimeIndex(["2020-01-01"]))
    with pytest.raises(ValueError, match="None.*UTC"):
        align_to_index(naive, naive_target.tz_localize("UTC"))
    with pytest.raises(ValueError, match="time zone"):
        align_to_index(aware, naive_target.tz_localize("Europe/Paris"))
    out = align_to_index(aware, naive_target.tz_localize("UTC"))
    assert out.tolist() == [1.0]


def test_align_to_index_non_datetime_indexes_still_work():
    out = align_to_index(pd.Series([1.0, 2.0], index=[1, 3]), pd.Index([2, 4]))
    assert out.tolist() == [1.0, 2.0]
