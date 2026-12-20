"""Store format helpers and ``write_store``."""

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from afts3.forecasts.rules.carry import annualised_carry, contract_year_fraction
from afts3.integrations.pysystemtrade import formats
from afts3.integrations.pysystemtrade.formats import (
    CARRY_COLUMNS,
    MULTIPLE_COLUMNS,
    _one_contract,
    calendar_daily_index,
    contracts_to_int64,
    daily_carry,
    daily_index,
    daily_multiple_prices,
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


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("20221200", 20221200), ("", None), ("nan", None), (None, None), (np.nan, None)],
)
def test_contracts_to_int64(raw, expected):
    out = contracts_to_int64(pd.Series([raw], dtype=object))
    assert str(out.dtype) == "Int64"
    assert (out.isna().iloc[0] and expected is None) or out.iloc[0] == expected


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


def test_write_store_arrow_schema(tmp_path):
    paths = write_store(FakeRepository(), ["AAA"], tmp_path, ["EUR"])
    for path in paths:
        schema = pq.read_schema(path)
        assert schema.field("index").type == pa.timestamp("us"), path.name
        pandas_meta = schema.pandas_metadata
        assert pandas_meta["column_indexes"][0]["numpy_type"] == "object", path.name
        for field in schema:
            if field.name.endswith("_CONTRACT"):
                assert field.type == pa.string(), (path.name, field.name)
    multiple = pq.read_schema(paths[1])
    assert [f.name for f in multiple if f.name != "index"] == list(MULTIPLE_COLUMNS)
    assert [f.name for f in pq.read_schema(paths[0]) if f.name != "index"] == ["price"]


def test_write_store_refuses_an_existing_file_and_leaves_it_unchanged(tmp_path):
    existing = tmp_path / "futures_multiple_prices" / "AAA.parquet"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"keep me")
    with pytest.raises(FileExistsError, match=r"AAA\.parquet.*overwrite=True"):
        write_store(FakeRepository(), ["AAA"], tmp_path, ["EUR"])
    assert existing.read_bytes() == b"keep me"
    written = sorted(p.name for p in tmp_path.rglob("*") if p.is_file())
    assert written == ["AAA.parquet"]  # nothing else was written first


def test_write_store_overwrites_only_when_asked(tmp_path):
    first = write_store(FakeRepository(), ["AAA"], tmp_path, ["EUR"])
    second = write_store(FakeRepository(), ["AAA"], tmp_path, ["EUR"], overwrite=True)
    assert second == first and all(p.stat().st_size > len(b"keep me") for p in second)


def test_daily_index_skips_nan_at_last_stamp():
    idx = _stamps("2026-12-03 15:00", "2026-12-03 23:00", "2026-12-04 23:00")
    series = pd.Series([5.0, np.nan, np.nan], index=idx)
    out = daily_index(series)
    assert out.iloc[0] == 5.0 and np.isnan(out.iloc[1])  # no valid value on 12-04
    frame = pd.DataFrame({"a": [5.0, np.nan, 7.0], "b": [1.0, 2.0, np.nan]}, index=idx)
    got = daily_index(frame)
    assert got["a"].tolist()[0] == 5.0 and got["b"].tolist()[0] == 2.0
    assert got["a"].iloc[1] == 7.0 and np.isnan(got["b"].iloc[1])


def test_daily_index_later_of_equal_stamps_wins():
    stamps = list(pd.bdate_range("2026-01-01", periods=100))  # weekdays only
    order = np.random.default_rng(1).permutation(100)  # unsorted, so the sort works
    idx = pd.DatetimeIndex(np.repeat([stamps[i] for i in order], 2))
    values = np.tile([1.0, 2.0], 100)
    out = daily_index(pd.Series(values, index=idx))
    assert (out == 2.0).all() and len(out) == 100


def _multiple(index, **columns):
    return pd.DataFrame(columns, index=_stamps(*index))


def test_daily_multiple_prices_pairs_contract_with_price():
    frame = _multiple(
        [
            "2026-12-03 15:00",
            "2026-12-03 23:00",
            "2026-12-04 15:00",
            "2026-12-04 23:00",
        ],
        PRICE=[1.0, np.nan, np.nan, np.nan],
        PRICE_CONTRACT=["20260300", "20260600", "20260300", "20260600"],
        CARRY=[2.0, 3.0, np.nan, np.nan],
        CARRY_CONTRACT=["20260600", "20260900", "20260600", "20260900"],
        FORWARD=[np.nan] * 4,
        FORWARD_CONTRACT=["", "", "", "20261200"],
    )
    out = daily_multiple_prices(frame)
    first, second = out.iloc[0], out.iloc[1]
    assert first["PRICE"] == 1.0 and first["PRICE_CONTRACT"] == "20260300"
    assert first["CARRY"] == 3.0 and first["CARRY_CONTRACT"] == "20260900"
    # no valid price on the second day: contracts come from its last stamp
    assert np.isnan(second["PRICE"]) and second["PRICE_CONTRACT"] == "20260600"
    assert np.isnan(second["CARRY"]) and second["CARRY_CONTRACT"] == "20260900"
    assert np.isnan(second["FORWARD"]) and second["FORWARD_CONTRACT"] == "20261200"
    assert out.index.name == "date" and str(out.index.dtype) == "datetime64[ns]"


def test_daily_multiple_prices_single_stamp_days_unchanged():
    frame = _multiple(
        ["2026-12-03", "2026-12-04"],
        PRICE=[1.0, np.nan],
        PRICE_CONTRACT=["20260300", "20260600"],
        CARRY=[np.nan, 2.0],
        CARRY_CONTRACT=["20260600", ""],
    )
    out = daily_multiple_prices(frame)
    expected = frame.copy()
    expected.index = expected.index.rename("date")
    pd.testing.assert_frame_equal(out, expected, check_freq=False)


def test_daily_index_folds_weekend_into_friday():
    idx = _stamps("2026-12-04 23:00", "2026-12-06 23:00", "2026-12-07 23:00")
    out = daily_index(pd.Series([1.0, 3.0, 4.0], index=idx))
    assert list(out.index) == [pd.Timestamp("2026-12-04"), pd.Timestamp("2026-12-07")]
    assert out.tolist() == [3.0, 4.0]
    assert out.index.name == "date" and str(out.index.dtype) == "datetime64[ns]"


def test_daily_index_matches_pysystemtrade_resample():
    stamps = list(pd.date_range("2026-11-30 15:00", periods=8, freq="h"))  # Monday
    stamps += ["2026-12-01 23:00"]  # Tuesday
    stamps += ["2026-12-02 22:00", "2026-12-02 23:00"]  # Wednesday, NaN only
    # Thursday 12-03 has no stamp at all
    stamps += ["2026-12-04 23:00"]  # Friday
    stamps += ["2026-12-05 12:00"]  # Saturday
    stamps += ["2026-12-06 23:00"]  # Sunday
    stamps += ["2026-12-07 23:00"]  # Monday
    values = np.arange(1.0, len(stamps) + 1)
    frame = pd.DataFrame(
        {"a": values, "b": values * 10},
        index=_stamps(*(str(pd.Timestamp(t)) for t in stamps)),
    )
    wednesday = frame.index.normalize() == pd.Timestamp("2026-12-02")
    frame.loc[wednesday, :] = np.nan
    frame.iloc[-4, frame.columns.get_loc("b")] = np.nan  # Friday: b valid on Saturday
    frame.iloc[-2, frame.columns.get_loc("b")] = np.nan  # Sunday: b is NaN again
    out = daily_index(frame)
    want = frame.resample("1B").last()
    assert pd.Timestamp("2026-12-03") not in out.index  # no stamp, no row
    assert pd.Timestamp("2026-12-05") not in out.index
    for day, row in out.iterrows():
        pd.testing.assert_series_equal(
            row, want.loc[day], check_names=False, check_exact=True
        )
    # pysystemtrade's rows exist here too, except the day without a stamp
    assert set(want.dropna(how="all").index) <= set(out.index)
    assert out.loc[pd.Timestamp("2026-12-02")].isna().all()  # NaN-only weekday
    friday = out.loc[pd.Timestamp("2026-12-04")]
    assert friday["a"] == values[-2]  # Sunday's value
    assert friday["b"] == values[-3] * 10  # Saturday's value (Sunday's b is NaN)


def test_daily_multiple_prices_folds_weekend_with_contracts():
    frame = _multiple(
        ["2026-12-04 23:00", "2026-12-06 23:00", "2026-12-07 23:00"],
        PRICE=[1.0, 3.0, 4.0],
        PRICE_CONTRACT=["20260300", "20260600", "20260600"],
        CARRY=[2.0, np.nan, 5.0],
        CARRY_CONTRACT=["20260600", "20260900", "20260900"],
    )
    out = daily_multiple_prices(frame)
    assert list(out.index) == [pd.Timestamp("2026-12-04"), pd.Timestamp("2026-12-07")]
    friday = out.iloc[0]
    assert friday["PRICE"] == 3.0 and friday["PRICE_CONTRACT"] == "20260600"
    assert friday["CARRY"] == 2.0 and friday["CARRY_CONTRACT"] == "20260600"
    assert out.iloc[1]["PRICE"] == 4.0 and out.iloc[1]["CARRY"] == 5.0


def test_calendar_daily_index_keeps_a_sunday_stamp_as_its_own_row():
    idx = _stamps("2026-12-04", "2026-12-06", "2026-12-07")
    out = calendar_daily_index(pd.Series([1.0, 3.0, 4.0], index=idx))
    assert list(out.index) == list(idx.normalize())
    assert out.tolist() == [1.0, 3.0, 4.0]
    assert out.index.name == "date" and str(out.index.dtype) == "datetime64[ns]"


# ------------------------------------------------ carry: pysystemtrade's daily mean


def _pst_daily_annualised_roll(frame: pd.DataFrame) -> pd.Series:
    """pysystemtrade's ``daily_annualised_roll`` on raw stamps, rebuilt as it does.

    ``sysobjects/carry_data.py`` (``raw_futures_roll``: a zero roll is NaN, then
    ``uniquets``; ``roll_differentials``: ``apply_abs_min`` at 1 / 365.25, then
    ``uniquets``; contracts parsed with ``astype(float)``) and
    ``systems/rawdata.py:572-596`` (``annroll.resample("1B").mean()``) at the pin.
    """

    def year_frac(contracts: pd.Series) -> pd.Series:
        x = contracts.astype(float)  # _total_year_frac_from_contract_series
        return x.floordiv(10000) + x.mod(10000) / 100.0 / 12.0

    raw = frame["PRICE"] - frame["CARRY"]
    raw[raw == 0] = np.nan
    raw = raw.groupby(level=0).last()  # uniquets
    diff = year_frac(frame["CARRY_CONTRACT"]) - year_frac(frame["PRICE_CONTRACT"])
    floor = 1 / 365.25  # CALENDAR_DAYS_IN_YEAR
    diff[(diff < floor) & (diff > 0)] = floor  # apply_abs_min: zero stays zero
    diff[(diff > -floor) & (diff < 0)] = -floor
    diff = diff.groupby(level=0).last()  # uniquets
    return (raw / diff).resample("1B").mean()


def _carry_frame(rows: list[tuple]) -> pd.DataFrame:
    """Store-shaped multiple prices from ``(stamp, PRICE, PRICE_CONTRACT, CARRY,
    CARRY_CONTRACT)`` rows; contracts are strings, as pysystemtrade writes them."""
    stamps, price, price_contract, carry, carry_contract = zip(*rows, strict=True)
    return pd.DataFrame(
        {
            "CARRY": np.array(carry, dtype="float64"),
            "CARRY_CONTRACT": pd.array(carry_contract, dtype="str"),
            "PRICE": np.array(price, dtype="float64"),
            "PRICE_CONTRACT": pd.array(price_contract, dtype="str"),
        },
        index=_stamps(*stamps),
    )


def _afts3_view(daily: pd.DataFrame) -> pd.DataFrame:
    """Store columns renamed to AFTS3's carry table, contracts as ``Int64``."""
    table = daily.rename(columns=CARRY_COLUMNS)
    for name in ("price_contract", "carry_contract"):
        table[name] = contracts_to_int64(table[name])
    return table


NAN = np.nan
M, U, S, D = "20260300", "20260600", "20260900", "20261200"
IB_SHAPED = [
    # Monday: a roll inside the day (price 03 -> 06), a stamp without a carry price
    ("2026-11-30 14:00", 100.0, M, 99.0, U),  # annualised roll 4.0
    ("2026-11-30 18:00", 100.5, M, NAN, U),  # no roll
    ("2026-11-30 23:00", 98.0, U, 97.5, S),  # 2.0; mean 3.0, last valid 2.0
    # Tuesday: one stamp, left as it is
    ("2026-12-01 23:00", 98.4, U, 97.9, S),  # 2.0
    # Wednesday: a zero roll is NaN in pysystemtrade
    ("2026-12-02 15:00", 98.0, U, 97.0, S),  # 4.0
    ("2026-12-02 23:00", 98.6, U, 98.6, S),  # zero roll: mean 4.0 (0 would give 2.0)
    # Thursday: contracts a fraction of a day apart, floored at one day
    ("2026-12-03 15:00", 98.0, U, 97.5, S),  # 2.0
    ("2026-12-03 23:00", 98.2, U, 98.0, "20260601"),  # 0.2 / (1 / 365.25)
    # Friday, with a Saturday and a Sunday stamp folding into it
    ("2026-12-04 23:00", 99.0, U, 98.0, S),  # 4.0
    ("2026-12-05 12:00", 99.2, U, 98.7, S),  # 2.0
    ("2026-12-06 23:00", 99.4, U, 99.1, S),  # 1.2; mean 2.4
    # Monday: two equal stamps; uniquets takes each series' last valid value
    ("2026-12-07 15:00", 99.0, U, 97.5, S),  # 6.0
    ("2026-12-07 23:00", 99.5, U, 98.5, S),  # roll 1.0 (the last valid roll)
    ("2026-12-07 23:00", 99.6, U, NAN, D),  # differential 0.5: 1.0 / 0.5 = 2.0
    # Tuesday: zero rolls only, so no annualised roll on the day
    ("2026-12-08 15:00", 100.0, U, 100.0, S),
    ("2026-12-08 23:00", 100.2, U, 100.2, S),
    # Wednesday: CarryOffset -1 (carry contract before the price contract, negative
    # distance) with a roll inside the day; the new carry contract has no price at
    # the last stamp, so the row pairs two stamps' contracts (d = -0.5, not 0)
    ("2026-12-09 14:00", 100.0, U, 101.0, M),  # -1.0 over -0.25: 4.0
    ("2026-12-09 23:00", 98.0, S, NAN, U),  # no roll; last valid 6.0
    # Thursday: CarryOffset -1 after the roll
    ("2026-12-10 10:00", 98.2, S, 99.0, U),  # -0.8 over -0.25: 3.2
    ("2026-12-10 23:00", 98.4, S, 99.4, U),  # -1.0 over -0.25: 4.0; mean 3.6
    # Friday: a negative distance under one day, floored at minus one day
    ("2026-12-11 15:00", 100.0, "20260603", 100.2, "20260601"),  # -0.2 / -(1/365.25)
    ("2026-12-11 23:00", 100.5, U, 99.5, S),  # 4.0
    # Monday: two equal stamps only, counted as two (pysystemtrade: 4.0; left as
    # stored, the last valid CARRY and PRICE would give 6.0)
    ("2026-12-14 23:00", 100.0, U, 99.0, S),  # roll 1.0
    ("2026-12-14 23:00", 100.5, U, NAN, S),  # 1.0 over 0.25: 4.0
]


def test_daily_carry_matches_pysystemtrade_daily_mean():
    frame = _carry_frame(IB_SHAPED)
    out = daily_carry(frame)
    last_valid = daily_multiple_prices(frame)
    # the frame has what an IB-built store has
    assert set(frame["PRICE_CONTRACT"].iloc[:3]) == {M, U}  # a roll on Monday
    assert (frame.index.day_of_week >= 5).sum() == 2  # weekend stamps
    assert frame["CARRY"].isna().any() and (frame["PRICE"] == frame["CARRY"]).any()
    assert frame.index.duplicated().any()
    stamp_d = contract_year_fraction(
        contracts_to_int64(frame["CARRY_CONTRACT"])
    ) - contract_year_fraction(contracts_to_int64(frame["PRICE_CONTRACT"]))
    day = 1 / 365.25
    assert (stamp_d < -day).any() and ((stamp_d < 0) & (stamp_d > -day)).any()
    # only CARRY changes, and only in bins with two or more stamps
    pd.testing.assert_index_equal(out.index, last_valid.index)
    others = [c for c in out.columns if c != "CARRY"]
    pd.testing.assert_frame_equal(out[others], last_valid[others], check_exact=True)
    one = pd.Timestamp("2026-12-01")
    assert out.loc[one, "CARRY"] == last_valid.loc[one, "CARRY"] == 97.9  # exact
    # AFTS3's annualised carry is pysystemtrade's daily mean, up to rounding
    table = _afts3_view(out)
    got = annualised_carry(table)
    want = _pst_daily_annualised_roll(frame)
    assert set(got.index) <= set(want.index)
    want = want.reindex(got.index)
    # Tuesday 12-08: zero rolls only
    assert want.isna().tolist() == [False] * 6 + [True] + [False] * 4
    assert got.isna().equals(want.isna())
    d = contract_year_fraction(table["carry_contract"]) - contract_year_fraction(
        table["price_contract"]
    )
    assert (d < 0).sum() == 2  # the CarryOffset -1 rows, 12-09 and 12-10
    # rounding only: P - (P - m d) loses up to a few ulp of P, divided by d
    bound = 4 * np.spacing(table["price"].abs()) / d.abs() + 1e-12 * want.abs()
    finite = want.notna()
    assert ((got - want).abs()[finite] <= bound[finite]).all(), got - want
    expected = [3.0, 2.0, 4.0, (2.0 + 0.2 * 365.25) / 2, 2.4, 4.0]
    expected += [4.0, 3.6, (0.2 * 365.25 + 4.0) / 2, 4.0]  # 12-09 to 12-14
    np.testing.assert_allclose(got[finite].to_numpy(), expected, rtol=1e-12)
    # the last valid CARRY would differ on every bin with two or more stamps
    old = annualised_carry(_afts3_view(last_valid))
    weekend = np.maximum(frame.index.day_of_week - 4, 0)  # Saturday 1, Sunday 2
    bdays = frame.index.normalize() - pd.to_timedelta(weekend, unit="D")
    several = frame.groupby(bdays).size().reindex(got.index) > 1
    assert several.sum() == 10  # every bin but Tuesday 12-01
    assert not np.isclose(old, got, equal_nan=True)[several.to_numpy()].any()


def test_daily_carry_single_stamp_days_unchanged():
    frame = _carry_frame(
        [
            ("2026-11-30 00:00", 100.0, M, 99.0, U),
            ("2026-12-01 00:00", 100.0, M, 100.0, U),  # zero roll: AFTS3's own 0 kept
            ("2026-12-02 00:00", 100.0, U, 99.0, U),  # equal contracts kept
            ("2026-12-03 00:00", 100.0, U, NAN, S),
            ("2026-12-04 00:00", NAN, U, 99.0, ""),  # no carry contract
            ("2026-12-07 23:00", 100.0, U, 99.5, "20260601"),  # one stamp, no floor
        ]
    )
    out = daily_carry(frame)
    pd.testing.assert_frame_equal(out, daily_multiple_prices(frame), check_exact=True)
    assert out["CARRY"].tolist()[:3] == [99.0, 100.0, 99.0]


def test_daily_carry_is_nan_where_the_row_contracts_coincide():
    # a roll inside the day whose new carry contract has no price yet: the row
    # pairs the new price contract with the old carry contract (d = 0)
    frame = _carry_frame(
        [
            ("2026-12-03 15:00", 100.0, U, 99.0, S),  # 4.0
            ("2026-12-03 23:00", 101.0, S, NAN, D),
        ]
    )
    assert _pst_daily_annualised_roll(frame).iloc[0] == 4.0  # finite in pysystemtrade
    out = daily_carry(frame)
    assert out["PRICE_CONTRACT"].iloc[0] == out["CARRY_CONTRACT"].iloc[0] == S
    assert np.isnan(out["CARRY"].iloc[0])
    assert np.isnan(annualised_carry(_afts3_view(out)).iloc[0])
    # the row's carry contract missing (pysystemtrade cannot read "" at all)
    missing = _carry_frame(
        [
            ("2026-12-03 15:00", 100.0, U, 99.0, S),  # 4.0
            ("2026-12-03 23:00", 100.5, U, 99.6, ""),  # no differential
        ]
    )
    out = daily_carry(missing)
    assert out["CARRY_CONTRACT"].iloc[0] == "" and np.isnan(out["CARRY"].iloc[0])


def test_daily_carry_is_nan_where_the_mean_is_not_finite():
    # equal contracts with a non-zero roll: pysystemtrade's floor keeps the zero
    # differential, so its annualised roll and daily mean are infinite
    frame = _carry_frame(
        [
            ("2026-12-03 15:00", 100.0, U, 99.0, U),
            ("2026-12-03 23:00", 100.5, U, 99.5, S),
        ]
    )
    assert np.isposinf(_pst_daily_annualised_roll(frame).iloc[0])
    out = daily_carry(frame)
    assert np.isnan(out["CARRY"].iloc[0]) and out["PRICE"].iloc[0] == 100.5


def test_daily_carry_rejects_a_bad_contract_id_at_any_stamp():
    frame = _carry_frame(
        [
            ("2026-12-03 15:00", 100.0, "2026060", 99.0, S),  # 7 digits
            ("2026-12-03 23:00", 100.5, U, 99.5, S),
        ]
    )
    with pytest.raises(ValueError, match="2026060"):
        daily_carry(frame)


def test_daily_carry_refuses_missing_columns():
    frame = _carry_frame([("2026-12-03 15:00", 100.0, U, 99.0, S)])
    with pytest.raises(ValueError, match="CARRY_CONTRACT"):
        daily_carry(frame.drop(columns=["CARRY_CONTRACT"]))


# ------------------------------------------------------- stage C refresh: R3, R4


def test_daily_multiple_prices_tied_stamps_later_row_wins_with_its_contract():
    frame = _multiple(
        ["2026-12-03 23:00", "2026-12-03 23:00", "2026-12-04 23:00"],
        PRICE=[1.0, 3.0, 5.0],
        PRICE_CONTRACT=["20260300", "20260600", "20260600"],
        CARRY=[2.0, 4.0, 6.0],
        CARRY_CONTRACT=["20260600", "20260900", "20260900"],
        FORWARD=[7.0, 8.0, 9.0],
        FORWARD_CONTRACT=["20260900", "20261200", "20261200"],
    )
    out = daily_multiple_prices(frame)
    row = out.loc[pd.Timestamp("2026-12-03")]
    assert [row["PRICE"], row["CARRY"], row["FORWARD"]] == [3.0, 4.0, 8.0]
    assert row["PRICE_CONTRACT"] == "20260600"
    assert row["CARRY_CONTRACT"] == "20260900"
    assert row["FORWARD_CONTRACT"] == "20261200"


def test_daily_multiple_prices_tied_stamps_keep_the_contract_of_the_last_valid_price():
    frame = _multiple(
        ["2026-12-03 23:00", "2026-12-03 23:00"],
        PRICE=[1.0, np.nan],  # the later row has no price: the earlier one's wins
        PRICE_CONTRACT=["20260300", "20260600"],
        CARRY=[2.0, 4.0],  # the later row's carry wins, with its contract
        CARRY_CONTRACT=["20260600", "20260900"],
    )
    row = daily_multiple_prices(frame).iloc[0]
    assert row["PRICE"] == 1.0 and row["PRICE_CONTRACT"] == "20260300"
    assert row["CARRY"] == 4.0 and row["CARRY_CONTRACT"] == "20260900"


@pytest.mark.parametrize("missing", [pd.NA, None, np.nan, "", "nan", "NaN", " NAN "])
def test_contracts_to_int64_reads_every_missing_spelling_as_na(missing):
    values = pd.Series(["20221200", missing], dtype=object)
    out = contracts_to_int64(values)
    assert str(out.dtype) == "Int64"
    assert out.iloc[0] == 20221200 and out.isna().tolist() == [False, True]


def test_contracts_to_int64_reads_pd_na_in_a_string_series():
    values = pd.Series(pd.array(["20221200", pd.NA], dtype="string"))
    out = contracts_to_int64(values)
    assert out.isna().tolist() == [False, True] and out.iloc[0] == 20221200


def test_contracts_to_int64_leniency_whitespace_integral_floats_and_ints():
    out = contracts_to_int64(
        pd.Series([" 20221200\n", 20230300.0, 20230600], dtype=object)
    )
    assert out.tolist() == [20221200, 20230300, 20230600]
    assert "whitespace" in (contracts_to_int64.__doc__ or "")
    assert "case" in (contracts_to_int64.__doc__ or "")


def test_contracts_to_int64_converts_each_distinct_id_once(monkeypatch):
    calls = []

    def counting(value):
        calls.append(value)
        return _one_contract(value)

    monkeypatch.setattr(formats, "_one_contract", counting)
    ids = ["20260300", "", "20260600"]
    values = pd.Series(
        np.resize(np.array(ids, dtype=object), 100_000),
        index=pd.RangeIndex(5, 100_005),
        name="PRICE_CONTRACT",
    )
    out = contracts_to_int64(values)
    assert sorted(calls) == sorted(ids)
    assert out.index.equals(values.index) and out.name == "PRICE_CONTRACT"
    assert str(out.dtype) == "Int64"
    assert out.iloc[:4].tolist() == [20260300, pd.NA, 20260600, 20260300]


def test_contracts_to_int64_names_the_first_bad_id_among_many():
    values = pd.Series(["20260300"] * 50 + ["2026-06"] + ["abc"] + ["20260300"] * 50)
    with pytest.raises(ValueError, match="2026-06"):
        contracts_to_int64(values)


@pytest.mark.parametrize(
    "values",
    [
        pd.Series(
            ["20260300", 20260300, 20260300.0, " 20260300 ", None, np.nan, pd.NA]
            + ["", "nan", "NaN", "20260600", 20260600],
            dtype=object,
        ),
        pd.Series(["20260300", None, "", "20260600"], dtype="str"),
        pd.Series([20260300.0, np.nan, 20260600.0]),
        pd.Series([20260300, 20260600, 20260300]),
        pd.Series([], dtype=object),
    ],
    ids=["mixed", "str", "float", "int", "empty"],
)
def test_contracts_to_int64_equals_the_conversion_row_by_row(values):
    expected = pd.Series(
        pd.array([_one_contract(v) for v in values], dtype="Int64"), index=values.index
    )
    pd.testing.assert_series_equal(contracts_to_int64(values), expected)


def test_contracts_to_int64_refuses_converted_ids():
    converted = pd.Series(pd.array([20260300, None], dtype="Int64"))
    with pytest.raises(ValueError, match="20260300"):
        contracts_to_int64(converted)
