"""Export of AFTS3's data in pysystemtrade's CSV layout."""

import numpy as np
import pandas as pd
import pytest

from afts3.data.parquet import ParquetRepository
from afts3.integrations.pysystemtrade.export import export_csv
from tests.fakes import FakeRepository

MULTIPLE_HEADER = (
    "DATETIME,CARRY,CARRY_CONTRACT,PRICE,PRICE_CONTRACT,FORWARD,FORWARD_CONTRACT"
)
CODES = ["SP500_micro", "US10", "GAS_US"]


@pytest.fixture(scope="module")
def repo() -> ParquetRepository:
    return ParquetRepository()


@pytest.fixture(scope="module")
def exported(tmp_path_factory, repo):
    dest = tmp_path_factory.mktemp("pst_export")
    paths = export_csv(repo, CODES, dest)
    return dest, paths


def _lines(path):
    return path.read_text().splitlines()


def test_export_writes_the_five_layouts(exported):
    dest, paths = exported
    assert len(paths) == 3 * 2 + 2
    assert set(paths) == {p for p in dest.rglob("*.csv")}
    for code in CODES:
        assert _lines(dest / "adjusted_prices_csv" / f"{code}.csv")[0] == (
            "DATETIME,price"
        )
        assert (
            _lines(dest / "multiple_prices_csv" / f"{code}.csv")[0] == MULTIPLE_HEADER
        )
    assert _lines(dest / "csvconfig" / "instrumentconfig.csv")[0] == (
        "Instrument,Description,Pointsize,Currency,AssetClass,"
        "PerBlock,Percentage,PerTrade,Region"
    )
    assert _lines(dest / "csvconfig" / "spreadcosts.csv")[0] == "Instrument,SpreadCost"


def test_export_accepts_a_str_destination(tmp_path, repo):
    paths = export_csv(repo, ["SP500_micro"], str(tmp_path))
    assert paths and all(p.is_file() and tmp_path in p.parents for p in paths)


def test_fx_layout(tmp_path, repo):
    paths = export_csv(repo, ["SP500_micro"], tmp_path, currencies=["EUR"])
    fx = tmp_path / "fx_prices_csv" / "EURUSD.csv"
    assert fx in paths
    lines = _lines(fx)
    assert lines[0] == "DATETIME,PRICE"
    assert len(lines) - 1 == 6013
    assert lines[1].startswith("1999-09-06 00:00:00,")


def test_non_usd_instrument_exports_its_currency(tmp_path):
    paths = export_csv(FakeRepository(), ["AAA", "BBB"], tmp_path)
    assert tmp_path / "fx_prices_csv" / "EURUSD.csv" in paths
    assert not (tmp_path / "fx_prices_csv" / "USDUSD.csv").exists()


def test_datetime_at_midnight(exported):
    dest, _ = exported
    lines = _lines(dest / "adjusted_prices_csv" / "SP500_micro.csv")
    assert lines[1].startswith("1982-09-14 00:00:00,")


def test_contract_ids_are_8_digit_strings(exported):
    dest, _ = exported
    row = _lines(dest / "multiple_prices_csv" / "SP500_micro.csv")[-1].split(",")
    header = MULTIPLE_HEADER.split(",")
    assert row[header.index("PRICE_CONTRACT")] == "20221200"
    assert row[header.index("CARRY_CONTRACT")] == "20230300"
    frame = pd.read_csv(
        dest / "multiple_prices_csv" / "SP500_micro.csv",
        dtype=str,
        keep_default_na=False,
    )
    missing = frame["FORWARD_CONTRACT"] == ""
    assert missing.all()  # no forward: an empty field, never "nan" or "<NA>"
    lengths = frame["PRICE_CONTRACT"].str.len()
    assert set(lengths) == {0, 8}  # a missing contract is an empty field
    assert (lengths == 8).sum() > 10_000


@pytest.mark.parametrize(
    ("code", "adjusted", "multiple"),
    [("SP500_micro", 10188, 10434), ("US10", 10096, 10484), ("GAS_US", 8071, 8382)],
)
def test_rows_are_afts3_rows(exported, code, adjusted, multiple):
    dest, _ = exported
    assert len(_lines(dest / "adjusted_prices_csv" / f"{code}.csv")) - 1 == adjusted
    assert len(_lines(dest / "multiple_prices_csv" / f"{code}.csv")) - 1 == multiple


def test_forward_empty_without_forward(exported):
    dest, _ = exported
    sp = pd.read_csv(dest / "multiple_prices_csv" / "SP500_micro.csv")
    us = pd.read_csv(dest / "multiple_prices_csv" / "US10.csv")
    assert sp["FORWARD"].isna().all()
    assert sp["FORWARD_CONTRACT"].isna().all()
    assert us["FORWARD"].notna().any()
    assert us["FORWARD_CONTRACT"].notna().any()


def test_spread_cost_carries_the_whole_cost(exported):
    dest, _ = exported
    spread = pd.read_csv(dest / "csvconfig" / "spreadcosts.csv", index_col=0)
    config = pd.read_csv(dest / "csvconfig" / "instrumentconfig.csv", index_col=0)
    for code, cost in zip(CODES, [0.875, 9.5, 15.3], strict=True):
        got = spread.loc[code, "SpreadCost"] * config.loc[code, "Pointsize"]
        assert got == pytest.approx(cost, abs=1e-12)
    assert (config[["PerBlock", "Percentage", "PerTrade"]] == 0).all().all()
    assert config.loc["SP500_micro", "Pointsize"] == 5
    assert config.loc["SP500_micro", "Currency"] == "USD"


def test_empty_description_and_region_are_empty_fields(exported):
    dest, _ = exported
    line = next(
        row
        for row in _lines(dest / "csvconfig" / "instrumentconfig.csv")
        if row.startswith("SP500_micro,")
    ).split(",")
    assert len(line) == 9
    assert line[1] == "" and line[8] == ""  # Description and Region: empty fields
    assert "nan" not in ",".join(line).lower() and "none" not in ",".join(line).lower()


def test_config_cost_overrides_catalogue(tmp_path, repo):
    export_csv(repo, ["SP500_micro"], tmp_path, costs={"SP500_micro": 2.5})
    spread = pd.read_csv(tmp_path / "csvconfig" / "spreadcosts.csv", index_col=0)
    assert spread.loc["SP500_micro", "SpreadCost"] == pytest.approx(0.5, abs=1e-12)


def test_refuses_instrument_without_cost(tmp_path):
    class NoCost(FakeRepository):
        def __init__(self) -> None:
            super().__init__()
            self._catalogue.loc[1, "cost_per_contract"] = float("nan")

    with pytest.raises(ValueError, match="BBB.*cost"):
        export_csv(NoCost(), ["AAA", "BBB"], tmp_path)
    export_csv(NoCost(), ["BBB"], tmp_path, costs={"BBB": 2.0})


def test_refuses_multi_series_instrument(tmp_path, repo):
    with pytest.raises(ValueError, match=r"VIX.*VIX_C1"):
        export_csv(repo, ["VIX"], tmp_path)


def test_export_values_round_trip_through_pandas(exported, repo):
    dest, _ = exported
    for code in CODES:
        daily = repo.daily_prices(code)["adjusted"]
        back = pd.read_csv(
            dest / "adjusted_prices_csv" / f"{code}.csv",
            index_col=0,
            parse_dates=True,
        )["price"]
        assert (back.index == daily.index).all()
        assert (back.to_numpy() == daily.to_numpy()).all()
        carry = repo.carry(code)
        multiple = pd.read_csv(
            dest / "multiple_prices_csv" / f"{code}.csv",
            index_col=0,
            parse_dates=True,
        )
        assert (multiple.index == carry.index).all()
        for column in ("price", "carry"):
            expected = carry[column].to_numpy(dtype=float)
            got = multiple[column.upper()].to_numpy()
            assert ((got == expected) | (pd.isna(got) & pd.isna(expected))).all()


@pytest.mark.parametrize(
    ("code", "multiple", "skipped"),
    [("SP500_micro", 10434, 239), ("US10", 10484, 1), ("GAS_US", 8382, 280)],
)
def test_skip_rows_without_contracts(tmp_path, repo, code, multiple, skipped):
    # pysystemtrade's carry reads contract ids as floats and fails on "": the
    # option leaves out the rows with no price or carry contract (they hold no
    # price or carry either) and keeps every other row as it is
    export_csv(repo, [code], tmp_path, skip_rows_without_contracts=True)
    path = tmp_path / "multiple_prices_csv" / f"{code}.csv"
    text = pd.read_csv(path, dtype=str, keep_default_na=False)
    assert len(text) == multiple - skipped
    assert (text["PRICE_CONTRACT"].str.len() == 8).all()
    assert (text["CARRY_CONTRACT"].str.len() == 8).all()
    back = pd.read_csv(path, index_col=0, parse_dates=True)
    carry = repo.carry(code)
    kept = carry.dropna(subset=["price_contract", "carry_contract"])
    assert (back.index == kept.index).all()
    for column in ("price", "carry"):
        np.testing.assert_array_equal(
            back[column.upper()].to_numpy(), kept[column].to_numpy(dtype=float)
        )


def test_skip_rows_without_contracts_refuses_a_priced_row(tmp_path):
    class PricedGap(FakeRepository):
        def carry(self, code):
            frame = super().carry(code)
            frame.iloc[5, frame.columns.get_loc("carry_contract")] = pd.NA
            return frame

    destination = tmp_path / "export"
    with pytest.raises(ValueError, match=r"AAA.*2020-01-08.*contract"):
        export_csv(PricedGap(), ["AAA"], destination, skip_rows_without_contracts=True)
    # nothing at all is written: no folder, no file
    assert not destination.exists() or list(destination.rglob("*")) == []
    export_csv(PricedGap(), ["AAA"], destination)  # the default keeps the row
    assert (destination / "multiple_prices_csv" / "AAA.csv").exists()


class _ForwardGap(FakeRepository):
    """AAA with forward columns; row 5 has no price or carry contract, no price and
    no carry, and a forward value (or none, when ``forward_value`` is NaN)."""

    forward_value = 99.0

    def carry(self, code):
        frame = super().carry(code)
        frame["forward"] = frame["price"] + 1.0
        frame["forward_contract"] = pd.array([20200900] * len(frame), dtype="Int64")
        row = 5
        for name in ("price", "carry", "forward"):
            frame.iloc[row, frame.columns.get_loc(name)] = np.nan
        frame.iloc[row, frame.columns.get_loc("forward")] = self.forward_value
        frame.iloc[row, frame.columns.get_loc("price_contract")] = pd.NA
        frame.iloc[row, frame.columns.get_loc("carry_contract")] = pd.NA
        return frame


def test_skip_rows_without_contracts_refuses_a_row_with_only_a_forward_value(
    tmp_path,
):
    destination = tmp_path / "export"
    with pytest.raises(ValueError, match=r"AAA.*2020-01-08.*forward"):
        export_csv(
            _ForwardGap(), ["AAA"], destination, skip_rows_without_contracts=True
        )
    assert not destination.exists() or list(destination.rglob("*")) == []


def test_skip_rows_without_contracts_drops_a_row_with_no_forward_value_either(
    tmp_path,
):
    class NoForward(_ForwardGap):
        forward_value = float("nan")

    export_csv(NoForward(), ["AAA"], tmp_path, skip_rows_without_contracts=True)
    text = pd.read_csv(tmp_path / "multiple_prices_csv" / "AAA.csv")
    assert len(text) == 299 and "2020-01-08 00:00:00" not in set(text["DATETIME"])


# ------------------------------------------------ stage C refresh: t, u, w


def test_a_lower_case_usd_currency_exports_no_fx_file(tmp_path):
    class LowerUsd(FakeRepository):
        def catalogue(self):
            frame = self._catalogue.copy()
            frame.loc[frame["instrument_code"] == "AAA", "currency"] = "usd"
            return type(super().catalogue())(frame)

    written = export_csv(LowerUsd(), ["AAA"], tmp_path, currencies=["usd"])
    assert not (tmp_path / "fx_prices_csv").exists()
    assert not [p for p in written if "fx_prices_csv" in str(p)]


def test_an_unknown_currency_is_refused_before_any_file_is_written(tmp_path):
    destination = tmp_path / "export"
    with pytest.raises(KeyError, match="XYZ"):
        export_csv(FakeRepository(), ["AAA"], destination, currencies=["XYZ"])
    assert not destination.exists() or list(destination.rglob("*")) == []


def test_export_reads_daily_prices_once_per_instrument_with_identical_output(
    tmp_path, repo
):
    class Counting:
        """The repository, counting each ``daily_prices`` read."""

        def __init__(self, inner):
            self.inner = inner
            self.reads: list[str] = []

        def daily_prices(self, code):
            self.reads.append(code)
            return self.inner.daily_prices(code)

        def __getattr__(self, name):
            return getattr(self.inner, name)

    counting = Counting(repo)
    export_csv(counting, CODES, tmp_path / "counted")
    export_csv(repo, CODES, tmp_path / "plain")
    assert sorted(counting.reads) == sorted(CODES)
    plain = sorted((tmp_path / "plain").rglob("*.csv"))
    assert len(plain) == 3 * 2 + 2
    for path in plain:
        other = tmp_path / "counted" / path.relative_to(tmp_path / "plain")
        assert other.read_bytes() == path.read_bytes()
