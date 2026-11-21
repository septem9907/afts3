"""Hygiene checks for the book: notebook pairing, no committed outputs, checks."""

import json
import sys
from pathlib import Path

import pytest

BOOK = Path(__file__).resolve().parents[2] / "book"
if str(BOOK) not in sys.path:
    sys.path.insert(0, str(BOOK))

from _checks import check_close, check_true  # noqa: E402


def _notebooks():
    return [p for p in BOOK.rglob("*.ipynb") if ".ipynb_checkpoints" not in p.parts]


def test_notebooks_have_no_outputs():
    for nb in _notebooks():
        cells = json.loads(nb.read_text())["cells"]
        assert all(not c.get("outputs") for c in cells if c["cell_type"] == "code"), nb


def test_every_notebook_has_py_pair():
    for nb in _notebooks():
        assert nb.with_suffix(".py").exists(), nb


def test_check_close_messages(capsys):
    check_close(1.0, 1.0, "x")
    assert "✅ x" in capsys.readouterr().out
    with pytest.raises(AssertionError, match="expected 2.0"):
        check_close(1.0, 2.0, "x")
    check_close(None, 2.0, "y")
    assert "⏳ y not attempted yet" in capsys.readouterr().out


def test_check_true_messages(capsys):
    check_true(True, "a", "hint")
    assert "✅ a correct" in capsys.readouterr().out
    with pytest.raises(AssertionError, match="my hint"):
        check_true(False, "a", "my hint")
    check_true(None, "b", "hint")
    assert "⏳ b not attempted yet" in capsys.readouterr().out


def test_show_stats_shapes():
    from _helpers import show_stats

    assert show_stats({"a": 1.0, "b": 2.0}).shape == (1, 2)
    assert show_stats({"r1": {"a": 1.0}, "r2": {"a": 2.0}}).shape == (2, 1)


def test_setup_plotting_keeps_backend():
    import matplotlib

    from _helpers import setup_plotting

    before = matplotlib.get_backend()
    setup_plotting()
    assert matplotlib.get_backend() == before
