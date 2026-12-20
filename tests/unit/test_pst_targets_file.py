"""The target-positions file (afts3.targets/1) and the command that writes it."""

import copy
import json
import math
import os
import subprocess
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from afts3.backtest.targets import InstrumentTarget, TargetPositions
from afts3.cli import main
from afts3.integrations.pysystemtrade import targets_file
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.runner import PstError
from afts3.integrations.pysystemtrade.store import write_store
from afts3.integrations.pysystemtrade.targets_file import (
    TARGETS_SCHEMA,
    afts3_commit,
    read_targets,
    validate_targets,
    write_targets,
)
from tests.fakes import FakeRepository

SHA = "ab" * 32
PIN = "e70f2c886ed9470f1f076f4021ae2bb7d66b7c31"
CREATED = datetime(2026, 12, 5, 21, 5, 12, tzinfo=UTC)


def _targets() -> TargetPositions:
    day = pd.Timestamp("2026-12-04")
    return TargetPositions(
        capital=1_000_000.0,
        targets={
            "SP500_micro": InstrumentTarget(day, 6050.25, 3.4, 3.0, 4.0),
            "US10": InstrumentTarget(day, 120.5, -1.25, -1.5, -0.5),
        },
    )


def _write(path: Path, targets: TargetPositions | None = None) -> None:
    write_targets(
        path,
        targets or _targets(),
        strategy_config="examples/configs/x.yaml",
        config_sha256=SHA,
        afts3_commit="c0ffee",
        pysystemtrade_commit=PIN,
        created_utc=CREATED,
    )


def test_targets_round_trip(tmp_path):
    path = tmp_path / "t.json"
    _write(path)
    doc = read_targets(path)
    validate_targets(doc)
    assert list(doc) == [
        "schema",
        "strategy_config",
        "config_sha256",
        "afts3_commit",
        "pysystemtrade_commit",
        "created_utc",
        "capital",
        "base_currency",
        "instruments",
    ]
    assert doc["schema"] == TARGETS_SCHEMA == "afts3.targets/1"
    assert doc["strategy_config"] == "examples/configs/x.yaml"
    assert doc["config_sha256"] == SHA
    assert doc["afts3_commit"] == "c0ffee" and doc["pysystemtrade_commit"] == PIN
    assert doc["created_utc"] == "2026-12-05T21:05:12Z"
    assert doc["capital"] == 1_000_000.0 and doc["base_currency"] == "USD"
    assert doc["instruments"] == {
        "SP500_micro": {
            "price_date": "2026-12-04",
            "price": 6050.25,
            "optimal": 3.4,
            "lower": 3.0,
            "upper": 4.0,
        },
        "US10": {
            "price_date": "2026-12-04",
            "price": 120.5,
            "optimal": -1.25,
            "lower": -1.5,
            "upper": -0.5,
        },
    }
    assert list(tmp_path.iterdir()) == [path]


def test_created_utc_converts_other_zones_and_refuses_naive(tmp_path):
    path = tmp_path / "t.json"
    plus2 = datetime(2026, 12, 5, 23, 5, 12, 999, tzinfo=timezone(timedelta(hours=2)))
    write_targets(
        path,
        _targets(),
        strategy_config="c",
        config_sha256=SHA,
        afts3_commit="c0ffee",
        pysystemtrade_commit=PIN,
        created_utc=plus2,
    )
    assert read_targets(path)["created_utc"] == "2026-12-05T21:05:12Z"
    other = tmp_path / "n.json"
    with pytest.raises(ValueError, match="created_utc"):
        write_targets(
            other,
            _targets(),
            strategy_config="c",
            config_sha256=SHA,
            afts3_commit="c0ffee",
            pysystemtrade_commit=PIN,
            created_utc=datetime(2026, 12, 5, 21, 5, 12),
        )
    assert not other.exists()


def _good() -> dict:
    return {
        "schema": TARGETS_SCHEMA,
        "strategy_config": "c.yaml",
        "config_sha256": SHA,
        "afts3_commit": "c0ffee",
        "pysystemtrade_commit": PIN,
        "created_utc": "2026-12-05T21:05:12Z",
        "capital": 1e6,
        "base_currency": "USD",
        "instruments": {
            "A": {
                "price_date": "2026-12-04",
                "price": 10.0,
                "optimal": 1.0,
                "lower": 0.5,
                "upper": 1.5,
            }
        },
    }


def _edit(path, value):
    """A function that sets ``doc[path...] = value`` (``DELETE`` removes the key)."""

    def apply(doc):
        node = doc
        for key in path[:-1]:
            node = node[key]
        if value is _DELETE:
            del node[path[-1]]
        else:
            node[path[-1]] = value

    return apply


_DELETE = object()
_I = "instruments", "A"


@pytest.mark.parametrize(
    ("edit", "field"),
    [
        (_edit(("schema",), "afts3.targets/2"), "schema"),
        (_edit(("schema",), _DELETE), "schema"),
        (_edit(("strategy_config",), _DELETE), "strategy_config"),
        (_edit(("config_sha256",), "abc"), "config_sha256"),
        (_edit(("config_sha256",), _DELETE), "config_sha256"),
        (_edit(("afts3_commit",), ""), "afts3_commit"),
        (_edit(("pysystemtrade_commit",), _DELETE), "pysystemtrade_commit"),
        (_edit(("created_utc",), "2026-12-05 21:05:12"), "created_utc"),
        (_edit(("created_utc",), "2026-12-05T21:05:12+00:00"), "created_utc"),
        (_edit(("created_utc",), _DELETE), "created_utc"),
        (_edit(("capital",), float("nan")), "capital"),
        (_edit(("capital",), "1e6"), "capital"),
        (_edit(("capital",), True), "capital"),
        (_edit(("capital",), _DELETE), "capital"),
        (_edit(("base_currency",), "EUR"), "base_currency"),
        (_edit(("base_currency",), _DELETE), "base_currency"),
        (_edit(("instruments",), {}), "instruments"),
        (_edit(("instruments",), _DELETE), "instruments"),
        (_edit((*_I, "lower"), 2.0), "lower"),
        (_edit((*_I, "optimal"), float("nan")), "optimal"),
        (_edit((*_I, "price"), math.inf), "price"),
        (_edit((*_I, "upper"), float("-inf")), "upper"),
        (_edit((*_I, "price_date"), "2026-13-01"), "price_date"),
        (_edit((*_I, "price_date"), "20261204"), "price_date"),
        (_edit((*_I, "price_date"), _DELETE), "price_date"),
        (_edit((*_I, "upper"), _DELETE), "upper"),
        (_edit((*_I, "optimal"), _DELETE), "optimal"),
        (_edit((*_I, "price"), _DELETE), "price"),
        (_edit((*_I, "lower"), _DELETE), "lower"),
        (_edit((*_I, "lower"), "0.5"), "lower"),
        (_edit(("instruments", "A"), [1, 2]), "A"),
    ],
)
def test_validate_targets_rejects(edit, field):
    doc = copy.deepcopy(_good())
    validate_targets(doc)  # the unedited document is valid
    edit(doc)
    with pytest.raises(ValueError, match=field):
        validate_targets(doc)


def test_validate_targets_rejects_a_non_mapping():
    with pytest.raises(ValueError, match="mapping"):
        validate_targets([1, 2])  # type: ignore[arg-type]


def test_write_refuses_invalid_targets_before_any_file(tmp_path):
    bad = TargetPositions(
        1e6,
        {"A": InstrumentTarget(pd.Timestamp("2026-12-04"), 1.0, 1.0, 2.0, 1.0)},
    )
    path = tmp_path / "t.json"
    with pytest.raises(ValueError, match="lower"):
        _write(path, bad)
    nan = TargetPositions(
        1e6,
        {
            "A": InstrumentTarget(
                pd.Timestamp("2026-12-04"), float("nan"), 1.0, 1.0, 1.0
            )
        },
    )
    with pytest.raises(ValueError, match="price"):
        _write(path, nan)
    assert list(tmp_path.iterdir()) == []


def test_write_is_atomic(tmp_path, monkeypatch):
    path = tmp_path / "t.json"

    def boom(src, dst):
        raise OSError("disk gone")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="disk gone"):
        _write(path)
    assert list(tmp_path.iterdir()) == []  # no target and no temp file


def test_failed_write_keeps_the_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "t.json"
    _write(path)
    before = path.read_bytes()
    monkeypatch.setattr(os, "replace", lambda s, d: (_ for _ in ()).throw(OSError("x")))
    with pytest.raises(OSError):
        _write(path, TargetPositions(5.0, _targets().targets))
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


def test_written_json_has_no_nan_token(tmp_path):
    path = tmp_path / "t.json"
    _write(path)
    text = path.read_text()
    assert "NaN" not in text and "Infinity" not in text
    json.loads(text, parse_constant=lambda c: pytest.fail(c))


def test_read_targets_rejects_nan_constants(tmp_path):
    path = tmp_path / "t.json"
    doc = json.dumps(_good()).replace("1000000.0", "NaN")
    path.write_text(doc)
    with pytest.raises(ValueError, match="NaN"):
        read_targets(path)


# ---- afts3_commit ----------------------------------------------------------------


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def checkout(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "a@b.c")
    _git(root, "config", "user.name", "n")
    (root / "f.txt").write_text("x")
    _git(root, "add", "f.txt")
    _git(root, "commit", "-q", "-m", "m")
    return root


def test_afts3_commit_clean_and_dirty(checkout):
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=checkout, capture_output=True, text=True
    ).stdout.strip()
    assert afts3_commit(checkout) == head
    (checkout / "untracked.txt").write_text("u")  # untracked files count
    assert afts3_commit(checkout) == head + "-dirty"


def test_afts3_commit_tracked_change_is_dirty(checkout):
    (checkout / "f.txt").write_text("changed")
    assert afts3_commit(checkout).endswith("-dirty")


def test_afts3_commit_refuses_a_directory_that_is_not_a_checkout(tmp_path):
    with pytest.raises(PstError, match="git checkout"):
        afts3_commit(tmp_path)


def test_afts3_commit_refuses_a_subdirectory_of_another_checkout(checkout):
    sub = checkout / "sub"
    sub.mkdir()
    with pytest.raises(PstError, match="git checkout"):
        afts3_commit(sub)


def test_afts3_commit_of_this_checkout_is_a_hash():
    value = afts3_commit()
    assert value.removesuffix("-dirty").isalnum()
    assert len(value.removesuffix("-dirty")) == 40


# ---- the command ----------------------------------------------------------------


class SameDates(FakeRepository):
    """BBB on AAA's dates, so both instruments end on the same day."""

    def daily_prices(self, code):
        frame = super().daily_prices(code)
        if code == "BBB":
            frame.index = super().daily_prices("AAA").index
        return frame


CONFIG = """\
name: t
capital: 1_000_000
risk_target: 0.2
idm: 1.0
instruments:
  AAA: {weight: 0.5}
  BBB: {weight: 0.5}
rules:
  - {rule: ewmac, fast_span: 16}
  - {rule: ewmac, fast_span: 32}
position_management: {method: buffering, buffer_fraction: 0.1}
"""


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """A config, a store of two instruments on common dates, and a fixed pin."""
    config = tmp_path / "c.yaml"
    config.write_text(CONFIG)
    store = tmp_path / "store"
    fake = SameDates()
    write_store(fake, ["AAA", "BBB"], store, ["EUR"])
    opened: list[Path] = []

    def opener(path, *args, **kwargs):
        opened.append(path)
        return PstParquetRepository(path, local=fake)

    monkeypatch.setattr(
        "afts3.integrations.pysystemtrade.runner.check_pin", lambda root: PIN
    )
    monkeypatch.setattr(
        "afts3.integrations.pysystemtrade.repository.PstParquetRepository", opener
    )
    return config, store, tmp_path / "out" / "t.json", opened


def _run(config, store, out, capital="2500000", options=()):
    return main(
        [
            *options,
            "pst",
            "positions",
            str(config),
            "--store",
            str(store),
            "--capital",
            capital,
            "--out",
            str(out),
        ]
    )


def test_positions_writes_a_valid_file_naming_its_sources(setup, capsys):
    import hashlib

    config, store, out, _ = setup
    assert _run(config, store, out) == 0
    doc = read_targets(out)
    validate_targets(doc)
    assert doc["strategy_config"] == str(config)
    assert doc["config_sha256"] == hashlib.sha256(config.read_bytes()).hexdigest()
    assert doc["pysystemtrade_commit"] == PIN
    assert doc["afts3_commit"] == afts3_commit()
    assert doc["created_utc"].endswith("Z")
    assert set(doc["instruments"]) == {"AAA", "BBB"}
    assert str(out) in capsys.readouterr().out


def test_positions_checks_pin_first(tmp_path, monkeypatch, capsys):
    config = tmp_path / "c.yaml"
    config.write_text("not: [valid")  # would fail to load: the pin must refuse first
    opened = []
    monkeypatch.setattr(
        "afts3.integrations.pysystemtrade.repository.PstParquetRepository",
        lambda *a, **k: opened.append(a),
    )
    monkeypatch.setattr(
        "afts3.config.models.load_config",
        lambda *a, **k: pytest.fail("the config was loaded before the pin check"),
    )
    root = tmp_path / "no-sibling"
    monkeypatch.setenv("AFTS3_PST_ROOT", str(root))
    out = tmp_path / "t.json"
    assert _run(config, tmp_path / "store", out) == 2
    err = capsys.readouterr().err
    assert err.startswith("error:") and "pysystemtrade checkout" in err
    assert not out.exists() and opened == []


def test_positions_wrong_commit_is_refused(tmp_path, monkeypatch, capsys):
    def refuse(root):
        raise PstError(f"HEAD abc is not the pin {PIN}")

    monkeypatch.setattr("afts3.integrations.pysystemtrade.runner.check_pin", refuse)
    opened = []
    monkeypatch.setattr(
        "afts3.integrations.pysystemtrade.repository.PstParquetRepository",
        lambda *a, **k: opened.append(a),
    )
    out = tmp_path / "t.json"
    assert _run(tmp_path / "c.yaml", tmp_path / "s", out) == 2
    assert "is not the pin" in capsys.readouterr().err
    assert not out.exists() and opened == []


def test_positions_capital_override(setup):
    config, store, out, _ = setup
    assert _run(config, store, out, capital="2500000") == 0
    doc = read_targets(out)
    assert doc["capital"] == 2_500_000.0  # the config says 1_000_000
    first = {k: v["optimal"] for k, v in doc["instruments"].items()}
    out2 = out.with_name("t2.json")
    assert _run(config, store, out2, capital="5000000") == 0
    for code, value in read_targets(out2)["instruments"].items():
        assert value["optimal"] == pytest.approx(2 * first[code], rel=1e-9)


@pytest.mark.parametrize("capital", ["0", "-5", "nan", "inf", "abc"])
def test_positions_refuses_a_bad_capital(setup, capital, capsys):
    config, store, out, _ = setup
    assert _run(config, store, out, capital=capital) == 2
    assert not out.exists() and not out.parent.exists()


def test_positions_no_file_on_error(tmp_path, monkeypatch, capsys):
    config = tmp_path / "c.yaml"
    config.write_text(CONFIG)
    store = tmp_path / "store"
    fake = FakeRepository()  # AAA and BBB end on different days
    write_store(fake, ["AAA", "BBB"], store, ["EUR"])
    monkeypatch.setattr(
        "afts3.integrations.pysystemtrade.runner.check_pin", lambda root: PIN
    )
    monkeypatch.setattr(
        "afts3.integrations.pysystemtrade.repository.PstParquetRepository",
        lambda path, *a, **k: PstParquetRepository(path, local=fake),
    )
    out = tmp_path / "out" / "t.json"
    assert _run(config, store, out) == 2
    err = capsys.readouterr().err
    assert err.startswith("error:") and "differ" in err
    assert not out.exists() and not out.parent.exists()


def test_positions_names_a_series_the_store_lacks_in_one_line(setup, capsys):
    config, store, out, _ = setup
    for path in store.glob("*/*AAA*.parquet"):
        path.unlink()
    assert _run(config, store, out) == 2
    [line] = capsys.readouterr().err.splitlines()
    assert line.startswith("error: ") and "'AAA'" in line
    assert not out.exists()


def test_positions_verbose_logs_one_duration_for_each_stage(setup, capsys):
    import re

    config, store, out, _ = setup
    assert _run(config, store, out) == 0
    quiet = capsys.readouterr()
    assert quiet.err == ""
    assert _run(config, store, out, options=["--verbose"]) == 0
    verbose = capsys.readouterr()
    assert verbose.out == quiet.out == f"wrote {out}\n"
    stages = [
        re.fullmatch(r"INFO afts3\.backtest\.targets: (\w+): \d+\.\d{3} s", line)
        for line in verbose.err.splitlines()
    ]
    assert [m and m.group(1) for m in stages] == [
        "prepare_inputs",
        "build_universe",
        "compute_forecasts",
        "compute_positions",
    ]


def test_positions_error_leaves_no_temp_file_and_keeps_directory(setup, monkeypatch):
    config, store, out, _ = setup
    out.parent.mkdir()

    def boom(src, dst):
        raise OSError("disk gone")

    monkeypatch.setattr(os, "replace", boom)
    assert _run(config, store, out) == 2
    assert list(out.parent.iterdir()) == []


def test_positions_missing_config_and_store(setup, capsys):
    config, store, out, _ = setup
    assert _run(config.with_name("missing.yaml"), store, out) == 2
    assert _run(config, store.with_name("nostore"), out) == 2
    assert not out.exists()


def test_positions_refuses_when_afts3_is_not_a_git_checkout(setup, monkeypatch, capsys):
    config, store, out, _ = setup
    monkeypatch.setattr(targets_file, "_REPO_ROOT", config.parent)
    assert _run(config, store, out) == 2
    assert "git checkout" in capsys.readouterr().err
    assert not out.exists()


def test_positions_refuses_dynamic_optimisation(setup, capsys):
    config, store, out, _ = setup
    config.write_text(
        CONFIG.replace(
            "{method: buffering, buffer_fraction: 0.1}",
            "{method: dynamic_optimisation}",
        )
    )
    code = _run(config, store, out)
    assert code == 2 and "dynamic_optimisation" in capsys.readouterr().err
    assert not out.exists()


def test_validate_targets_huge_integer_is_a_value_error_naming_the_field():
    doc = _good()
    doc["capital"] = 10**400
    with pytest.raises(ValueError, match="capital"):
        validate_targets(doc)
    doc = _good()
    doc["instruments"]["A"]["price"] = 10**400
    with pytest.raises(ValueError, match="price"):
        validate_targets(doc)


@pytest.mark.parametrize("field", ["price", "optimal", "lower", "upper", "price_date"])
@pytest.mark.parametrize("bad", [True, pd.NaT])
def test_write_refuses_bool_and_nat_instrument_fields(tmp_path, field, bad):
    values = dict(
        price_date=pd.Timestamp("2026-12-04"),
        price=1.0,
        optimal=1.0,
        lower=1.0,
        upper=1.0,
    )
    values[field] = bad
    targets = TargetPositions(1e6, {"A": InstrumentTarget(**values)})
    path = tmp_path / "t.json"
    with pytest.raises(ValueError, match=field):
        _write(path, targets)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("bad", [True, False])
def test_write_refuses_a_bool_capital(tmp_path, bad):
    path = tmp_path / "t.json"
    with pytest.raises(ValueError, match="capital"):
        _write(path, TargetPositions(bad, _targets().targets))
    assert list(tmp_path.iterdir()) == []


def test_written_file_has_the_mode_of_a_normal_write(tmp_path):
    old = os.umask(0o022)
    try:
        plain = tmp_path / "plain.txt"
        plain.write_text("x")
        path = tmp_path / "t.json"
        _write(path)
    finally:
        os.umask(old)
    assert path.stat().st_mode & 0o777 == plain.stat().st_mode & 0o777 == 0o644


def test_afts3_commit_ignores_inherited_git_location_variables(checkout, monkeypatch):
    clean = afts3_commit(checkout)
    other = checkout.parent / "other"
    other.mkdir()
    _git(other, "init", "-q")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other / "no-index"))
    assert afts3_commit(checkout) == clean


def test_afts3_commit_takes_no_optional_locks(checkout, monkeypatch):
    calls = []
    real = subprocess.run

    def spy(cmd, *a, **k):
        calls.append(cmd)
        return real(cmd, *a, **k)

    monkeypatch.setattr(subprocess, "run", spy)
    afts3_commit(checkout)
    assert calls and all(c[:2] == ["git", "--no-optional-locks"] for c in calls)


@pytest.mark.parametrize(
    "number",
    [np.int64(3), np.int32(3), np.float64(3.0), np.float32(3.0), 3, 3.0],
)
def test_write_accepts_numpy_integers_and_floats(tmp_path, number):
    targets = TargetPositions(
        number, {"A": InstrumentTarget(pd.Timestamp("2026-12-04"), number, 3, 3, 3)}
    )
    path = tmp_path / "t.json"
    _write(path, targets)
    doc = read_targets(path)
    assert doc["capital"] == 3.0 and doc["instruments"]["A"]["upper"] == 3.0


def test_write_keeps_float32_exact_value(tmp_path):
    targets = TargetPositions(
        1e6, {"A": InstrumentTarget(pd.Timestamp("2026-12-04"), 0.5, 3, 3, 3)}
    )
    targets.targets["A"] = InstrumentTarget(
        pd.Timestamp("2026-12-04"), np.float32(0.5), 3, 3, 3
    )
    path = tmp_path / "t.json"
    _write(path, targets)
    assert read_targets(path)["instruments"]["A"]["price"] == 0.5


@pytest.mark.parametrize("bad", [np.bool_(True), np.bool_(False)])
def test_write_refuses_a_numpy_bool(tmp_path, bad):
    path = tmp_path / "t.json"
    with pytest.raises(ValueError, match="capital"):
        _write(path, TargetPositions(bad, _targets().targets))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "bad", [np.float32("nan"), np.float64("inf"), np.float32("-inf")]
)
def test_write_still_refuses_non_finite_numpy_floats(tmp_path, bad):
    path = tmp_path / "t.json"
    with pytest.raises(ValueError, match="capital"):
        _write(path, TargetPositions(bad, _targets().targets))
    assert list(tmp_path.iterdir()) == []


def test_write_accepts_a_plain_date_and_refuses_a_plain_datetime(tmp_path):
    def one(day):
        return TargetPositions(1e6, {"A": InstrumentTarget(day, 1.0, 1.0, 1.0, 1.0)})

    path = tmp_path / "t.json"
    _write(path, one(date(2026, 12, 4)))
    assert read_targets(path)["instruments"]["A"]["price_date"] == "2026-12-04"
    with pytest.raises(ValueError, match="price_date"):
        _write(tmp_path / "u.json", one(datetime(2026, 12, 4, 12, 0)))
    assert [p.name for p in tmp_path.iterdir()] == ["t.json"]


def test_write_fsyncs_the_directory_after_the_rename(tmp_path, monkeypatch):
    calls: list[str] = []
    real_replace, real_fsync, real_open = os.replace, os.fsync, os.open
    directories: set[int] = set()

    def replace(src, dst):
        calls.append("replace")
        real_replace(src, dst)

    def open_(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if Path(path) == tmp_path:
            directories.add(fd)
        return fd

    def fsync(fd):
        calls.append("fsync-dir" if fd in directories else "fsync-file")
        real_fsync(fd)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(os, "open", open_)
    monkeypatch.setattr(os, "fsync", fsync)
    _write(tmp_path / "t.json")
    assert calls == ["fsync-file", "replace", "fsync-dir"]


def test_write_succeeds_where_a_directory_cannot_be_opened(tmp_path, monkeypatch):
    real_open = os.open

    def open_(path, flags, *args, **kwargs):
        if Path(path) == tmp_path:
            raise PermissionError("cannot open a directory here")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", open_)
    _write(tmp_path / "t.json")
    validate_targets(read_targets(tmp_path / "t.json"))


def _fail_replace(monkeypatch):
    def boom(src, dst):
        raise OSError("disk gone")

    monkeypatch.setattr(os, "replace", boom)


def test_failed_write_removes_the_folder_it_created(tmp_path, monkeypatch):
    _fail_replace(monkeypatch)
    out = tmp_path / "new" / "deeper" / "t.json"
    with pytest.raises(OSError, match="disk gone"):
        _write(out)
    assert not (tmp_path / "new").exists()
    assert tmp_path.exists()


def test_failed_write_keeps_a_folder_that_existed(tmp_path, monkeypatch):
    _fail_replace(monkeypatch)
    (tmp_path / "old").mkdir()
    with pytest.raises(OSError, match="disk gone"):
        _write(tmp_path / "old" / "t.json")
    assert (tmp_path / "old").is_dir()
    assert list((tmp_path / "old").iterdir()) == []


def test_failed_write_keeps_a_created_folder_that_is_not_empty(tmp_path, monkeypatch):
    _fail_replace(monkeypatch)
    real_open = os.open

    def open_(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if str(path).endswith(".tmp"):  # someone else drops a file into the folder
            (Path(path).parent / "other.txt").write_text("x")
        return fd

    monkeypatch.setattr(os, "open", open_)
    with pytest.raises(OSError, match="disk gone"):
        _write(tmp_path / "new" / "t.json")
    assert [p.name for p in (tmp_path / "new").iterdir()] == ["other.txt"]


def test_write_succeeds_when_the_directory_fsync_fails(tmp_path, monkeypatch):
    real_fsync, real_open = os.fsync, os.open
    directories: set[int] = set()

    def open_(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if Path(path) == tmp_path:
            directories.add(fd)
        return fd

    def fsync(fd):
        if fd in directories:
            raise OSError("cannot flush a directory here")
        real_fsync(fd)

    monkeypatch.setattr(os, "open", open_)
    monkeypatch.setattr(os, "fsync", fsync)
    _write(tmp_path / "t.json")
    assert directories  # the flush was attempted
    validate_targets(read_targets(tmp_path / "t.json"))
    assert [p.name for p in tmp_path.iterdir()] == ["t.json"]


def test_failed_temp_file_open_removes_the_folder_it_created(tmp_path, monkeypatch):
    real_open = os.open

    def open_(path, flags, *args, **kwargs):
        if str(path).endswith(".tmp"):
            raise OSError("read-only file system")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", open_)
    with pytest.raises(OSError, match="read-only"):
        _write(tmp_path / "new" / "t.json")
    assert not (tmp_path / "new").exists()


def test_failed_fdopen_closes_the_temp_file_descriptor(tmp_path, monkeypatch):
    real_open = os.open
    opened: list[int] = []

    def open_(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if str(path).endswith(".tmp"):
            opened.append(fd)
        return fd

    def fdopen(fd, *args, **kwargs):
        raise OSError("cannot wrap the descriptor")

    monkeypatch.setattr(os, "open", open_)
    monkeypatch.setattr(os, "fdopen", fdopen)
    try:
        with pytest.raises(OSError, match="cannot wrap"):
            _write(tmp_path / "new" / "t.json")
        [fd] = opened
        with pytest.raises(OSError):  # closed: the descriptor is not leaked
            os.fstat(fd)
        assert not (tmp_path / "new").exists()  # temp file and folder removed
    finally:
        for fd in opened:  # a leaked descriptor must not outlive the test
            try:
                os.close(fd)
            except OSError:
                pass
