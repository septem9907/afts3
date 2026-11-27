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


def test_check_close_hides_expected(capsys):
    check_close(1.0, 1.0, "x")
    assert "✅ x" in capsys.readouterr().out
    with pytest.raises(AssertionError) as low:
        check_close(1.2345, 7.8901, "x")
    assert "1.2345" in str(low.value) and "too low" in str(low.value)
    assert "7.89" not in str(low.value)
    with pytest.raises(AssertionError) as high:
        check_close(9.8765, 3.2109, "x")
    assert "9.8765" in str(high.value) and "too high" in str(high.value)
    assert "3.21" not in str(high.value)
    # arrays and Series: a non-revealing summary, never the expected values
    import pandas as pd

    with pytest.raises(AssertionError) as arr:
        check_close(pd.Series([1.0, 2.0, 3.0]), pd.Series([1.0, 2.5, 4.75]), "y")
    msg = str(arr.value)
    assert "2 of 3" in msg
    assert "4.75" not in msg and "2.5" not in msg
    with pytest.raises(AssertionError, match="shape"):
        check_close([1.0, 2.0], [1.0, 2.0, 3.0], "z")
    check_close(None, 2.0, "y")
    assert "⏳ y not attempted yet" in capsys.readouterr().out


def test_check_close_array_message_does_not_leak_expected():
    import numpy as np

    got = np.array([1.0, 2.0, 3.5])
    want = np.array([1.0, 2.0, 4.0])
    with pytest.raises(AssertionError) as err:
        check_close(got, want, "v")
    msg = str(err.value)
    assert "1 of 3" in msg
    assert "4.0" not in msg and "0.125" not in msg and "relative" not in msg
    # no number in the message other than the counts, the position and the entered value
    import re

    numbers = {float(x) for x in re.findall(r"\d+\.?\d*", msg)}
    assert numbers <= {1.0, 3.0, 2.0, 3.5}


def test_check_close_nan_and_shapes(capsys):
    import numpy as np
    import pandas as pd

    with pytest.raises(AssertionError) as err:
        check_close(3.0, float("nan"), "n")
    assert "not a number" not in str(err.value) and "differs" in str(err.value)
    with pytest.raises(AssertionError, match="not a number"):
        check_close(float("nan"), 3.0, "n")
    # list vs ndarray, np.float64 vs 0-d, one element vs scalar all pass
    check_close([1.0, 2.0], np.array([1.0, 2.0]), "a")
    check_close(np.float64(2.0), np.array(2.0), "b")
    check_close(pd.Series([2.0]), 2.0, "c")
    check_close(np.array([2.0]), 2.0, "d")
    assert capsys.readouterr().out.count("✅") == 4
    with pytest.raises(AssertionError) as err:
        check_close(pd.Series([1.0, 2.0]), 2.0, "e")
    assert "single number" in str(err.value)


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
