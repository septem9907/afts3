"""Command-line entry point (``afts3``).

Sub-commands:

- ``afts3 chapters``: list the chapter recipes (id, title, AFTS chapter, originals);
- ``afts3 chapter <id> [--out DIR]``: run a recipe and write a report;
- ``afts3 backtest <config.yaml> [--out DIR]``: run a YAML strategy config (see
  ``examples/configs/``) and write a report;
- ``afts3 data convert --source DIR --dest DIR``: convert the original CSVs to Parquet;
- ``afts3 pst check``: check the sibling pysystemtrade checkout (pin, environment);
- ``afts3 pst export``: write AFTS3 data in pysystemtrade's CSV layout;
- ``afts3 pst positions <config> --store PATH --capital X --out FILE``: write the
  target-positions file (``afts3.targets/1``) from a pysystemtrade store;
- ``afts3 pst reconcile --store PATH --targets DIR --strategy NAME --out FILE.md``:
  compare the targets files with pysystemtrade's recorded strategy positions.

Configuration and data errors are printed as ``error: ...`` with exit code 2. ``pst
positions`` and ``pst reconcile`` print an unexpected error's traceback above that line;
``afts3 --verbose ...`` prints it for an expected one too, and logs stage durations.
"""

import argparse
import sys
import traceback
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from afts3 import __version__
from afts3.log import configure

MAX_TITLE_WIDTH = 48  # longer recipe titles are truncated with "..."


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="afts3", description="Advanced Futures Trading Strategies, v3."
    )
    parser.add_argument("--version", action="version", version=f"afts3 {__version__}")
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="log stage durations to stderr, and show the traceback of any error in "
        "pst positions and pst reconcile",
    )
    sub = parser.add_subparsers(dest="command")
    data = sub.add_parser("data", help="data store commands")
    data_sub = data.add_subparsers(dest="data_command", required=True)
    convert = data_sub.add_parser("convert", help="convert original CSVs to Parquet")
    convert.add_argument("--source", type=Path, required=True)
    convert.add_argument("--dest", type=Path, required=True)
    convert.set_defaults(func=_run_convert)
    sub.add_parser("chapters", help="list chapter recipes").set_defaults(
        func=_run_chapters
    )
    chapter = sub.add_parser("chapter", help="run a chapter recipe")
    chapter.add_argument("id")
    chapter.add_argument("--out", type=Path, default=None)
    chapter.set_defaults(func=_run_chapter)
    backtest = sub.add_parser("backtest", help="run a YAML strategy config")
    backtest.add_argument("config", type=Path)
    backtest.add_argument("--out", type=Path, default=None)
    backtest.set_defaults(func=_run_backtest)
    pst = sub.add_parser("pst", help="pysystemtrade integration commands")
    pst_sub = pst.add_subparsers(dest="pst_command", required=True)
    pst_sub.add_parser(
        "check", help="check the sibling pysystemtrade checkout and environment"
    ).set_defaults(func=_run_pst_check)
    export = pst_sub.add_parser(
        "export", help="write AFTS3 data in pysystemtrade's CSV layout"
    )
    source = export.add_mutually_exclusive_group()
    source.add_argument("--instruments", help="comma-separated instrument codes")
    source.add_argument("--config", type=Path, help="YAML strategy config")
    export.add_argument("--to", type=Path, required=True, help="output directory")
    export.add_argument("--fx", default="", help="extra currencies, e.g. EUR,GBP")
    export.set_defaults(func=_run_pst_export)
    positions = pst_sub.add_parser(
        "positions", help="write the target-positions file from a pysystemtrade store"
    )
    positions.add_argument("config", type=Path, help="YAML strategy config")
    positions.add_argument("--store", type=Path, required=True)
    positions.add_argument("--capital", type=float, required=True)
    positions.add_argument("--out", type=Path, required=True)
    positions.set_defaults(func=_run_pst_positions)
    reconcile = pst_sub.add_parser(
        "reconcile",
        help="compare targets files with pysystemtrade's strategy positions",
    )
    reconcile.add_argument("--store", type=Path, required=True)
    reconcile.add_argument(
        "--targets", type=Path, required=True, help="folder of targets *.json files"
    )
    reconcile.add_argument("--strategy", required=True, help="pysystemtrade strategy")
    reconcile.add_argument("--out", type=Path, required=True, help="Markdown report")
    reconcile.add_argument(
        "--timezone",
        default=None,
        help="IANA zone of pysystemtrade's time stamps (default: this machine's)",
    )
    reconcile.set_defaults(func=_run_pst_reconcile)
    return parser


def _run_convert(args: argparse.Namespace) -> int:
    from afts3.data.convert import convert_all

    try:
        written = convert_all(args.source, args.dest)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {len(written)} files to {args.dest}")
    return 0


def _run_pst_check(args: argparse.Namespace) -> int:
    import json

    from afts3.integrations.pysystemtrade import pst_root
    from afts3.integrations.pysystemtrade.runner import (
        PstError,
        check_pin,
        run_driver,
    )

    root = pst_root()
    try:
        commit = check_pin(root)
        info = json.loads(run_driver("check_env.py", [], root=root))
        if not isinstance(info, dict) or not {"python", "pandas"} <= info.keys():
            raise ValueError(
                f"driver check_env.py printed {info!r}; "
                "expected a JSON object with 'python' and 'pandas'"
            )
    except (PstError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"root: {root}")
    print(f"commit: {commit}  pinned: yes")
    print(f"python: {info['python']}")
    print(f"pandas: {info['pandas']}")
    return 0


def _run_pst_export(args: argparse.Namespace) -> int:
    from afts3.config.models import load_config
    from afts3.data.parquet import ParquetRepository
    from afts3.integrations.pysystemtrade.export import export_csv

    costs: dict[str, float] = {}
    try:
        if args.config is not None:
            config = load_config(args.config)
            synthetic = sorted(set(config.instruments) & set(config.synthetic))
            if synthetic:
                raise ValueError(
                    f"synthetic instrument(s) {synthetic} cannot be exported: "
                    "pysystemtrade has no such price file"
                )
            codes = list(config.instruments)
            costs = {
                code: spec.cost_per_contract
                for code, spec in config.instruments.items()
                if spec.cost_per_contract is not None
            }
        elif args.instruments:
            codes = [c.strip() for c in args.instruments.split(",") if c.strip()]
        else:
            raise ValueError("give --instruments A,B or --config FILE")
        if not codes:
            raise ValueError("no instrument given: --instruments needs a code")
        currencies = [c.strip() for c in args.fx.split(",") if c.strip()]
        written = export_csv(
            ParquetRepository(), codes, args.to, currencies=currencies, costs=costs
        )
    except (FileNotFoundError, KeyError, ValueError, ValidationError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {len(written)} files to {args.to}")
    return 0


def _pst_failure(exc: Exception, verbose: bool) -> int:
    """Print ``error: ...`` as the last line of stderr; return exit code 2.

    The traceback goes above it when the error is not an expected one (a bad value,
    missing data, the sibling checkout) or with ``--verbose``. pysystemtrade's hook
    keeps the last lines of stderr, so the end of the traceback reaches its message.
    """
    from afts3.integrations.pysystemtrade.formats import MissingDataError
    from afts3.integrations.pysystemtrade.runner import PstError

    expected = isinstance(
        exc, ValueError | FileNotFoundError | MissingDataError | PstError
    )
    if verbose or not expected:
        traceback.print_exception(exc)
    message = str(exc.args[0] if isinstance(exc, KeyError) and exc.args else exc)
    if not expected:  # one line, so that the last line of stderr is the error
        message = " ".join(message.split())
    print(f"error: {message or type(exc).__name__}", file=sys.stderr)
    return 2


def _run_pst_positions(args: argparse.Namespace) -> int:
    import datetime
    import hashlib
    import math

    from afts3.backtest.targets import latest_targets
    from afts3.config.models import load_config
    from afts3.integrations.pysystemtrade import pst_root
    from afts3.integrations.pysystemtrade import repository as pst_repository
    from afts3.integrations.pysystemtrade import runner
    from afts3.integrations.pysystemtrade.targets_file import (
        afts3_commit,
        write_targets,
    )

    try:
        pysystemtrade_commit = runner.check_pin(pst_root())  # before anything else
        if not (math.isfinite(args.capital) and args.capital > 0):
            raise ValueError(f"--capital must be a positive number, got {args.capital}")
        source_commit = afts3_commit()
        digest = hashlib.sha256(args.config.read_bytes()).hexdigest()
        config = load_config(args.config).with_updates(capital=args.capital)
        repo = pst_repository.PstParquetRepository(args.store)
        targets = latest_targets(config, repo)
        write_targets(
            args.out,
            targets,
            strategy_config=str(args.config),
            config_sha256=digest,
            afts3_commit=source_commit,
            pysystemtrade_commit=pysystemtrade_commit,
            created_utc=datetime.datetime.now(datetime.UTC),
        )
    except Exception as exc:  # any failure: no file, exit 2
        return _pst_failure(exc, args.verbose)
    print(f"wrote {args.out}")
    return 0


def _run_pst_reconcile(args: argparse.Namespace) -> int:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from afts3.integrations.pysystemtrade import reconcile as pst_reconcile
    from afts3.integrations.pysystemtrade.targets_file import (
        read_targets,
        validate_targets,
    )

    try:
        tz = None if args.timezone is None else ZoneInfo(args.timezone)
        docs = []
        files_by_config: dict[str, list[str]] = {}
        skipped = []
        for path in sorted(Path(args.targets).glob("*.json")):
            if path.name.endswith(".partial.json"):  # a failed hook run's copy
                skipped.append(path.name)
                continue
            try:
                doc = read_targets(path)
                validate_targets(doc)
            except ValueError as exc:
                raise ValueError(f"{path}: {exc}") from exc
            docs.append(doc)
            files_by_config.setdefault(doc["strategy_config"], []).append(path.name)
        if not docs:
            note = f" (skipped partial files: {', '.join(skipped)})" if skipped else ""
            raise ValueError(f"{args.targets} holds no targets *.json file{note}")
        if len(files_by_config) > 1:
            mixed = "; ".join(
                f"{config!r}: {', '.join(names)}"
                for config, names in sorted(files_by_config.items())
            )
            raise ValueError(
                f"{args.targets} mixes strategy configs ({mixed}); "
                "use one folder per config"
            )
        codes = sorted({code for doc in docs for code in doc["instruments"]})
        present = pst_reconcile.store_strategies(args.store)
        if present and args.strategy not in present:
            # a mistyped strategy must not read as every position 0; a store with
            # no strategy position at all (the first cycle) is not refused
            raise ValueError(
                f"the store holds strategy positions for {', '.join(sorted(present))} "
                f"but none for strategy {args.strategy!r}; check --strategy"
            )
        positions = pst_reconcile.strategy_positions(
            args.store, args.strategy, codes, missing_ok=True
        )
        frame = pst_reconcile.reconcile(docs, positions, tz=tz)
        listed = set(codes)
        held_codes = [c for c in present.get(args.strategy, []) if c not in listed]
        latest = pst_reconcile.strategy_positions(args.store, args.strategy, held_codes)
        held = {
            code: float(series.iloc[-1])
            for code, series in latest.items()
            if len(series) and series.iloc[-1] != 0
        }
        zone = (
            args.timezone or f"machine local ({datetime.now().astimezone().tzname()})"
        )
        text = pst_reconcile.report_markdown(
            frame,
            args.strategy,
            time_zone=zone,
            held_unlisted=held,
            skipped_partial=skipped,
        )
        pst_reconcile.write_text_atomic(args.out, text)
    except Exception as exc:  # any failure: no file, exit 2
        return _pst_failure(exc, args.verbose)
    print(f"wrote {args.out}")
    return 0


def _chapter_label(chapter: int | None) -> str:
    """AFTS chapter number, or ``-`` for a recipe that has none (tactic 4)."""
    return "-" if chapter is None else str(chapter)


def _run_chapters(args: argparse.Namespace) -> int:
    from afts3.chapters import RECIPES, recipe_ids

    ids = recipe_ids()
    w = max(len("id"), *(len(rid) for rid in ids))
    title_width = min(MAX_TITLE_WIDTH, max(len(RECIPES[rid].title) for rid in ids))
    print(f"{'id':>{w}}  {'title':<{title_width}} {'AFTS ch':>7}  original files")
    for rid in ids:
        r = RECIPES[rid]
        title = r.title
        if len(title) > title_width:
            title = title[: title_width - 3] + "..."
        print(
            f"{rid:>{w}}  {title:<{title_width}} {_chapter_label(r.afts_chapter):>7}  "
            f"{', '.join(r.original_files)}"
        )
    return 0


def _run_chapter(args: argparse.Namespace) -> int:
    from afts3.chapters import RECIPES, recipe_ids, run_recipe
    from afts3.reporting.report import write_report

    recipe = RECIPES.get(str(args.id))
    if recipe is None:
        ids = ", ".join(recipe_ids())
        print(f"error: unknown chapter {args.id!r}; valid ids: {ids}", file=sys.stderr)
        return 2
    out = args.out if args.out is not None else Path("outputs") / f"chapter-{args.id}"
    try:
        result = run_recipe(recipe.id)
    except (FileNotFoundError, KeyError, ValueError, ValidationError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    info = {
        "Recipe": recipe.id,
        "Title": recipe.title,
        "AFTS chapter": _chapter_label(recipe.afts_chapter),
        "Original files": ", ".join(recipe.original_files),
    }
    config_text = recipe.config.read_text() if recipe.config is not None else None
    path = write_report(
        result, out, f"Chapter {recipe.id}: {recipe.title}", info, config_text
    )
    print(f"wrote {path}")
    return 0


def _run_backtest(args: argparse.Namespace) -> int:
    from afts3.backtest.engine import run_backtest
    from afts3.chapters import backtest_as_chapter_result
    from afts3.config.models import load_config
    from afts3.data.parquet import ParquetRepository
    from afts3.reporting.report import write_report

    out = args.out if args.out is not None else Path("outputs") / args.config.stem
    try:
        result = run_backtest(load_config(args.config), ParquetRepository())
    except (FileNotFoundError, KeyError, ValueError, ValidationError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    path = write_report(
        backtest_as_chapter_result(result),
        out,
        f"Backtest: {args.config.stem}",
        {"Config": str(args.config)},
        args.config.read_text(),
    )
    print(f"wrote {path}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    configure(args.verbose)
    func = getattr(args, "func", None)
    return func(args) if func else 0


if __name__ == "__main__":
    raise SystemExit(main())
