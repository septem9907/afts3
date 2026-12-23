"""``tools/make_pst_parity.py``: export, driver call and fixture writing per case."""

import json
from pathlib import Path

import pandas as pd
import pytest
from tools import make_pst_parity
from tools.golden.fixture_io import write_fixture
from tools.make_pst_parity import ParityError

from afts3.config.models import load_config
from afts3.integrations.pysystemtrade.pst_config import pst_system_config
from afts3.integrations.pysystemtrade.runner import PstError
from tests.conftest import REPO_ROOT
from tests.fakes import FakeRepository

PIN = "e70f2c886ed9470f1f076f4021ae2bb7d66b7c31"
CASE_YAML = """\
name: t_case
capital: 100000
risk_target: 0.2
instruments:
  AAA: {weight: 1.0%s}
rules:
  - {rule: ewmac, fast_span: 16}
fdm: 1.0
"""
STAGES = [
    "vol",
    "forecast_raw_ewmac16_64",
    "forecast_ewmac16_64",
    "combined_forecast",
    "position",
    "buffered_position",
    "pnl",
]


def _cases(tmp_path: Path, extra: str = "") -> dict[str, Path]:
    path = tmp_path / "t_case.yaml"
    path.write_text(CASE_YAML % extra)
    return {"t-case": path}


def _args(argv: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for i, token in enumerate(argv):
        if token.startswith("--"):
            nxt = argv[i + 1] if i + 1 < len(argv) else ""
            out[token] = "" if nxt.startswith("--") else nxt
    return out


class FakeDriver:
    """Stands in for ``run_driver``: writes stage fixtures as ``run_case.py`` does."""

    def __init__(self, stages=STAGES, fail: Exception | None = None):
        self.stages = stages
        self.fail = fail
        self.calls: list[tuple[str, list[str]]] = []
        self.seen: dict = {}

    def __call__(self, name, args, **kwargs):
        self.calls.append((name, list(args)))
        if self.fail is not None:
            raise self.fail
        opts = _args(list(args))
        csv = Path(opts["--csv"])
        self.seen["spreadcosts"] = pd.read_csv(csv / "csvconfig" / "spreadcosts.csv")
        self.seen["adjusted"] = sorted(
            p.name for p in (csv / "adjusted_prices_csv").iterdir()
        )
        self.seen["config"] = json.loads(Path(opts["--config"]).read_text())
        self.seen["multiple"] = {
            p.stem: pd.read_csv(p, index_col=0, parse_dates=True)
            for p in (csv / "multiple_prices_csv").iterdir()
        }
        out = Path(opts["--out"])
        index = pd.bdate_range("2020-01-01", periods=3)
        for code in opts["--instruments"].split(","):
            outputs = {s: pd.Series([1.0, 2.0, 3.0], index=index) for s in self.stages}
            write_fixture(out, code, outputs, {}, {"instrument": code})
        summary = {
            "instruments": {
                code: list(self.stages) for code in opts["--instruments"].split(",")
            },
            "stages": {"vol": {"method": "m", "units": "u"}},
        }
        return "a log line from pysystemtrade\n" + json.dumps(summary) + "\n"


def _make(tmp_path, driver, cases, out=None):
    return make_pst_parity.generate(
        ["t-case"],
        out if out is not None else tmp_path / "parity",
        cases_map=cases,
        repo=FakeRepository(),
        runner=driver,
        pst_commit=lambda: PIN,
        afts3_commit=lambda: ("abc123", True),
        now=lambda: "2026-12-05T00:00:00Z",
    )


def test_parity_cases_are_the_spec_cases():
    assert make_pst_parity.PARITY_CASES == {
        "p1-ewmac": REPO_ROOT / "tools" / "pst" / "cases" / "p1_ewmac.yaml",
        "p2-ch11": REPO_ROOT / "examples" / "configs" / "ch11_trend_and_carry.yaml",
    }
    for path in make_pst_parity.PARITY_CASES.values():
        load_config(path)


def test_make_pst_parity_calls_driver(tmp_path):
    cases = _cases(tmp_path)
    driver = FakeDriver()
    _make(tmp_path, driver, cases)
    assert len(driver.calls) == 1
    name, argv = driver.calls[0]
    assert name == "run_case.py"
    opts = _args(argv)
    assert opts["--instruments"] == "AAA"
    assert "--no-roundpositions" in argv and "--no-delayfill" in argv
    assert driver.seen["adjusted"] == ["AAA.csv"]
    repo = FakeRepository()
    expected = pst_system_config(load_config(cases["t-case"]), repo.catalogue())
    assert driver.seen["config"] == expected
    # the export and the driver's output live in a temporary folder, now removed
    assert not Path(opts["--csv"]).exists()
    assert not Path(opts["--out"]).exists()


def test_make_pst_parity_meta(tmp_path):
    cases = _cases(tmp_path)
    (folder,) = _make(tmp_path, FakeDriver(), cases)
    assert folder == tmp_path / "parity" / "t-case"
    meta = json.loads((folder / "meta.json").read_text())
    assert meta["case"] == "t-case"
    assert meta["pysystemtrade_commit"] == PIN
    assert meta["afts3_commit"] == "abc123"
    assert meta["afts3_dirty"] is True
    assert meta["created_utc"] == "2026-12-05T00:00:00Z"
    assert meta["instruments"] == ["AAA"]
    assert meta["stages"] == {"vol": {"method": "m", "units": "u"}}
    config = meta["config"]
    assert config["path"] == str(cases["t-case"])
    assert config["afts3"]["capital"] == 100000
    assert config["pysystemtrade"]["notional_trading_capital"] == 100000
    assert config["run_options"] == {"delayfill": False, "roundpositions": False}
    rules = meta["export_rules"]
    assert rules["function"] == "afts3.integrations.pysystemtrade.export.export_csv"
    assert rules["instruments"] == ["AAA"]
    assert rules["costs"] == {}
    assert rules["skip_rows_without_contracts"] is True
    assert "adjusted_prices_csv/AAA.csv" in rules["files"]
    for stage in STAGES:
        assert (folder / "AAA" / f"{stage}.parquet").exists()


def test_meta_names_repository_paths_relative(tmp_path):
    # no home folder in a committed meta.json
    inside = make_pst_parity.PARITY_CASES["p1-ewmac"]
    assert make_pst_parity._shown_path(inside) == "tools/pst/cases/p1_ewmac.yaml"
    outside = tmp_path / "case.yaml"
    assert make_pst_parity._shown_path(outside) == str(outside)


def test_make_pst_parity_writes_nothing_on_failure(tmp_path):
    cases = _cases(tmp_path)
    out = tmp_path / "parity"
    with pytest.raises(PstError, match="boom"):
        _make(tmp_path, FakeDriver(fail=PstError("boom")), cases, out)
    assert not out.exists() or list(out.iterdir()) == []


def test_make_pst_parity_keeps_old_fixture_on_failure(tmp_path):
    cases = _cases(tmp_path)
    out = tmp_path / "parity"
    (folder,) = _make(tmp_path, FakeDriver(), cases, out)
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    with pytest.raises(PstError):
        _make(tmp_path, FakeDriver(fail=PstError("boom")), cases, out)
    after = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    assert after == before
    assert sorted(p.name for p in out.iterdir()) == ["t-case"]


def test_make_pst_parity_rejects_incomplete_driver_output(tmp_path):
    cases = _cases(tmp_path)
    out = tmp_path / "parity"
    with pytest.raises(ParityError, match=r"AAA.*pnl"):
        _make(tmp_path, FakeDriver(stages=STAGES[:-1]), cases, out)
    assert not out.exists() or list(out.iterdir()) == []


def test_make_pst_parity_unknown_case(tmp_path):
    driver = FakeDriver()
    out = tmp_path / "parity"
    with pytest.raises(ValueError, match=r"'nope'.*p1-ewmac"):
        make_pst_parity.generate(
            ["p1-ewmac", "nope"],
            out,
            repo=FakeRepository(),
            runner=driver,
            pst_commit=lambda: PIN,
            afts3_commit=lambda: ("abc123", False),
        )
    assert driver.calls == []
    assert not out.exists()


def test_make_pst_parity_passes_config_costs_to_export(tmp_path):
    driver = FakeDriver()
    _make(tmp_path, driver, _cases(tmp_path, ", cost_per_contract: 3.0"))
    spread = driver.seen["spreadcosts"].set_index("Instrument")["SpreadCost"]
    assert spread["AAA"] == pytest.approx(3.0 / 10.0)  # AAA's multiplier is 10


def test_make_pst_parity_refuses_overridden_multiplier(tmp_path):
    driver = FakeDriver()
    with pytest.raises(ValueError, match=r"AAA.*multiplier"):
        _make(tmp_path, driver, _cases(tmp_path, ", multiplier: 20.0"))
    assert driver.calls == []


def test_main_reports_unknown_case(capsys):
    assert make_pst_parity.main(["nope"]) == 2
    assert "nope" in capsys.readouterr().err


class ContractGap(FakeRepository):
    """AAA's carry table holds a row without contracts, price or carry (a holiday)."""

    GAP = pd.Timestamp("2020-01-08")

    def carry(self, code):
        frame = super().carry(code)
        if code == "AAA":
            row = frame.index.get_loc(self.GAP)
            for column in frame.columns:
                frame.iloc[row, frame.columns.get_loc(column)] = (
                    pd.NA if column.endswith("_contract") else float("nan")
                )
        return frame


def test_make_pst_parity_exports_without_rows_lacking_contracts(tmp_path):
    # pysystemtrade's carry cannot parse the "" of a missing contract (PST-015): the
    # export leaves such rows out, and meta.json records the same setting
    driver = FakeDriver()
    (folder,) = make_pst_parity.generate(
        ["t-case"],
        tmp_path / "parity",
        cases_map=_cases(tmp_path),
        repo=ContractGap(),
        runner=driver,
        pst_commit=lambda: PIN,
        afts3_commit=lambda: ("abc123", True),
        now=lambda: "2026-12-05T00:00:00Z",
    )
    exported = driver.seen["multiple"]["AAA"]
    assert ContractGap.GAP not in exported.index
    assert len(exported) == len(ContractGap().carry("AAA")) - 1
    meta = json.loads((folder / "meta.json").read_text())
    assert meta["export_rules"]["skip_rows_without_contracts"] is True
    assert make_pst_parity.SKIP_ROWS_WITHOUT_CONTRACTS is True


BRIDGE_HEAD = "f" * 40


def _checkout_git(head: str, changed: list[str], status: str = ""):
    """Fake git for a checkout at ``head`` descending from the pin, clean unless
    ``status`` (``git status --porcelain -z``) says otherwise."""

    def git(root, args):
        args = list(args)
        if args == ["rev-parse", "HEAD"]:
            return head
        if args[:2] == ["merge-base", "--is-ancestor"]:
            return ""
        if args[:2] == ["diff", "--name-status"]:
            return "".join(f"M\0{path}\0" for path in changed)
        if args == ["status", "--porcelain", "-z"]:
            return status
        raise AssertionError(args)

    return git


def test_same_pst_code_accepts_pin_for_pin(tmp_path):
    asked = []

    def git(root, args):
        asked.append((root, args[0]))
        return _checkout_git(PIN, [])(root, args)

    assert make_pst_parity.same_pysystemtrade_code(PIN, PIN, tmp_path, git)
    assert asked == [(tmp_path, "rev-parse"), (tmp_path, "status")]


@pytest.mark.parametrize("head", [PIN, BRIDGE_HEAD])
def test_same_pst_code_reports_a_modified_tracked_file(tmp_path, head):
    status = " M afts3_bridge/run_guarded.py\0"
    git = _checkout_git(head, ["afts3_bridge/run_guarded.py"], status)
    with pytest.raises(PstError, match="modified: afts3_bridge/run_guarded.py"):
        make_pst_parity.same_pysystemtrade_code(PIN, head, tmp_path, git)


def test_same_pst_code_reports_a_missing_checkout(tmp_path):
    with pytest.raises(PstError, match="no pysystemtrade checkout"):
        make_pst_parity.same_pysystemtrade_code(PIN, PIN, tmp_path / "none")


def test_same_pst_code_accepts_bridge_descendant_of_pin(tmp_path):
    git = _checkout_git(BRIDGE_HEAD, ["afts3_bridge/x.py", "AFTS3-PATCHES.md"])
    assert make_pst_parity.same_pysystemtrade_code(PIN, BRIDGE_HEAD, tmp_path, git)


def test_same_pst_code_reports_a_head_changing_a_file_outside_the_bridge(tmp_path):
    git = _checkout_git(BRIDGE_HEAD, ["afts3_bridge/x.py", "sysquant/estimators.py"])
    with pytest.raises(PstError, match="sysquant/estimators.py"):
        make_pst_parity.same_pysystemtrade_code(PIN, BRIDGE_HEAD, tmp_path, git)


def test_same_pst_code_refuses_fresh_commit_that_is_not_the_checkout_head(tmp_path):
    git = _checkout_git(BRIDGE_HEAD, ["afts3_bridge/x.py"])
    other = "a" * 40
    assert not make_pst_parity.same_pysystemtrade_code(PIN, other, tmp_path, git)


def test_same_pst_code_refuses_committed_value_other_than_the_pin(tmp_path):
    git = _checkout_git(BRIDGE_HEAD, ["afts3_bridge/x.py"])
    assert not make_pst_parity.same_pysystemtrade_code(
        BRIDGE_HEAD, BRIDGE_HEAD, tmp_path, git
    )


def test_same_pst_code_accepts_the_fork_housekeeping_commit(tmp_path):
    def git(root, args):
        args = list(args)
        if args[:2] == ["diff", "--name-status"]:
            return "M\0.gitignore\0D\0CLAUDE.md\0A\0afts3_bridge/x.py\0"
        return _checkout_git(BRIDGE_HEAD, [])(root, args)

    assert make_pst_parity.same_pysystemtrade_code(PIN, BRIDGE_HEAD, tmp_path, git)


def test_same_pst_code_reports_a_modified_claude_md(tmp_path):
    def git(root, args):
        args = list(args)
        if args[:2] == ["diff", "--name-status"]:
            return "M\0CLAUDE.md\0"
        return _checkout_git(BRIDGE_HEAD, [])(root, args)

    with pytest.raises(PstError, match="CLAUDE.md"):
        make_pst_parity.same_pysystemtrade_code(PIN, BRIDGE_HEAD, tmp_path, git)


def _stage(folder: Path, values, start="2020-01-01", name="vol") -> None:
    folder.mkdir(parents=True, exist_ok=True)
    dates = pd.bdate_range(start, periods=len(values))
    frame = pd.DataFrame({"date": dates, "value": values})
    frame.to_parquet(folder / f"{name}.parquet")


@pytest.mark.parametrize(
    ("fresh", "expected"),
    [
        ([1.0, 2.0, -4.0], []),
        ([1.0, 2.0, -5.0], ["AAA/vol.parquet: 1 of 3 rows differ, by up to 2.5e-01"]),
        # a NaN on one side has no size, but the row differs
        (
            [1.0, float("nan"), -4.0],
            ["AAA/vol.parquet: 1 of 3 rows differ, 1 of them empty on one side"],
        ),
        ([1.0, 2.0], ["AAA/vol.parquet: 2 rows, tracked 3"]),
    ],
    ids=["equal", "value", "nan", "rows"],
)
def test_fixture_differences_say_how_much(tmp_path, fresh, expected):
    # relative to the largest tracked value of the column: 1.0 of 4.0
    _stage(tmp_path / "old" / "AAA", [1.0, 2.0, -4.0])
    _stage(tmp_path / "new" / "AAA", fresh)
    found = make_pst_parity.fixture_differences(tmp_path / "new", tmp_path / "old")
    assert found == expected


def test_fixture_differences_see_empty_rows_on_both_sides_as_equal(tmp_path):
    for side in ("old", "new"):
        _stage(tmp_path / side / "AAA", [float("nan"), 0.0, 0.0])
    assert make_pst_parity.fixture_differences(tmp_path / "new", tmp_path / "old") == []


def test_fixture_differences_name_moved_dates_and_missing_files(tmp_path):
    _stage(tmp_path / "old" / "AAA", [1.0, 2.0])
    _stage(tmp_path / "new" / "AAA", [1.0, 2.0], start="2020-01-02")
    _stage(tmp_path / "old" / "AAA", [1.0], name="gone")
    _stage(tmp_path / "new" / "AAA", [1.0], name="extra")
    assert make_pst_parity.fixture_differences(tmp_path / "new", tmp_path / "old") == [
        "AAA/extra.parquet: only in the fresh run",
        "AAA/gone.parquet: only in the tracked fixture",
        "AAA/vol.parquet: other columns or dates",
    ]


def test_fixture_differences_of_meta_leave_out_what_every_run_changes(tmp_path):
    run = {"created_utc": "a", "afts3_commit": "b", "pysystemtrade_commit": "c"}
    for side, extra in (("old", {}), ("new", {"driver_versions": {"pandas": "9"}})):
        (tmp_path / side).mkdir()
        meta = {**{k: v + side for k, v in run.items()}, "rules": [], **extra}
        (tmp_path / side / "meta.json").write_text(json.dumps(meta))
    found = make_pst_parity.fixture_differences(tmp_path / "new", tmp_path / "old")
    assert found == ["meta.json: driver_versions differ"]


def _compare(monkeypatch, tmp_path, fresh):
    tracked = tmp_path / "tracked"
    _stage(tracked / "p1-ewmac" / "AAA", [1.0, 2.0, -4.0])

    def generate(cases, out_dir):
        assert list(cases) == ["p1-ewmac"] and out_dir != tracked
        _stage(out_dir / "p1-ewmac" / "AAA", fresh)
        return [out_dir / "p1-ewmac"]

    monkeypatch.setattr(make_pst_parity, "FIXTURES", tracked)
    monkeypatch.setattr(make_pst_parity, "generate", generate)
    before = {p: p.read_bytes() for p in tracked.rglob("*.parquet")}
    assert make_pst_parity.main(["--compare", "p1-ewmac"]) == 0
    assert {p: p.read_bytes() for p in tracked.rglob("*.parquet")} == before


def test_compare_prints_the_differences_and_writes_nothing(
    tmp_path, monkeypatch, capsys
):
    _compare(monkeypatch, tmp_path, [1.0, 2.0, -5.0])
    assert capsys.readouterr().out.splitlines() == [
        "p1-ewmac: 1 difference",
        "  AAA/vol.parquet: 1 of 3 rows differ, by up to 2.5e-01",
    ]


def test_compare_says_when_a_case_is_equal(tmp_path, monkeypatch, capsys):
    _compare(monkeypatch, tmp_path, [1.0, 2.0, -4.0])
    assert capsys.readouterr().out == "p1-ewmac: equal to the tracked fixture\n"
