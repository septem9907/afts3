"""Command-line entry point. Later tasks register sub-commands on the parser."""

import argparse
from collections.abc import Sequence

from afts3 import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="afts3", description="Advanced Futures Trading Strategies, v3."
    )
    parser.add_argument("--version", action="version", version=f"afts3 {__version__}")
    # Sub-commands are added by later tasks via this object.
    parser.add_subparsers(dest="command")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
