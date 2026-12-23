"""Generate pysystemtrade parity fixtures by running each case in the sibling checkout.

For each case: export the config's instruments from AFTS3's data to a temporary folder
(``export_csv``, leaving out the carry rows without contract ids, which hold no price
and which pysystemtrade's carry cannot read), write ``pst_system_config`` as JSON,
run ``tools/pst/run_case.py`` in the sibling environment (``run_driver``, after the
pin check) and write ``tests/fixtures/parity/<case>/``: one folder per instrument
with a Parquet file per stage, plus ``meta.json``. Market data stays in the temporary
folder. Nothing is written for a case whose export or driver fails, and an existing
fixture is replaced only after the new one is complete. Fixtures are never edited by
hand.

``--compare`` runs the cases without writing any fixture and says how much each file
would change.

Usage: AFTS3_PST_ROOT=../pysystemtrade uv run python tools/make_pst_parity.py <case...>
"""

from __future__ import annotations

import argparse
import datetime
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from afts3.config.models import StrategyConfig, load_config
from afts3.data.parquet import ParquetRepository
from afts3.data.repository import MarketDataRepository
from afts3.integrations.pysystemtrade import PINNED_COMMIT, pst_root
from afts3.integrations.pysystemtrade.export import export_csv
from afts3.integrations.pysystemtrade.pst_config import (
    pst_export_costs,
    pst_run_options,
    pst_system_config,
)
from afts3.integrations.pysystemtrade.runner import (
    GitFn,
    PstError,
    check_pin,
    run_driver,
)

REPO_ROOT = Path(__file__).resolve().parent.parent

PARITY_CASES: dict[str, Path] = {
    "p1-ewmac": REPO_ROOT / "tools" / "pst" / "cases" / "p1_ewmac.yaml",
    "p2-ch11": REPO_ROOT / "examples" / "configs" / "ch11_trend_and_carry.yaml",
}
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "parity"
DRIVER = "run_case.py"
DRIVER_TIMEOUT = 3600.0
SKIP_ROWS_WITHOUT_CONTRACTS = True
"""Leave carry rows without contract ids out of the export (PST-015 in
``docs/parity-log.md``); ``meta.json`` records the same value."""

RUN_META = ("created_utc", "afts3_commit", "afts3_dirty", "pysystemtrade_commit")
"""The ``meta.json`` entries that name a run; ``--compare`` leaves them out."""


class ParityError(RuntimeError):
    """The driver's output does not hold every stage of every instrument."""


def expected_stages(rules: Sequence[str]) -> list[str]:
    """Fixture names of the stages ``run_case.py`` writes for these rule variations.

    AFTS: new
    """
    per_rule = [
        s for rule in rules for s in (f"forecast_raw_{rule}", f"forecast_{rule}")
    ]
    return [
        "vol",
        *per_rule,
        "combined_forecast",
        "position",
        "buffered_position",
        "pnl",
    ]


def pysystemtrade_head() -> str:
    """HEAD of the sibling checkout, after the pin check (``check_pin``).

    AFTS: new
    """
    return check_pin(pst_root())


def same_pysystemtrade_code(
    committed: str, fresh: str, root: Path, git: GitFn | None = None
) -> bool:
    """Whether a fresh run's ``pysystemtrade_commit`` is the committed code.

    The committed fixtures record ``PINNED_COMMIT``. A fresh run matches when it
    records the HEAD that ``check_pin`` accepts for ``root``: the pin, or a bridge
    branch descendant of it. A checkout that ``check_pin`` refuses is not a different
    commit, so its ``PstError`` goes through and says what is wrong.

    AFTS: new
    """
    return committed == PINNED_COMMIT and check_pin(root, git) == fresh


def afts3_head() -> tuple[str, bool]:
    """AFTS3's HEAD commit and whether the working tree has uncommitted changes.

    AFTS: new
    """

    def git(*args: str) -> str:
        done = subprocess.run(
            ["git", "-C", str(REPO_ROOT), *args],
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.strip()

    return git("rev-parse", "HEAD"), bool(git("status", "--porcelain"))


def utc_now() -> str:
    """The current UTC time, ISO 8601 to the second.

    AFTS: new
    """
    now = datetime.datetime.now(datetime.UTC).replace(microsecond=0)
    return now.isoformat().replace("+00:00", "Z")


def _driver_summary(stdout: str) -> dict:
    lines = stdout.strip().splitlines()
    if not lines:
        raise ParityError(f"driver {DRIVER} printed nothing")
    try:
        return json.loads(lines[-1])  # pysystemtrade's log may precede it
    except json.JSONDecodeError as exc:
        raise ParityError(
            f"driver {DRIVER}: last line is not JSON: {lines[-1]!r}"
        ) from exc


def _check_output(summary: dict, out: Path, codes: list[str], rules: list[str]) -> None:
    """Raise ``ParityError`` unless every instrument has every stage file."""
    stages = expected_stages(rules)
    reported = summary.get("instruments", {})
    if sorted(reported) != sorted(codes):
        raise ParityError(
            f"driver {DRIVER} reported instruments {sorted(reported)}, "
            f"expected {sorted(codes)}"
        )
    for code in codes:
        missing = [
            s
            for s in stages
            if s not in reported[code] or not (out / code / f"{s}.parquet").exists()
        ]
        if missing:
            raise ParityError(f"{code}: driver {DRIVER} wrote no stage(s) {missing}")


def _shown_path(path: Path) -> str:
    """``path`` relative to the repository when inside it (no home folder in meta)."""
    try:
        return Path(path).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def _replace(source: Path, dest: Path) -> None:
    """Put the complete folder ``source`` at ``dest``, replacing an old one last."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = dest.parent / f".{dest.name}-new"
    old = dest.parent / f".{dest.name}-old"
    for leftover in (staging, old):
        if leftover.exists():
            shutil.rmtree(leftover)
    shutil.copytree(source, staging)
    if dest.exists():
        dest.rename(old)
    staging.rename(dest)
    if old.exists():
        shutil.rmtree(old)


def make_case(
    case: str,
    config_path: Path,
    out_dir: Path,
    *,
    repo: MarketDataRepository,
    runner: Callable[..., str],
    pysystemtrade_commit: str,
    afts3_commit: tuple[str, bool],
    created_utc: str,
) -> Path:
    """Export, run the driver and write ``out_dir/<case>``; return that folder.

    AFTS: new
    """
    config: StrategyConfig = load_config(config_path)
    pst = pst_system_config(config, repo.catalogue())  # refuses before any export
    options = pst_run_options(config)
    costs = pst_export_costs(config)
    codes = list(config.instruments)
    rules = list(pst["trading_rules"])
    with tempfile.TemporaryDirectory(prefix="afts3_pst_parity_") as tmp:
        work = Path(tmp)
        csv_dir, out, config_file = work / "csv", work / "out", work / "config.json"
        files = export_csv(
            repo,
            codes,
            csv_dir,
            costs=costs,
            skip_rows_without_contracts=SKIP_ROWS_WITHOUT_CONTRACTS,
        )
        config_file.write_text(json.dumps(pst, indent=2, allow_nan=False) + "\n")
        args = [
            "--csv",
            str(csv_dir),
            "--config",
            str(config_file),
            "--out",
            str(out),
            "--instruments",
            ",".join(codes),
            "--roundpositions" if options["roundpositions"] else "--no-roundpositions",
            "--delayfill" if options["delayfill"] else "--no-delayfill",
        ]
        summary = _driver_summary(runner(DRIVER, args, timeout=DRIVER_TIMEOUT))
        _check_output(summary, out, codes, rules)
        commit, dirty = afts3_commit
        meta = {
            "case": case,
            "pysystemtrade_commit": pysystemtrade_commit,
            "afts3_commit": commit,
            "afts3_dirty": dirty,
            "created_utc": created_utc,
            "instruments": codes,
            "rules": rules,
            "config": {
                "path": _shown_path(config_path),
                "afts3": config.model_dump(mode="json"),
                "pysystemtrade": pst,
                "run_options": options,
            },
            "export_rules": {
                "function": "afts3.integrations.pysystemtrade.export.export_csv",
                "source": type(repo).__name__,
                "instruments": codes,
                "costs": costs,
                "skip_rows_without_contracts": SKIP_ROWS_WITHOUT_CONTRACTS,
                "files": sorted(p.relative_to(csv_dir).as_posix() for p in files),
            },
            "stages": summary.get("stages", {}),
            "driver_versions": summary.get("versions", {}),
        }
        (out / "meta.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n"
        )
        dest = Path(out_dir) / case
        _replace(out, dest)
    return dest


def generate(
    cases: Sequence[str],
    out_dir: Path = FIXTURES,
    *,
    cases_map: Mapping[str, Path] | None = None,
    repo: MarketDataRepository | None = None,
    runner: Callable[..., str] = run_driver,
    pst_commit: Callable[[], str] = pysystemtrade_head,
    afts3_commit: Callable[[], tuple[str, bool]] = afts3_head,
    now: Callable[[], str] = utc_now,
) -> list[Path]:
    """Generate the parity fixtures of ``cases`` under ``out_dir``.

    Every case id is checked against the known cases first (``ValueError`` naming
    the unknown id and the known ones, nothing run). Returns the case folders.

    AFTS: new
    """
    known = dict(PARITY_CASES if cases_map is None else cases_map)
    unknown = [c for c in cases if c not in known]
    if unknown:
        raise ValueError(
            f"unknown parity case(s) {', '.join(map(repr, unknown))}; "
            f"known: {', '.join(known)}"
        )
    repo = ParquetRepository() if repo is None else repo
    pysystemtrade_commit = pst_commit()
    commit = afts3_commit()
    return [
        make_case(
            case,
            known[case],
            out_dir,
            repo=repo,
            runner=runner,
            pysystemtrade_commit=pysystemtrade_commit,
            afts3_commit=commit,
            created_utc=now(),
        )
        for case in cases
    ]


def _frame_difference(new: pd.DataFrame, old: pd.DataFrame) -> str | None:
    """How two stage frames (``date`` and value columns) differ; ``None`` if equal."""
    if len(new) != len(old):
        return f"{len(new)} rows, tracked {len(old)}"
    if list(new) != list(old) or not new["date"].equals(old["date"]):
        return "other columns or dates"
    a, b = (f.drop(columns="date").to_numpy(dtype="float64") for f in (new, old))
    changed = (a != b) & ~(np.isnan(a) & np.isnan(b))
    if not changed.any():
        return None
    text = f"{int(changed.any(axis=1).sum())} of {len(old)} rows differ"
    one_side = np.isnan(a) != np.isnan(b)
    size = np.where(changed & ~one_side, np.abs(a - b), 0.0).max(axis=0)
    scale = np.abs(np.nan_to_num(b)).max(axis=0)
    if size.any():
        relative = size / np.where(scale == 0, 1.0, scale)
        text += f", by up to {relative.max():.1e}"
    if one_side.any():
        text += f", {int(one_side.any(axis=1).sum())} of them empty on one side"
    return text


def _json_difference(new: Path, old: Path) -> str | None:
    """The top-level entries of two JSON files that differ, ``RUN_META`` left out."""
    a, b = json.loads(new.read_text()), json.loads(old.read_text())
    keys = sorted((a.keys() | b.keys()) - set(RUN_META))
    changed = [k for k in keys if (k in a, a.get(k)) != (k in b, b.get(k))]
    return f"{', '.join(changed)} differ" if changed else None


def fixture_differences(fresh: Path, tracked: Path) -> list[str]:
    """One line for each file of a case that differs between two folders.

    A stage's line gives the number of rows that differ and the largest difference,
    relative to the largest tracked value of its column.

    AFTS: new
    """

    def files(folder: Path) -> set[str]:
        return {
            p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()
        }

    new_files, old_files = files(fresh), files(tracked)
    lines = []
    for name in sorted(new_files | old_files):
        if name not in old_files:
            problem: str | None = "only in the fresh run"
        elif name not in new_files:
            problem = "only in the tracked fixture"
        elif name.endswith(".parquet"):
            frames = (pd.read_parquet(folder / name) for folder in (fresh, tracked))
            problem = _frame_difference(*frames)
        else:
            problem = _json_difference(fresh / name, tracked / name)
        if problem is not None:
            lines.append(f"{name}: {problem}")
    return lines


def _compare(cases: Sequence[str]) -> None:
    """Run ``cases`` into a temporary folder and print how each file would change."""
    with tempfile.TemporaryDirectory(prefix="afts3_pst_compare_") as tmp:
        for folder in generate(cases, out_dir=Path(tmp)):
            lines = fixture_differences(folder, FIXTURES / folder.name)
            if not lines:
                print(f"{folder.name}: equal to the tracked fixture")
                continue
            plural = "" if len(lines) == 1 else "s"
            print(f"{folder.name}: {len(lines)} difference{plural}")
            for line in lines:
                print(f"  {line}")


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``make_pst_parity.py <case...>``; returns the exit code.

    AFTS: new
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="+", help=f"cases: {', '.join(PARITY_CASES)}")
    parser.add_argument(
        "--compare",
        action="store_true",
        help="write no fixture; say how much each file would change",
    )
    args = parser.parse_args(argv)
    try:
        if args.compare:
            _compare(args.cases)
            return 0
        folders = generate(args.cases)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (PstError, ParityError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for folder in folders:
        print(f"wrote {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
