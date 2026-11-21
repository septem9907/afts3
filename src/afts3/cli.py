"""Command-line entry point. Later tasks register sub-commands on the parser."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from afts3 import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="afts3", description="Advanced Futures Trading Strategies, v3."
    )
    parser.add_argument("--version", action="version", version=f"afts3 {__version__}")
    sub = parser.add_subparsers(dest="command")
    data = sub.add_parser("data", help="data store commands")
    data_sub = data.add_subparsers(dest="data_command", required=True)
    convert = data_sub.add_parser("convert", help="convert original CSVs to Parquet")
    convert.add_argument("--source", type=Path, required=True)
    convert.add_argument("--dest", type=Path, required=True)
    convert.set_defaults(func=_run_convert)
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


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    func = getattr(args, "func", None)
    return func(args) if func else 0


if __name__ == "__main__":
    raise SystemExit(main())
