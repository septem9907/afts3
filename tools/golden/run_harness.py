"""Run original-script harnesses and write fixtures.

Pandas-only; run under the legacy env (pandas 2) with a worktree of the tag
`originals` as `--source`. Not importable from `afts3`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("recipes", nargs="+")
    args = parser.parse_args(argv)

    os.environ["MPLBACKEND"] = "Agg"
    import matplotlib
    import pandas as pd

    matplotlib.use = lambda *a, **k: None  # originals call matplotlib.use("TkAgg")

    out_dir = args.out.resolve()
    source = args.source.resolve()
    sys.path.insert(0, str(HERE))
    from fixture_io import write_fixture
    from harnesses import HARNESSES, WORKAROUNDS

    main_sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=source, capture_output=True, text=True
    ).stdout.strip()
    os.chdir(source)
    sys.path.insert(0, str(source))

    for recipe in args.recipes:
        outputs, stats = HARNESSES[recipe]()
        workarounds = WORKAROUNDS.get(recipe, [])
        meta = {
            "pandas_version": pd.__version__,
            "main_sha": main_sha,
            "generated": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "workarounds": workarounds,
        }
        write_fixture(out_dir, recipe, outputs, stats, meta)
        print(f"recipe {recipe}: {len(outputs)} outputs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
