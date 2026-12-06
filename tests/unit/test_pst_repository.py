"""``PstParquetRepository`` over stores written by ``write_store`` or by hand."""

import numpy as np
import pandas as pd
import pytest

from afts3.data.schemas import CARRY, DAILY_PRICES, FX, validate
from afts3.forecasts.rules.carry import annualised_carry
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.store import write_store
from tests.fakes import FakeRepository


def _put(store, collection, name, frame, unit="us"):
    folder = store / collection
    folder.mkdir(parents=True, exist_ok=True)
    frame = frame.copy()
    frame.index = pd.DatetimeIndex(frame.index).astype(f"datetime64[{unit}]")
    frame.index.name = "index"
    frame.to_parquet(folder / f"{name}.parquet")


def _multiple(index, price, forward=False):
    n = len(index)
    return pd.DataFrame(
        {
            "CARRY": price,
            "CARRY_CONTRACT": ["20200600"] * n,
            "PRICE": price,
            "PRICE_CONTRACT": ["20200300"] * n,
            "FORWARD": [float("nan")] * n if not forward else price,
            "FORWARD_CONTRACT": [""] * n if not forward else ["20200900"] * n,
        },
        index=pd.DatetimeIndex(index),
    )


@pytest.fixture
def store(tmp_path):
    write_store(FakeRepository(), ["AAA", "BBB"], tmp_path, ["EUR"])
    return tmp_path


def test_round_trip_matches_source(store):
    fake = FakeRepository()
    repo = PstParquetRepository(store, local=fake)
    got = repo.daily_prices("BBB")
    want = fake.daily_prices("BBB")
    pd.testing.assert_frame_equal(got, want, check_freq=False, check_index_type=False)
    validate(got.reset_index(), DAILY_PRICES)
    carry = repo.carry("BBB")
    validate(carry.reset_index(), CARRY)
    pd.testing.assert_frame_equal(
        carry, fake.carry("BBB"), check_freq=False, check_index_type=False
    )
    rate = repo.fx_rate("EUR")
    pd.testing.assert_series_equal(
        rate, fake.fx_rate("EUR"), check_freq=False, check_index_type=False
    )
    validate(rate.rename("rate").reset_index(), FX)


def test_missing_store_directory(tmp_path):
    with pytest.raises(FileNotFoundError):
        PstParquetRepository(tmp_path / "nope")


def test_read_normalises_us_unit_and_intraday_stamps(tmp_path):
    stamps = pd.to_datetime(
        ["2026-12-02 23:00", "2026-12-03 15:00", "2026-12-03 23:00", "2026-12-04 23:00"]
    )
    _put(tmp_path, "futures_adjusted_prices", "X", pd.DataFrame(
        {"price": [1.0, 2.0, 3.0, 4.0]}, index=stamps))  # fmt: skip
    _put(
        tmp_path,
        "futures_multiple_prices",
        "X",
        _multiple(stamps, [1.0, 2.0, 3.0, 4.0]),
    )
    repo = PstParquetRepository(tmp_path, local=FakeRepository())
    raw = pd.read_parquet(tmp_path / "futures_adjusted_prices" / "X.parquet")
    assert str(raw.index.dtype) == "datetime64[us]"
    daily = repo.daily_prices("X")
    assert daily.index.tolist() == list(
        pd.to_datetime(["2026-12-02", "2026-12-03", "2026-12-04"])
    )
    assert daily["adjusted"].tolist() == [1.0, 3.0, 4.0]
    assert daily["current"].tolist() == [1.0, 3.0, 4.0]
    carry = repo.carry("X")
    assert carry["price"].tolist() == [1.0, 3.0, 4.0]
    assert str(carry.index.dtype) == "datetime64[ns]"


def test_missing_contracts_become_na_not_nan(tmp_path):
    idx = pd.to_datetime(["2026-12-02", "2026-12-03"])
    multiple = _multiple(idx, [1.0, 2.0])
    multiple["CARRY_CONTRACT"] = ["20200600", ""]
    _put(
        tmp_path,
        "futures_adjusted_prices",
        "X",
        pd.DataFrame({"price": [1.0, 2.0]}, index=idx),
    )
    _put(tmp_path, "futures_multiple_prices", "X", multiple)
    carry = PstParquetRepository(tmp_path, local=FakeRepository()).carry("X")
    assert str(carry["carry_contract"].dtype) == "Int64"
    assert carry["carry_contract"].isna().tolist() == [False, True]


def test_bad_contract_id_raises_naming_value(tmp_path):
    idx = pd.to_datetime(["2026-12-02"])
    multiple = _multiple(idx, [1.0])
    multiple["PRICE_CONTRACT"] = ["2020030"]
    _put(
        tmp_path,
        "futures_adjusted_prices",
        "X",
        pd.DataFrame({"price": [1.0]}, index=idx),
    )
    _put(tmp_path, "futures_multiple_prices", "X", multiple)
    with pytest.raises(ValueError, match="2020030"):
        PstParquetRepository(tmp_path, local=FakeRepository()).carry("X")


def test_partial_store_raises_key_error(tmp_path):
    write_store(FakeRepository(), ["AAA"], tmp_path, [])
    (tmp_path / "futures_multiple_prices" / "AAA.parquet").unlink()
    repo = PstParquetRepository(tmp_path, local=FakeRepository())
    _put(tmp_path, "futures_multiple_prices", "ZZZ", _multiple(["2026-12-02"], [1.0]))
    for call in (repo.daily_prices, repo.carry):
        with pytest.raises(KeyError) as err:
            call("AAA")
        assert "futures_multiple_prices" in str(err.value) and "AAA" in str(err.value)
        assert "['ZZZ']" in str(err.value)  # the available identifiers
    (tmp_path / "spotfx_prices").mkdir()
    (tmp_path / "spotfx_prices" / "GBPUSD.parquet").write_bytes(b"")
    with pytest.raises(KeyError) as err:
        repo.fx_rate("EUR")
    assert "['GBPUSD']" in str(err.value)
    assert "EURUSD" in str(err.value) and "spotfx_prices" in str(err.value)


def test_empty_file_raises_value_error(tmp_path):
    empty = pd.DataFrame({"price": []}, index=pd.DatetimeIndex([]))
    _put(tmp_path, "futures_adjusted_prices", "X", empty)
    _put(tmp_path, "futures_multiple_prices", "X", _multiple([], []))
    with pytest.raises(ValueError, match="no rows"):
        PstParquetRepository(tmp_path, local=FakeRepository()).daily_prices("X")


def test_available_requires_both_collections(tmp_path):
    write_store(FakeRepository(), ["AAA", "BBB"], tmp_path, ["EUR"])
    (tmp_path / "futures_multiple_prices" / "BBB.parquet").unlink()
    idx = pd.to_datetime(["2026-12-02"])
    _put(tmp_path, "futures_multiple_prices", "CCC", _multiple(idx, [1.0]))
    repo = PstParquetRepository(tmp_path, local=FakeRepository())
    assert repo.available("daily") == ["AAA"]
    assert repo.available("carry") == ["AAA"]
    assert repo.available("fx") == ["EUR"]
    assert repo.available("hourly") == []


def test_available_on_empty_store(tmp_path):
    repo = PstParquetRepository(tmp_path, local=FakeRepository())
    assert [repo.available(k) for k in ("daily", "carry", "fx", "hourly")] == [[]] * 4


def test_current_on_adjusted_dates(tmp_path):
    adj_idx = pd.to_datetime(["2026-12-01", "2026-12-02", "2026-12-03"])
    mult_idx = pd.to_datetime(["2026-12-01", "2026-12-03", "2026-12-04"])
    _put(
        tmp_path,
        "futures_adjusted_prices",
        "X",
        pd.DataFrame({"price": [10.0, 11.0, 12.0]}, index=adj_idx),
    )
    _put(
        tmp_path,
        "futures_multiple_prices",
        "X",
        _multiple(mult_idx, [20.0, 22.0, 23.0]),
    )
    daily = PstParquetRepository(tmp_path, local=FakeRepository()).daily_prices("X")
    assert daily.index.tolist() == adj_idx.tolist()
    assert daily["adjusted"].tolist() == [10.0, 11.0, 12.0]
    current = daily["current"].tolist()
    assert current[0] == 20.0 and current[2] == 22.0 and pd.isna(current[1])


def test_forward_dropped_only_when_absent(tmp_path):
    idx = pd.to_datetime(["2026-12-01", "2026-12-02"])
    adj = pd.DataFrame({"price": [1.0, 2.0]}, index=idx)
    for name, forward in (("NOFWD", False), ("FWD", True)):
        _put(tmp_path, "futures_adjusted_prices", name, adj)
        _put(
            tmp_path,
            "futures_multiple_prices",
            name,
            _multiple(idx, [1.0, 2.0], forward),
        )
    repo = PstParquetRepository(tmp_path, local=FakeRepository())
    assert list(repo.carry("NOFWD").columns) == [
        "price", "carry", "price_contract", "carry_contract"
    ]  # fmt: skip
    with_forward = repo.carry("FWD")
    assert list(with_forward.columns)[-2:] == ["forward", "forward_contract"]
    assert with_forward["forward_contract"].tolist() == [20200900, 20200900]


def test_usd_fx_is_a_single_placeholder(store):
    rate = PstParquetRepository(store, local=FakeRepository()).fx_rate("USD")
    assert rate.tolist() == [1.0] and rate.index[0] == pd.Timestamp("1900-01-01")


def test_hourly_not_offered(store):
    with pytest.raises(KeyError, match="no hourly prices"):
        PstParquetRepository(store, local=FakeRepository()).hourly_prices("AAA")


def test_catalogue_delegated(store):
    fake = FakeRepository()
    repo = PstParquetRepository(store, local=fake)
    assert repo.catalogue().codes() == fake.catalogue().codes()
    pd.testing.assert_frame_equal(repo.example_returns(), fake.example_returns())


class _ForwardRepository(FakeRepository):
    """AAA and BBB with forward columns, one missing forward contract."""

    def carry(self, code):
        base = super().carry(code)
        n = len(base)
        base["forward"] = base["price"] + 1.0
        base["forward_contract"] = pd.array([20200900] * n, dtype="Int64")
        base.loc[base.index[0], "forward_contract"] = pd.NA
        return base


def test_forward_round_trips_through_write_store(tmp_path):
    source = _ForwardRepository()
    write_store(source, ["AAA"], tmp_path, [])
    got = PstParquetRepository(tmp_path, local=source).carry("AAA")
    assert list(got.columns)[-2:] == ["forward", "forward_contract"]
    pd.testing.assert_frame_equal(
        got, source.carry("AAA"), check_freq=False, check_index_type=False
    )


def test_forward_kept_when_only_forward_contract_is_set(tmp_path):
    idx = pd.to_datetime(["2026-12-01", "2026-12-02"])
    multiple = _multiple(idx, [1.0, 2.0])
    multiple["FORWARD_CONTRACT"] = ["20200900", "20200900"]  # FORWARD stays NaN
    _put(
        tmp_path,
        "futures_adjusted_prices",
        "X",
        pd.DataFrame({"price": [1.0, 2.0]}, index=idx),
    )
    _put(tmp_path, "futures_multiple_prices", "X", multiple)
    carry = PstParquetRepository(tmp_path, local=FakeRepository()).carry("X")
    assert list(carry.columns)[-2:] == ["forward", "forward_contract"]
    assert carry["forward"].isna().all()
    assert carry["forward_contract"].tolist() == [20200900, 20200900]


def test_nan_at_last_stamp_does_not_hide_the_price_or_its_contract(tmp_path):
    stamps = pd.to_datetime(["2026-12-03 15:00", "2026-12-03 23:00"])
    multiple = _multiple(stamps, [4.0, float("nan")])
    multiple["PRICE_CONTRACT"] = ["20200300", "20200600"]
    _put(
        tmp_path,
        "futures_adjusted_prices",
        "X",
        pd.DataFrame({"price": [3.0, float("nan")]}, index=stamps),
    )
    _put(tmp_path, "futures_multiple_prices", "X", multiple)
    repo = PstParquetRepository(tmp_path, local=FakeRepository())
    daily = repo.daily_prices("X")
    assert daily["adjusted"].tolist() == [3.0] and daily["current"].tolist() == [4.0]
    carry = repo.carry("X")
    assert carry["price"].tolist() == [4.0] and carry["price_contract"].tolist() == [
        20200300
    ]


def test_carry_averages_the_annualised_roll_per_business_day(tmp_path):
    # an IB-built store: a roll inside Monday, a Sunday stamp folding into Friday
    stamps = pd.to_datetime(
        [
            "2026-11-30 14:00",  # roll 1.0 over 0.25 years: 4.0
            "2026-11-30 23:00",  # after the roll, 0.5 over 0.25: 2.0
            "2026-12-01 23:00",  # one stamp: 2.0, as stored
            "2026-12-04 23:00",  # 4.0
            "2026-12-06 23:00",  # Sunday: 0.3 over 0.25: 1.2
        ]
    )
    u, s = "20260600", "20260900"
    multiple = pd.DataFrame(
        {
            "CARRY": [99.0, 97.5, 97.9, 98.0, 99.1],
            "CARRY_CONTRACT": [u, s, s, s, s],
            "PRICE": [100.0, 98.0, 98.4, 99.0, 99.4],
            "PRICE_CONTRACT": ["20260300", u, u, u, u],
            "FORWARD": [np.nan] * 5,
            "FORWARD_CONTRACT": [""] * 5,
        },
        index=stamps,
    )
    _put(tmp_path, "futures_multiple_prices", "X", multiple)
    adjusted = pd.DataFrame({"price": [10.0, 11.0, 12.0, 13.0, 14.0]}, index=stamps)
    _put(tmp_path, "futures_adjusted_prices", "X", adjusted)
    repo = PstParquetRepository(tmp_path, local=FakeRepository())
    carry = repo.carry("X")
    validate(carry.reset_index(), CARRY)
    days = pd.to_datetime(["2026-11-30", "2026-12-01", "2026-12-04"])
    assert carry.index.tolist() == days.tolist()
    # pysystemtrade's per-business-day mean, not the last stamp's 2.0 and 1.2
    np.testing.assert_allclose(annualised_carry(carry), [3.0, 2.0, 2.6], rtol=1e-12)
    assert carry["carry"].iloc[1] == 97.9  # a day with one stamp is left as stored
    assert carry["price"].tolist() == [98.0, 98.4, 99.4]
    assert carry["price_contract"].tolist() == [20260600] * 3
    assert carry["carry_contract"].tolist() == [20260900] * 3
    assert list(carry.columns) == ["price", "carry", "price_contract", "carry_contract"]
    # daily prices keep the last valid PRICE of the day
    assert repo.daily_prices("X")["current"].tolist() == [98.0, 98.4, 99.4]


# ------------------------------------------------------- stage C refresh: R1, R2, r


def _x_store(tmp_path, adjusted=None, multiple=None):
    idx = pd.to_datetime(["2026-12-02", "2026-12-03"])
    if adjusted is None:
        adjusted = pd.DataFrame({"price": [1.0, 2.0]}, index=idx)
    if multiple is None:
        multiple = _multiple(idx, [1.0, 2.0])
    _put(tmp_path, "futures_adjusted_prices", "X", adjusted)
    _put(tmp_path, "futures_multiple_prices", "X", multiple)
    return PstParquetRepository(tmp_path, local=FakeRepository())


def test_adjusted_price_column_without_a_valid_value_is_refused(tmp_path):
    idx = pd.to_datetime(["2026-12-02", "2026-12-03"])
    repo = _x_store(
        tmp_path, adjusted=pd.DataFrame({"price": [np.nan, np.nan]}, index=idx)
    )
    with pytest.raises(ValueError, match=r"futures_adjusted_prices.*'X'.*valid"):
        repo.daily_prices("X")


@pytest.mark.parametrize("call", ["daily_prices", "carry"])
def test_multiple_prices_column_without_a_valid_value_is_refused(tmp_path, call):
    idx = pd.to_datetime(["2026-12-02", "2026-12-03"])
    repo = _x_store(tmp_path, multiple=_multiple(idx, [np.nan, np.nan]))
    with pytest.raises(ValueError, match=r"futures_multiple_prices.*'X'.*valid"):
        getattr(repo, call)("X")


def test_spot_fx_price_column_without_a_valid_value_is_refused(tmp_path):
    idx = pd.to_datetime(["2026-12-02", "2026-12-03"])
    nan_fx = pd.DataFrame({"price": [np.nan, np.nan]}, index=idx)
    _put(tmp_path, "spotfx_prices", "EURUSD", nan_fx)
    repo = PstParquetRepository(tmp_path, local=FakeRepository())
    with pytest.raises(ValueError, match=r"spotfx_prices.*'EURUSD'.*valid"):
        repo.fx_rate("EUR")


def test_a_partly_missing_price_column_is_still_read(tmp_path):
    idx = pd.to_datetime(["2026-12-02", "2026-12-03"])
    repo = _x_store(
        tmp_path, adjusted=pd.DataFrame({"price": [np.nan, 2.0]}, index=idx)
    )
    assert repo.daily_prices("X")["adjusted"].isna().tolist() == [True, False]


def _nat_frame(column="price", values=(1.0, 2.0)):
    index = pd.DatetimeIndex([pd.Timestamp("2026-12-02"), pd.NaT])
    return pd.DataFrame({column: list(values)}, index=index)


def test_daily_index_error_names_collection_and_identifier(tmp_path):
    repo = _x_store(tmp_path, adjusted=_nat_frame())
    with pytest.raises(ValueError, match="missing time stamp") as exc:
        repo.daily_prices("X")
    assert "futures_adjusted_prices" in str(exc.value) and "X" in str(exc.value)
    assert type(exc.value.__cause__) is ValueError
    assert "missing time stamp" in str(exc.value.__cause__)


def test_daily_multiple_prices_error_names_collection_and_identifier(tmp_path):
    multiple = _multiple([pd.Timestamp("2026-12-02"), pd.NaT], [1.0, 2.0])
    repo = _x_store(tmp_path, multiple=multiple)
    for call in (repo.daily_prices, repo.carry):
        with pytest.raises(ValueError, match="missing time stamp") as exc:
            call("X")
        assert "futures_multiple_prices" in str(exc.value) and "X" in str(exc.value)
        assert type(exc.value.__cause__) is ValueError


def test_contract_error_names_collection_and_identifier_and_keeps_message(tmp_path):
    idx = pd.to_datetime(["2026-12-02", "2026-12-03"])
    multiple = _multiple(idx, [1.0, 2.0])
    multiple["CARRY_CONTRACT"] = ["20200600", "2020060"]
    repo = _x_store(tmp_path, multiple=multiple)
    with pytest.raises(ValueError, match="2020060") as exc:
        repo.carry("X")
    assert "futures_multiple_prices" in str(exc.value) and "X" in str(exc.value)
    assert "bad contract id" in str(exc.value)
    assert isinstance(exc.value.__cause__, ValueError)


def test_schema_error_names_collection_and_identifier_and_keeps_type(
    tmp_path, monkeypatch
):
    from afts3.data.schemas import SchemaError
    from afts3.integrations.pysystemtrade import repository

    def refuse(frame, schema):
        raise SchemaError(f"{schema.name}: forced")

    monkeypatch.setattr(repository, "validate", refuse)
    repo = _x_store(tmp_path)
    with pytest.raises(SchemaError, match="forced") as exc:
        repo.carry("X")
    assert "futures_multiple_prices" in str(exc.value) and "X" in str(exc.value)
    assert isinstance(exc.value.__cause__, SchemaError)
    with pytest.raises(SchemaError) as exc:
        repo.daily_prices("X")
    assert "futures_adjusted_prices" in str(exc.value) and "X" in str(exc.value)


def test_unknown_identifier_and_empty_folder_stay_key_errors(tmp_path):
    (tmp_path / "futures_adjusted_prices").mkdir()  # a folder without a file
    repo = PstParquetRepository(tmp_path, local=FakeRepository())
    with pytest.raises(KeyError) as err:
        repo.daily_prices("X")
    text = str(err.value)
    assert "futures_adjusted_prices" in text and "'X'" in text and "[]" in text


def test_local_defaults_to_afts3_own_data_built_on_first_use(tmp_path, monkeypatch):
    from afts3.integrations.pysystemtrade import repository

    made = []

    class Stub(FakeRepository):
        def __init__(self):
            super().__init__()
            made.append(self)

    monkeypatch.setattr(repository, "ParquetRepository", Stub)
    repo = PstParquetRepository(tmp_path)  # local=None
    assert made == []  # nothing is built at construction
    assert repo.local is repo.local and len(made) == 1
    assert repo.catalogue().codes() == FakeRepository().catalogue().codes()


def test_pd_na_contract_in_a_store_file_reads_as_na(tmp_path):
    idx = pd.to_datetime(["2026-12-02", "2026-12-03"])
    multiple = _multiple(idx, [1.0, 2.0])
    multiple["CARRY_CONTRACT"] = pd.array(["20200600", pd.NA], dtype="string")
    repo = _x_store(tmp_path, multiple=multiple)
    carry = repo.carry("X")
    assert str(carry["carry_contract"].dtype) == "Int64"
    assert carry["carry_contract"].isna().tolist() == [False, True]


@pytest.mark.parametrize(
    ("function", "call", "collection"),
    [
        ("daily_index", "daily_prices", "futures_adjusted_prices"),
        ("daily_multiple_prices", "daily_prices", "futures_multiple_prices"),
        ("daily_carry", "carry", "futures_multiple_prices"),
        ("calendar_daily_index", "fx_rate", "spotfx_prices"),
    ],
)
def test_type_error_inside_a_read_names_collection_and_identifier(
    tmp_path, monkeypatch, function, call, collection
):
    from afts3.integrations.pysystemtrade import repository

    idx = pd.to_datetime(["2026-12-02", "2026-12-03"])
    repo = _x_store(tmp_path)
    _put(
        tmp_path,
        "spotfx_prices",
        "EURUSD",
        pd.DataFrame({"price": [1.1, 1.2]}, index=idx),
    )

    def refuse(*args, **kwargs):
        raise TypeError("forced")

    monkeypatch.setattr(repository, function, refuse)
    arg = "EUR" if call == "fx_rate" else "X"
    with pytest.raises(TypeError, match="forced") as exc:
        getattr(repo, call)(arg)
    assert collection in str(exc.value)
    assert ("EURUSD" if call == "fx_rate" else "'X'") in str(exc.value)
    assert type(exc.value.__cause__) is TypeError


def test_a_column_valid_only_on_a_weekend_stamp_still_has_a_daily_value(tmp_path):
    # The business-day rule folds a Saturday stamp into the Friday before, so one
    # table's column with a valid raw value keeps a daily value; only the two tables
    # on disjoint dates can leave ``current`` empty (tested separately).
    stamps = pd.to_datetime(["2026-12-04 10:00", "2026-12-05 12:00"])  # Fri, Sat
    adjusted = pd.DataFrame({"price": [np.nan, 7.0]}, index=stamps)
    multiple = _multiple(stamps, [np.nan, 7.0])
    repo = _x_store(tmp_path, adjusted=adjusted, multiple=multiple)
    got = repo.daily_prices("X")
    assert list(got.index) == [pd.Timestamp("2026-12-04")]
    assert got["adjusted"].tolist() == [7.0] and got["current"].tolist() == [7.0]
    assert repo.carry("X")["price"].tolist() == [7.0]


def test_current_without_a_valid_value_on_the_adjusted_dates_is_refused(tmp_path):
    # both tables have valid prices, but on disjoint dates: the daily frame would
    # hold an all-NaN ``current``
    adjusted = pd.DataFrame(
        {"price": [1.0, 2.0]}, index=pd.to_datetime(["2026-12-02", "2026-12-03"])
    )
    other = pd.to_datetime(["2026-11-02", "2026-11-03"])
    repo = _x_store(tmp_path, adjusted=adjusted, multiple=_multiple(other, [1.0, 2.0]))
    with pytest.raises(
        ValueError,
        match=r"futures_adjusted_prices.*futures_multiple_prices.*'X'.*current",
    ):
        repo.daily_prices("X")


def test_astype_type_error_inside_a_read_names_collection_and_identifier(
    tmp_path, monkeypatch
):
    from afts3.integrations.pysystemtrade import repository

    repo = _x_store(tmp_path)

    def stamps(frame):  # datetime values: astype("float64") raises TypeError
        return pd.DataFrame(
            {"PRICE": pd.to_datetime(["2026-12-02", "2026-12-03"])}, index=frame.index
        )
        return pd.DataFrame({"PRICE": [[1.0], [2.0]]}, index=frame.index)

    monkeypatch.setattr(repository, "daily_multiple_prices", stamps)
    with pytest.raises(TypeError) as exc:
        repo.daily_prices("X")
    assert "futures_multiple_prices" in str(exc.value) and "'X'" in str(exc.value)
    assert type(exc.value.__cause__) is TypeError


def test_a_type_error_subclass_that_needs_more_than_a_message_stays_a_type_error(
    tmp_path, monkeypatch
):
    from afts3.integrations.pysystemtrade import repository

    class Picky(TypeError):
        def __init__(self, a, b):
            super().__init__(f"{a} {b}")

    def refuse(*args, **kwargs):
        raise Picky("forced", "twice")

    monkeypatch.setattr(repository, "daily_index", refuse)
    repo = _x_store(tmp_path)
    with pytest.raises(TypeError, match="forced twice") as exc:
        repo.daily_prices("X")
    assert "futures_adjusted_prices" in str(exc.value) and "'X'" in str(exc.value)
    assert not isinstance(exc.value, ValueError)
    assert type(exc.value.__cause__) is Picky
