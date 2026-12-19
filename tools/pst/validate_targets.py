"""Check AFTS3 targets files with pysystemtrade's own checker, as the hook does.

Usage: validate_targets.py --file F [--file G ...] --instruments A,B --dates JSON

``--dates`` is a JSON object of instrument code to ``YYYY-MM-DD``, standing in for
pysystemtrade's latest daily adjusted-price date of each instrument. For each file,
in order, reads it with ``afts3_bridge.targets.read_targets_file`` and checks it with
``validate_targets_for_strategy`` and prints one JSON line
``{"ok": bool, "problem": str | null}``. A refusal (``AFTS3TargetsError``) is
``ok: false`` with its message; any other exception is not a refusal and ends the
process with a traceback, so a broken driver cannot pass as a rejection.

Runs in the pysystemtrade environment; imports nothing from afts3.
"""

from __future__ import annotations

import argparse
import datetime
import json

from afts3_bridge.targets import (
    AFTS3TargetsError,
    read_targets_file,
    validate_targets_for_strategy,
)


def check(path: str, instruments: list[str], dates: dict[str, datetime.date]) -> dict:
    """The bridge's verdict on one file, as the line the driver prints."""
    try:
        doc = read_targets_file(path)
        validate_targets_for_strategy(doc, instruments, dates)
    except AFTS3TargetsError as refusal:
        return {"ok": False, "problem": str(refusal)}
    return {"ok": True, "problem": None}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", action="append", required=True)
    parser.add_argument("--instruments", required=True)
    parser.add_argument("--dates", required=True)
    args = parser.parse_args()
    instruments = [code for code in args.instruments.split(",") if code]
    dates = {
        code: datetime.date.fromisoformat(day)
        for code, day in json.loads(args.dates).items()
    }
    for path in args.file:
        print(json.dumps(check(path, instruments, dates)))


if __name__ == "__main__":
    main()
