import sys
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
