from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
LEGACY_DIR = REPO_ROOT / "legacy" / "afts_original"


@pytest.fixture
def legacy_dir() -> Path:
    """Directory holding the read-only copy of the original scripts."""
    return LEGACY_DIR
