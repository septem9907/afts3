import os
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
# make the repo-root `tools` package importable from tests
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
LEGACY_DIR = REPO_ROOT / "legacy" / "afts_original"


@pytest.fixture
def legacy_dir() -> Path:
    """Directory holding the read-only copy of the original scripts."""
    return LEGACY_DIR


@pytest.fixture
def fake_repo():
    from tests.fakes import FakeRepository

    return FakeRepository()


def pst_skip_reason(env: Mapping[str, str]) -> str | None:
    """Why tests marked `pysystemtrade` are skipped, or None when they run.

    AFTS: new
    """
    if not env.get("AFTS3_PST_ROOT"):
        return "needs the sibling pysystemtrade checkout: set AFTS3_PST_ROOT"
    return None


def pytest_collection_modifyitems(config, items):
    reason = pst_skip_reason(os.environ)
    if reason is None:
        return
    skip = pytest.mark.skip(reason=reason)
    for item in items:
        if item.get_closest_marker("pysystemtrade") is not None:
            item.add_marker(skip)
