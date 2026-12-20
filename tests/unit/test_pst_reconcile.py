"""Reconciliation of AFTS3's bands with pysystemtrade's recorded strategy positions."""

import copy
import json
import os
import time
from datetime import UTC, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from afts3.cli import main
from afts3.integrations.pysystemtrade.reconcile import (
    reconcile,
    store_strategies,
    strategy_positions,
)
from afts3.integrations.pysystemtrade.targets_file import TARGETS_SCHEMA

SHA = "ab" * 32
COLUMNS = [
    "created_utc",
    "instrument",
    "lower",
    "upper",
    "optimal",
    "position",
    "recorded",
    "status",
]


def _doc(created="2026-12-04T21:00:00Z", **bands):
    """A valid targets document; ``bands`` maps code to (lower, optimal, upper)."""
    bands = bands or {"US10": (-1.5, -1.0, -0.5)}
    return {
        "schema": TARGETS_SCHEMA,
        "strategy_config": "x.yaml",
        "config_sha256": SHA,
        "afts3_commit": "c0ffee",
        "pysystemtrade_commit": "e70f2c8",
        "created_utc": created,
        "capital": 1e6,
        "base_currency": "USD",
        "instruments": {
            code: {
                "price_date": "2026-12-03",
                "price": 100.0,
                "optimal": optimal,
                "lower": lower,
                "upper": upper,
            }
            for code, (lower, optimal, upper) in bands.items()
        },
    }


def _series(*pairs):
    return pd.Series(
        [value for _, value in pairs],
        index=pd.DatetimeIndex([pd.Timestamp(stamp) for stamp, _ in pairs]),
        dtype="float64",
    )


def _row(frame, created, code):
    rows = frame[(frame["created_utc"] == created) & (frame["instrument"] == code)]
    assert len(rows) == 1
    return rows.iloc[0]


def test_reconcile_inside_band():
    doc = _doc(A=(1.0, 2.0, 3.0), B=(-2.0, -1.0, 0.0), C=(1.0, 1.5, 2.0))
    positions = {
        "A": _series(("2026-12-05 09:00", 1.0)),  # the lower edge
        "B": _series(("2026-12-05 09:00", -1.0)),
        "C": _series(("2026-12-05 09:00", 2.0)),  # the upper edge
    }
    out = reconcile([doc], positions, tz=UTC)
    assert list(out.columns) == COLUMNS
    assert out["status"].tolist() == ["inside"] * 3
    assert out["position"].tolist() == [1.0, -1.0, 2.0]
    assert out["created_utc"].tolist() == ["2026-12-04T21:00:00Z"] * 3
    assert out["instrument"].tolist() == ["A", "B", "C"]
    assert out["lower"].tolist() == [1.0, -2.0, 1.0]
    assert out["upper"].tolist() == [3.0, 0.0, 2.0]
    assert out["optimal"].tolist() == [2.0, -1.0, 1.5]
    assert out["recorded"].tolist() == [True] * 3


def test_reconcile_break_above_and_below():
    doc = _doc(A=(1.0, 2.0, 3.0), B=(1.0, 2.0, 3.0))
    positions = {
        "A": _series(("2026-12-05 09:00", 4.0)),
        "B": _series(("2026-12-05 09:00", 0.0)),
    }
    out = reconcile([doc], positions, tz=UTC)
    assert out["status"].tolist() == ["break", "break"]
    # one contract is a break: the comparison is exact, not rounded
    near = reconcile(
        [doc], {"A": _series(("2026-12-05", 3.0 + 1e-9)), "B": positions["B"]}, tz=UTC
    )
    assert near["status"].tolist() == ["break", "break"]


def test_reconcile_reads_no_record_as_position_zero():
    # pysystemtrade reads an instrument with no strategy-position record as 0
    # (strategyPositionData.get_current_position_for_instrument_strategy_object)
    doc = _doc(A=(1.0, 2.0, 3.0), B=(1.0, 2.0, 3.0), Z=(-1.0, 0.0, 1.0))
    out = reconcile([doc], {"A": _series(("2026-12-05", 2.0))}, tz=UTC)
    a, b, z = (_row(out, "2026-12-04T21:00:00Z", code) for code in "ABZ")
    assert (a["position"], a["recorded"], a["status"]) == (2.0, True, "inside")
    # 0 is outside 1..3 and nothing is newer than the file: an order is expected
    assert (b["position"], b["recorded"], b["status"]) == (0.0, False, "pending")
    # a band that holds 0 is met by no position at all
    assert (z["position"], z["recorded"], z["status"]) == (0.0, False, "inside")
    # an empty series is no record too, as pysystemtrade reads an empty file
    empty = reconcile([doc], {"A": _series(), "B": _series(), "Z": _series()}, tz=UTC)
    assert empty["position"].tolist() == [0.0, 0.0, 0.0]
    assert empty["recorded"].tolist() == [False, False, False]
    assert empty["status"].tolist() == ["pending", "pending", "inside"]
    # no positions at all: every row unrecorded and band-tested, never skipped
    none = reconcile([doc], {}, tz=UTC)
    assert none["recorded"].tolist() == [False, False, False]
    assert none["status"].tolist() == ["pending", "pending", "inside"]


def test_reconcile_no_position_before_the_next_file_reads_zero():
    first = _doc("2026-12-04T21:00:00Z", A=(1.0, 2.0, 3.0), Z=(0.0, 1.0, 2.0))
    second = _doc("2026-12-05T21:00:00Z", A=(1.0, 2.0, 3.0), Z=(0.0, 1.0, 2.0))
    # the only positions were recorded after the second file: none before it
    positions = {
        "A": _series(("2026-12-06 08:00", 2.0)),
        "Z": _series(("2026-12-06 08:00", 1.0)),
    }
    out = reconcile([first, second], positions, tz=UTC)
    a1 = _row(out, "2026-12-04T21:00:00Z", "A")
    # the older file's day is over at 0, outside 1..3: a break, never pending
    assert (a1["position"], a1["recorded"], a1["status"]) == (0.0, False, "break")
    z1 = _row(out, "2026-12-04T21:00:00Z", "Z")
    assert (z1["position"], z1["recorded"], z1["status"]) == (0.0, False, "inside")
    a2 = _row(out, "2026-12-05T21:00:00Z", "A")
    assert (a2["position"], a2["recorded"], a2["status"]) == (2.0, True, "inside")


def test_reconcile_a_never_filled_order_is_pending_then_a_break():
    # The first cycle: SP500_micro and US10 fill, the GAS_US order never does
    day1 = _doc(
        "2026-12-04T21:00:00Z",
        SP500_micro=(19.0, 21.0, 23.0),
        US10=(14.0, 15.0, 16.0),
        GAS_US=(5.0, 6.0, 7.0),
    )
    fills = {
        "SP500_micro": _series(("2026-12-05 15:00", 20.0)),
        "US10": _series(("2026-12-05 15:00", 15.0)),
    }
    one = reconcile([day1], fills, tz=UTC)
    assert one["status"].tolist() == ["inside", "inside", "pending"]
    assert one["recorded"].tolist() == [True, True, False]
    # the next day's file: the older row is a break, the newest pending again
    day2 = copy.deepcopy(day1)
    day2["created_utc"] = "2026-12-05T21:00:00Z"
    two = reconcile([day1, day2], fills, tz=UTC)
    assert _row(two, "2026-12-04T21:00:00Z", "GAS_US")["status"] == "break"
    assert _row(two, "2026-12-05T21:00:00Z", "GAS_US")["status"] == "pending"
    assert (two["position"][two["instrument"] == "GAS_US"] == 0.0).all()


def test_reconcile_uses_last_position_before_next_targets():
    first = _doc("2026-12-04T21:00:00Z", A=(1.0, 2.0, 3.0))
    second = _doc("2026-12-05T21:00:00Z", A=(5.0, 6.0, 7.0))
    positions = {
        "A": _series(
            ("2026-12-04 22:00", 0.0),  # first file, early fill
            ("2026-12-05 08:00", 2.0),  # the last before the second file
            ("2026-12-05 22:00", 6.0),  # after the second file's stamp
            ("2026-12-06 08:00", 9.0),  # the latest: second file
        )
    }
    out = reconcile([second, first], positions, tz=UTC)  # order given is irrelevant
    one = _row(out, "2026-12-04T21:00:00Z", "A")
    two = _row(out, "2026-12-05T21:00:00Z", "A")
    assert (one["position"], one["status"]) == (2.0, "inside")
    assert (two["position"], two["status"]) == (9.0, "break")
    assert out["created_utc"].tolist() == [
        "2026-12-04T21:00:00Z",
        "2026-12-05T21:00:00Z",
    ]


def test_reconcile_an_unsorted_series_is_read_by_time_not_by_position():
    doc = _doc(A=(1.0, 2.0, 3.0))
    positions = {"A": _series(("2026-12-06", 2.0), ("2026-12-05", 9.0))}
    out = reconcile([doc], positions, tz=UTC)
    assert out["position"].tolist() == [2.0]


def test_reconcile_pending_for_newest():
    old = _doc("2026-12-04T21:00:00Z", A=(1.0, 2.0, 3.0))
    new = _doc("2026-12-05T21:00:00Z", A=(1.0, 2.0, 3.0))
    # outside the new band and nothing newer than the file: an order is expected
    positions = {"A": _series(("2026-12-05 08:00", 9.0))}
    out = reconcile([old, new], positions, tz=UTC)
    assert _row(out, "2026-12-04T21:00:00Z", "A")["status"] == "break"
    pending = _row(out, "2026-12-05T21:00:00Z", "A")
    assert pending["status"] == "pending"
    # the position shown is the latest one, recorded before the file
    assert pending["position"] == 9.0


def test_reconcile_newest_file_in_band_without_a_newer_fill_is_inside():
    # pysystemtrade stamps a position only when a fill changes it: a day without a
    # trade leaves no stamp newer than the file, and the band is still tested
    doc = _doc("2026-12-05T21:00:00Z", A=(1.0, 2.0, 3.0))
    out = reconcile([doc], {"A": _series(("2026-12-01 08:00", 2.0))}, tz=UTC)
    assert out["status"].tolist() == ["inside"]


def test_reconcile_newest_file_outside_band_with_a_newer_fill_is_a_break():
    doc = _doc("2026-12-05T21:00:00Z", A=(1.0, 2.0, 3.0))
    out = reconcile([doc], {"A": _series(("2026-12-05 21:00:01", 9.0))}, tz=UTC)
    assert out["status"].tolist() == ["break"]


def test_reconcile_an_older_file_is_never_pending():
    first = _doc("2026-12-04T21:00:00Z", A=(1.0, 2.0, 3.0), B=(1.0, 2.0, 3.0))
    second = _doc("2026-12-05T21:00:00Z", A=(1.0, 2.0, 3.0), B=(1.0, 2.0, 3.0))
    # both positions predate the first file: they stand until a newer one is recorded
    positions = {
        "A": _series(("2026-12-01", 2.0)),
        "B": _series(("2026-12-01", 7.0)),
    }
    out = reconcile([first, second], positions, tz=UTC)
    assert out["status"].tolist() == ["inside", "break", "inside", "pending"]


def test_reconcile_a_position_at_the_instant_of_the_file_is_not_newer():
    doc = _doc(A=(1.0, 2.0, 3.0))
    out = reconcile([doc], {"A": _series(("2026-12-04 21:00:00", 9.0))}, tz=UTC)
    assert out["status"].tolist() == ["pending"]
    later = reconcile([doc], {"A": _series(("2026-12-04 21:00:01", 9.0))}, tz=UTC)
    assert later["status"].tolist() == ["break"]


def test_reconcile_a_position_at_the_next_file_instant_belongs_to_the_next_file():
    first = _doc("2026-12-04T21:00:00Z", A=(1.0, 2.0, 3.0))
    second = _doc("2026-12-05T21:00:00Z", A=(1.0, 2.0, 3.0))
    positions = {"A": _series(("2026-12-04 22:00", 2.0), ("2026-12-05 21:00:00", 9.0))}
    out = reconcile([first, second], positions, tz=UTC)
    assert _row(out, "2026-12-04T21:00:00Z", "A")["position"] == 2.0


def test_reconcile_compares_in_the_given_time_zone():
    # pysystemtrade stamps naive local time; Hong Kong is UTC+8, no daylight saving
    doc = _doc("2026-12-05T21:05:12Z", A=(1.0, 2.0, 3.0))  # 2026-12-06 05:05:12 local
    hk = ZoneInfo("Asia/Hong_Kong")
    # outside the band: pending (older than the file) or break (newer)
    before = {"A": _series(("2026-12-05 21:10", 9.0))}  # earlier than the file locally
    after = {"A": _series(("2026-12-06 05:10", 9.0))}
    assert reconcile([doc], before, tz=hk)["status"].tolist() == ["pending"]
    assert reconcile([doc], after, tz=hk)["status"].tolist() == ["break"]
    # the same stamps read as UTC are both newer than the file
    assert reconcile([doc], before, tz=UTC)["status"].tolist() == ["break"]
    assert reconcile([doc], after, tz=UTC)["status"].tolist() == ["break"]
    edge = {"A": _series(("2026-12-05 21:05:11", 9.0))}
    assert reconcile([doc], edge, tz=UTC)["status"].tolist() == ["pending"]
    # a fixed-offset zone works as well
    plus8 = timezone(timedelta(hours=8))
    assert reconcile([doc], before, tz=plus8)["status"].tolist() == ["pending"]


def test_reconcile_default_zone_is_the_machine_local_zone(monkeypatch):
    doc = _doc("2026-12-05T21:05:12Z", A=(1.0, 2.0, 3.0))
    before = {"A": _series(("2026-12-05 21:10", 9.0))}
    saved = os.environ.get("TZ")
    monkeypatch.setenv("TZ", "Asia/Hong_Kong")
    time.tzset()
    try:
        assert reconcile([doc], before)["status"].tolist() == ["pending"]
        monkeypatch.setenv("TZ", "UTC")
        time.tzset()
        assert reconcile([doc], before)["status"].tolist() == ["break"]
    finally:
        if saved is None:
            monkeypatch.delenv("TZ")
        else:
            monkeypatch.setenv("TZ", saved)
        time.tzset()


def test_reconcile_one_row_per_file_and_instrument():
    first = _doc("2026-12-04T21:00:00Z", A=(1.0, 2.0, 3.0), B=(0.0, 1.0, 2.0))
    second = _doc("2026-12-05T21:00:00Z", B=(0.0, 1.0, 2.0))
    out = reconcile([first, second], {}, tz=UTC)
    assert list(zip(out["created_utc"], out["instrument"], strict=True)) == [
        ("2026-12-04T21:00:00Z", "A"),
        ("2026-12-04T21:00:00Z", "B"),
        ("2026-12-05T21:00:00Z", "B"),
    ]
    assert reconcile([], {}, tz=UTC).empty
    assert list(reconcile([], {}, tz=UTC).columns) == COLUMNS


def test_reconcile_refuses_a_non_finite_position_naming_the_instrument():
    doc = _doc(A=(1.0, 2.0, 3.0))
    for bad in (float("nan"), float("inf"), -float("inf")):
        with pytest.raises(ValueError, match="A"):
            reconcile([doc], {"A": _series(("2026-12-05", bad))}, tz=UTC)


def test_reconcile_refuses_a_series_it_cannot_read_by_time():
    doc = _doc(A=(1.0, 2.0, 3.0))
    aware = pd.Series([2.0], index=pd.DatetimeIndex(["2026-12-05"], tz="UTC"))
    with pytest.raises(ValueError, match="A.*time zone"):
        reconcile([doc], {"A": aware}, tz=UTC)
    plain = pd.Series([2.0], index=[0])
    with pytest.raises(ValueError, match="A.*DatetimeIndex"):
        reconcile([doc], {"A": plain}, tz=UTC)
    with pytest.raises(ValueError, match="A"):
        reconcile([doc], {"A": pd.Series([2.0, 3.0], index=[pd.NaT] * 2)}, tz=UTC)


def test_reconcile_refuses_an_invalid_or_duplicated_targets_document():
    doc = _doc(A=(1.0, 2.0, 3.0))
    broken = copy.deepcopy(doc)
    del broken["instruments"]["A"]["upper"]
    with pytest.raises(ValueError, match="upper"):
        reconcile([doc, broken], {}, tz=UTC)
    with pytest.raises(ValueError, match="2026-12-04T21:00:00Z"):
        reconcile([doc, copy.deepcopy(doc)], {}, tz=UTC)


# --- the reader of pysystemtrade's store ---------------------------------------------


def _put_positions(store, strategy, code, pairs, unit="us"):
    """Write ``strategy_positions/<strategy> <code>.parquet`` as pysystemtrade does."""
    folder = store / "strategy_positions"
    folder.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(
        {"position": [int(v) for _, v in pairs]},  # int64, as pysystemtrade writes
        index=pd.DatetimeIndex([pd.Timestamp(s) for s, _ in pairs]).astype(
            f"datetime64[{unit}]"
        ),
    )
    frame.to_parquet(folder / f"{strategy} {code}.parquet")  # unnamed index


def test_strategy_positions_reads_the_identifier_with_one_space(tmp_path):
    _put_positions(tmp_path, "afts3_paper", "US10", [("2026-12-05 09:30:12", 3)])
    _put_positions(tmp_path, "afts3_paper", "SP500_micro", [("2026-12-05 10:00", -2)])
    _put_positions(tmp_path, "other", "US10", [("2026-12-05 09:30:12", 99)])
    out = strategy_positions(tmp_path, "afts3_paper", ["US10", "SP500_micro"])
    assert sorted(out) == ["SP500_micro", "US10"]
    assert out["US10"].tolist() == [3.0]
    assert out["US10"].index[0] == pd.Timestamp("2026-12-05 09:30:12")  # a stamp, kept
    assert out["US10"].dtype == "float64"
    assert out["SP500_micro"].tolist() == [-2.0]


def test_strategy_positions_names_what_is_missing(tmp_path):
    with pytest.raises(KeyError, match="strategy_positions"):
        strategy_positions(tmp_path, "s", ["US10"])  # no collection
    _put_positions(tmp_path, "s", "US10", [("2026-12-05", 1)])
    with pytest.raises(KeyError, match="s EURUSD"):
        strategy_positions(tmp_path, "s", ["US10", "EURUSD"])
    skipped = strategy_positions(tmp_path, "s", ["US10", "EURUSD"], missing_ok=True)
    assert sorted(skipped) == ["US10"]
    # a missing collection stays an error: a wrong store is not a missing position
    with pytest.raises(KeyError, match="strategy_positions"):
        strategy_positions(tmp_path / "nowhere", "s", ["US10"], missing_ok=True)


def test_strategy_positions_refuses_a_name_that_breaks_the_identifier(tmp_path):
    _put_positions(tmp_path, "s", "US10", [("2026-12-05", 1)])
    for strategy in ("", "a b", "a/b", " s"):
        with pytest.raises(ValueError, match="strategy"):
            strategy_positions(tmp_path, strategy, ["US10"])
    for code in ("", "US 10", "US/10"):
        with pytest.raises(ValueError, match="instrument"):
            strategy_positions(tmp_path, "s", [code])


def test_strategy_positions_refuses_a_file_without_the_position_column(tmp_path):
    folder = tmp_path / "strategy_positions"
    folder.mkdir()
    frame = pd.DataFrame(
        {"qty": [1.0]}, index=pd.DatetimeIndex(["2026-12-05"]).astype("datetime64[us]")
    )
    frame.to_parquet(folder / "s US10.parquet")
    with pytest.raises(ValueError, match="s US10.*position"):
        strategy_positions(tmp_path, "s", ["US10"])


def test_strategy_positions_feed_reconcile(tmp_path):
    _put_positions(tmp_path, "s", "US10", [("2026-12-04 22:00", -3)])
    doc = _doc(US10=(-1.5, -1.0, -0.5))
    out = reconcile([doc], strategy_positions(tmp_path, "s", ["US10"]), tz=UTC)
    assert out["status"].tolist() == ["break"]


# --- afts3 pst reconcile -------------------------------------------------------------


def _write_doc(folder, name, doc):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(doc), encoding="utf-8")


def _argv(tmp_path, *extra):
    return [
        "pst",
        "reconcile",
        "--store",
        str(tmp_path / "store"),
        "--targets",
        str(tmp_path / "targets"),
        "--strategy",
        "s",
        "--out",
        str(tmp_path / "out" / "report.md"),
        "--timezone",
        "UTC",
        *extra,
    ]


def test_cli_pst_reconcile(tmp_path, capsys):
    store = tmp_path / "store"
    _put_positions(store, "s", "A", [("2026-12-05 09:00", 9)])  # above 3: a break
    _put_positions(store, "s", "B", [("2026-12-05 09:00", 1)])  # inside
    # C has no file at all: position 0, inside its band 0..2, not recorded
    _write_doc(
        tmp_path / "targets",
        "b.json",
        _doc("2026-12-05T21:00:00Z", A=(1, 2, 3), B=(3, 3.5, 4)),
    )
    _write_doc(
        tmp_path / "targets",
        "a.json",
        _doc("2026-12-04T21:00:00Z", A=(1, 2, 3), B=(0, 1, 2), C=(0, 1, 2)),
    )
    (tmp_path / "targets" / "notes.txt").write_text("not a targets file")
    assert main(_argv(tmp_path)) == 0  # breaks do not fail the run
    text = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    assert "Breaks: 1 | pending: 2 | inside: 2 (of 5 rows) | no record: 1\n" in text
    assert "time stamps: UTC" in text
    lines = [line for line in text.splitlines() if line.startswith("|")]
    assert lines[0].split("|")[1:-1] == [f" {c} " for c in COLUMNS]
    cells = [[c.strip() for c in line.split("|")[1:-1]] for line in lines[2:]]
    assert [(r[0], r[1], r[5], r[6], r[7]) for r in cells] == [
        ("2026-12-04T21:00:00Z", "A", "9", "True", "break"),
        ("2026-12-04T21:00:00Z", "B", "1", "True", "inside"),
        ("2026-12-04T21:00:00Z", "C", "0", "False", "inside"),
        # 9 outside 1..3, no newer fill
        ("2026-12-05T21:00:00Z", "A", "9", "True", "pending"),
        # 1 outside 3..4, no newer fill
        ("2026-12-05T21:00:00Z", "B", "1", "True", "pending"),
    ]
    assert list((tmp_path / "out").iterdir()) == [tmp_path / "out" / "report.md"]
    assert "report.md" in capsys.readouterr().out


def test_cli_pst_reconcile_reports_zero_breaks(tmp_path):
    store = tmp_path / "store"
    _put_positions(store, "s", "A", [("2026-12-05 09:00", 2)])
    _write_doc(tmp_path / "targets", "a.json", _doc(A=(1, 2, 3)))
    assert main(_argv(tmp_path)) == 0
    assert "Breaks: 0 " in (tmp_path / "out" / "report.md").read_text()


@pytest.mark.parametrize("what", ["bad_json", "bad_schema", "empty", "no_store"])
def test_cli_pst_reconcile_error_writes_nothing(tmp_path, capsys, what):
    store = tmp_path / "store"
    _put_positions(store, "s", "A", [("2026-12-05 09:00", 2)])
    targets = tmp_path / "targets"
    _write_doc(targets, "good.json", _doc(A=(1, 2, 3)))
    if what == "bad_json":
        (targets / "bad.json").write_text("{not json")
    elif what == "bad_schema":
        broken = _doc("2026-12-05T21:00:00Z", A=(1, 2, 3))
        broken["schema"] = "afts3.targets/2"
        _write_doc(targets, "bad.json", broken)
    elif what == "empty":
        (targets / "good.json").unlink()
    else:
        for path in (store / "strategy_positions").iterdir():
            path.unlink()
        (store / "strategy_positions").rmdir()
        store.rmdir()
    report = tmp_path / "out" / "report.md"
    report.parent.mkdir()
    report.write_text("yesterday")
    assert main(_argv(tmp_path)) == 2
    err = capsys.readouterr().err
    assert err.startswith("error:")
    if what in ("bad_json", "bad_schema"):
        assert "bad.json" in err
    assert report.read_text() == "yesterday"  # the old report is untouched
    assert list(report.parent.iterdir()) == [report]  # no temporary file


def test_cli_pst_reconcile_failed_write_leaves_no_new_folder(tmp_path, monkeypatch):
    _put_positions(tmp_path / "store", "s", "A", [("2026-12-05 09:00", 2)])
    _write_doc(tmp_path / "targets", "a.json", _doc(A=(1, 2, 3)))

    def boom(src, dst):
        raise OSError("disk gone")

    monkeypatch.setattr(os, "replace", boom)
    assert main(_argv(tmp_path)) == 2
    assert not (tmp_path / "out").exists()


def test_cli_pst_reconcile_refuses_an_unknown_timezone(tmp_path, capsys):
    _put_positions(tmp_path / "store", "s", "A", [("2026-12-05 09:00", 2)])
    _write_doc(tmp_path / "targets", "a.json", _doc(A=(1, 2, 3)))
    argv = _argv(tmp_path)[:-2] + ["--timezone", "Mars/Olympus"]
    assert main(argv) == 2
    assert "Mars/Olympus" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("zone", ["Mars/Olympus", "America", "../UTC", ""])
def test_cli_pst_reconcile_a_mistyped_timezone_is_one_line(tmp_path, capsys, zone):
    _put_positions(tmp_path / "store", "s", "A", [("2026-12-05 09:00", 2)])
    _write_doc(tmp_path / "targets", "a.json", _doc(A=(1, 2, 3)))
    argv = _argv(tmp_path)
    if "--timezone" in argv:
        del argv[argv.index("--timezone") : argv.index("--timezone") + 2]
    assert main([*argv, "--timezone", zone]) == 2
    [line] = capsys.readouterr().err.splitlines()
    assert line.startswith("error: ") and repr(zone) in line and "time zone" in line


def test_cli_pst_reconcile_needs_all_options(capsys):
    assert main(["pst", "reconcile"]) == 2


def test_cli_pst_reconcile_names_the_strategies_when_none_has_a_position(
    tmp_path, capsys
):
    store = tmp_path / "store"
    _put_positions(store, "real", "A", [("2026-12-05 09:00", 9)])
    _put_positions(store, "other", "B", [("2026-12-05 09:00", 1)])
    _write_doc(tmp_path / "targets", "a.json", _doc(A=(1, 2, 3)))
    assert main(_argv(tmp_path, "--strategy", "typo")) == 2  # last --strategy wins
    err = capsys.readouterr().err
    assert "typo" in err and "other" in err and "real" in err
    assert not (tmp_path / "out").exists()


def _report_rows(tmp_path):
    text = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if line.startswith("|")]
    return [[c.strip() for c in line.split("|")[1:-1]] for line in lines[2:]]


def test_cli_pst_reconcile_a_never_filled_order_is_not_hidden(tmp_path):
    # The review's case: the first cycle's GAS_US order (band 5..7) never fills
    store = tmp_path / "store"
    _put_positions(store, "s", "SP500_micro", [("2026-12-05 15:00", 20)])
    _put_positions(store, "s", "US10", [("2026-12-05 15:00", 15)])
    bands = dict(SP500_micro=(19, 21, 23), US10=(14, 15, 16), GAS_US=(5, 6, 7))
    _write_doc(tmp_path / "targets", "a.json", _doc("2026-12-04T21:00:00Z", **bands))
    assert main(_argv(tmp_path)) == 0
    text = (tmp_path / "out" / "report.md").read_text()
    assert "Breaks: 0 | pending: 1 | inside: 2 (of 3 rows) | no record: 1\n" in text
    gas_row = ["2026-12-04T21:00:00Z", "GAS_US", "5", "7", "6", "0", "False", "pending"]
    assert gas_row in _report_rows(tmp_path)
    # a day later the first file's row is a break, not a quiet "Breaks: 0"
    _write_doc(tmp_path / "targets", "b.json", _doc("2026-12-05T21:00:00Z", **bands))
    assert main(_argv(tmp_path)) == 0
    text = (tmp_path / "out" / "report.md").read_text()
    assert "Breaks: 1 | pending: 1 | inside: 4 (of 6 rows) | no record: 2\n" in text
    gas = [(r[0], r[7]) for r in _report_rows(tmp_path) if r[1] == "GAS_US"]
    assert gas == [
        ("2026-12-04T21:00:00Z", "break"),
        ("2026-12-05T21:00:00Z", "pending"),
    ]


def test_cli_pst_reconcile_an_unrecorded_instrument_inside_its_band(tmp_path):
    _put_positions(tmp_path / "store", "s", "A", [("2026-12-05 09:00", 2)])
    _write_doc(tmp_path / "targets", "a.json", _doc(A=(1, 2, 3), B=(-1, 0, 1)))
    assert main(_argv(tmp_path)) == 0
    text = (tmp_path / "out" / "report.md").read_text()
    assert "Breaks: 0 | pending: 0 | inside: 2 (of 2 rows) | no record: 1\n" in text
    assert [(r[1], r[5], r[6], r[7]) for r in _report_rows(tmp_path)] == [
        ("A", "2", "True", "inside"),
        ("B", "0", "False", "inside"),
    ]


def test_cli_pst_reconcile_first_cycle_store_without_positions(tmp_path):
    # Before the first fill pysystemtrade's collection exists (its reader creates
    # the folder) but holds no file: every row is unrecorded, read as 0
    (tmp_path / "store" / "strategy_positions").mkdir(parents=True)
    _write_doc(tmp_path / "targets", "a.json", _doc(A=(1, 2, 3), B=(-1, 0, 1)))
    assert main(_argv(tmp_path)) == 0
    text = (tmp_path / "out" / "report.md").read_text()
    assert "Breaks: 0 | pending: 1 | inside: 1 (of 2 rows) | no record: 2\n" in text
    assert [(r[1], r[5], r[6], r[7]) for r in _report_rows(tmp_path)] == [
        ("A", "0", "False", "pending"),
        ("B", "0", "False", "inside"),
    ]


def test_cli_pst_reconcile_a_strategy_holding_only_other_instruments_proceeds(
    tmp_path,
):
    # --strategy is in the store, for an instrument no targets file names: no typo
    store = tmp_path / "store"
    _put_positions(store, "s", "OLD", [("2026-12-01 09:00", 4)])
    _put_positions(store, "other", "A", [("2026-12-05 09:00", 2)])
    _write_doc(tmp_path / "targets", "a.json", _doc(A=(1, 2, 3)))
    assert main(_argv(tmp_path)) == 0
    text = (tmp_path / "out" / "report.md").read_text()
    assert "Breaks: 0 | pending: 1 | inside: 0 (of 1 rows) | no record: 1\n" in text
    assert "Held with no targets file: OLD 4" in text


def test_cli_pst_reconcile_lists_held_instruments_no_targets_file_names(tmp_path):
    store = tmp_path / "store"
    _put_positions(store, "s", "A", [("2026-12-05 09:00", 2)])
    _put_positions(store, "s", "OLD", [("2026-12-01 09:00", 4), ("2026-12-02", -3)])
    _put_positions(store, "s", "FLAT", [("2026-12-01 09:00", 4), ("2026-12-02", 0)])
    _put_positions(store, "other", "ELSE", [("2026-12-01 09:00", 5)])
    _write_doc(tmp_path / "targets", "a.json", _doc(A=(1, 2, 3)))
    assert main(_argv(tmp_path)) == 0
    text = (tmp_path / "out" / "report.md").read_text()
    footer = [line for line in text.splitlines() if line.startswith("Held")]
    assert footer == ["Held with no targets file: OLD -3"]


def test_cli_pst_reconcile_refuses_mixed_strategy_configs(tmp_path, capsys):
    _put_positions(tmp_path / "store", "s", "A", [("2026-12-05 09:00", 2)])
    _write_doc(
        tmp_path / "targets", "a.json", _doc("2026-12-04T21:00:00Z", A=(1, 2, 3))
    )
    other = _doc("2026-12-05T21:00:00Z", A=(1, 2, 3))
    other["strategy_config"] = "y.yaml"
    _write_doc(tmp_path / "targets", "b.json", other)
    assert main(_argv(tmp_path)) == 2
    err = capsys.readouterr().err
    assert "a.json" in err and "b.json" in err and "x.yaml" in err
    assert not (tmp_path / "out").exists()


def test_store_strategies_splits_the_identifier_on_the_last_space(tmp_path):
    _put_positions(tmp_path, "my strat", "US10", [("2026-12-05", 1)])
    _put_positions(tmp_path, "my strat", "SP500_micro", [("2026-12-05", 1)])
    _put_positions(tmp_path, "plain", "US10", [("2026-12-05", 1)])
    assert store_strategies(tmp_path) == {
        "my strat": ["SP500_micro", "US10"],
        "plain": ["US10"],
    }


def test_cli_pst_reconcile_skips_and_names_partial_targets_files(tmp_path):
    _put_positions(tmp_path / "store", "s", "A", [("2026-12-05 09:00", 2)])
    targets = tmp_path / "targets"
    _write_doc(targets, "live.json", _doc("2026-12-04T21:00:00Z", A=(1, 2, 3)))
    # a failed hook run's copy: pysystemtrade does not hold this band
    _write_doc(
        targets,
        "2026-12-05T21:00:00Z_afts3_targets.partial.json",
        _doc("2026-12-05T21:00:00Z", A=(7, 8, 9)),
    )
    assert main(_argv(tmp_path)) == 0
    text = (tmp_path / "out" / "report.md").read_text()
    assert "(of 1 rows)" in text
    assert "2026-12-05T21:00:00Z" not in text.split("Skipped")[0].split("|---")[-1]
    assert (
        "Skipped partial targets files (failed hook runs): "
        "2026-12-05T21:00:00Z_afts3_targets.partial.json"
    ) in text


def test_cli_pst_reconcile_only_partial_files_names_them(tmp_path, capsys):
    _put_positions(tmp_path / "store", "s", "A", [("2026-12-05 09:00", 2)])
    targets = tmp_path / "targets"
    names = [
        "2026-12-05T21:00:00Z_afts3_targets.partial.json",
        "2026-12-06T21:00:00Z_afts3_targets.partial.json",
    ]
    for name in names:
        _write_doc(targets, name, _doc("2026-12-05T21:00:00Z", A=(7, 8, 9)))
    assert main(_argv(tmp_path)) == 2
    err = capsys.readouterr().err
    assert "holds no targets *.json file" in err
    assert all(name in err for name in names)
    assert not (tmp_path / "out").exists()


def test_cli_pst_reconcile_empty_folder_message_is_unchanged(tmp_path, capsys):
    _put_positions(tmp_path / "store", "s", "A", [("2026-12-05 09:00", 2)])
    (tmp_path / "targets").mkdir()
    assert main(_argv(tmp_path)) == 2
    err = capsys.readouterr().err
    assert err.strip().endswith("holds no targets *.json file")
