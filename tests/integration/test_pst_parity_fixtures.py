"""The committed parity fixtures equal a fresh run of the tool that generates them.

``tests/parity/test_parity.py`` guards the pysystemtrade config of each fixture; this
regenerates both cases (export, driver in the sibling, ``meta.json``) with
``tools/make_pst_parity.py``'s own functions and compares every file with the
committed one, so a change to the export or to ``tools/pst/run_case.py`` that moves a
stage shows here.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
from tools.make_pst_parity import (
    FIXTURES,
    PARITY_CASES,
    generate,
    same_pysystemtrade_code,
)

from afts3.integrations.pysystemtrade import pst_root

pytestmark = pytest.mark.pysystemtrade

# what a run legitimately changes: when it ran and the AFTS3 tree it ran from
VOLATILE_META = ("created_utc", "afts3_commit", "afts3_dirty")


def _files(folder: Path) -> list[str]:
    return sorted(
        p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()
    )


def _json(path: Path) -> object:
    data = json.loads(path.read_text())
    if path.name == "meta.json" and path.parent.name in PARITY_CASES:
        data = {k: v for k, v in data.items() if k not in VOLATILE_META}
    return data


@pytest.fixture(scope="module")
def regenerated(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("parity_fixtures")
    generate(list(PARITY_CASES), out_dir=out)
    return out


@pytest.mark.parametrize("case", sorted(PARITY_CASES))
def test_committed_fixtures_equal_a_fresh_run(case, regenerated):
    fresh, committed = regenerated / case, FIXTURES / case
    assert _files(fresh) == _files(committed)
    for name in _files(committed):
        old, new = committed / name, fresh / name
        if name.endswith(".parquet"):
            pd.testing.assert_frame_equal(
                pd.read_parquet(new), pd.read_parquet(old), check_exact=True
            )
        else:
            new_json, old_json = _json(new), _json(old)
            if name == "meta.json":  # the pin and an accepted bridge HEAD are one code
                fresh_commit = new_json.pop("pysystemtrade_commit")
                committed_commit = old_json.pop("pysystemtrade_commit")
                assert same_pysystemtrade_code(
                    committed_commit, fresh_commit, pst_root()
                ), f"{case}: fresh run at {fresh_commit}, committed {committed_commit}"
            assert new_json == old_json, f"{case}/{name}"
