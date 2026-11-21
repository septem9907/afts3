"""Helper for regression tests: load a golden-master fixture by recipe number."""

from pathlib import Path

from tools.golden.fixture_io import GoldenFixture, read_fixture

GOLDEN_ROOT = Path(__file__).resolve().parent / "fixtures" / "golden"


def load_golden(recipe: str) -> GoldenFixture:
    return read_fixture(GOLDEN_ROOT, str(recipe))
