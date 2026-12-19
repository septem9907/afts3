"""Check AFTS3 targets files with pysystemtrade's own file and strategy checks.

The hook also checks each price, the capital and the config hash against its own data;
this driver does not cover those.

Usage: validate_targets.py --file F --instruments A,B --dates JSON

``--dates`` is a JSON object of instrument code to ``YYYY-MM-DD``, standing in for
pysystemtrade's latest daily adjusted-price date of each instrument. Reads the file
with ``afts3_bridge.targets.read_targets_file``, checks it with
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
    """The bridge's verdict on one file, as the line the driver prints.

    AFTS: new
    """
    try:
        doc = read_targets_file(path)
        validate_targets_for_strategy(doc, instruments, dates)
    except AFTS3TargetsError as refusal:
        return {"ok": False, "problem": str(refusal)}
    return {"ok": True, "problem": None}


def main() -> None:
    """Parse the arguments, check the file and print the verdict.

    AFTS: new
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", required=True)
    parser.add_argument("--instruments", required=True)
    parser.add_argument("--dates", required=True)
    args = parser.parse_args()
    instruments = [code for code in args.instruments.split(",") if code]
    dates = {
        code: datetime.date.fromisoformat(day)
        for code, day in json.loads(args.dates).items()
    }
    print(json.dumps(check(args.file, instruments, dates)))


if __name__ == "__main__":
    main()
