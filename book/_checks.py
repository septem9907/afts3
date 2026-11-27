"""Tiny answer checkers used by the exercise cells in the book.

Exercise cells assign ``None`` to an answer variable. A check that receives
``None`` prints a friendly "not attempted yet" note and returns, so an unsolved
notebook still runs from top to bottom.
"""

from __future__ import annotations

import numpy as np


def check_close(actual, expected, name: str, rtol: float = 1e-6) -> None:
    """Check that ``actual`` is close to ``expected``."""
    if actual is None:
        print(f"⏳ {name} not attempted yet")
        return
    got = np.asarray(actual, dtype=float)
    want = np.asarray(expected, dtype=float)
    if got.shape != want.shape:
        raise AssertionError(
            f"{name} is not right yet: it has shape {got.shape}, which is not the "
            "shape the answer needs. Re-read the exercise."
        )
    close = np.isclose(got, want, rtol=rtol, atol=1e-12, equal_nan=True)
    if close.all():
        print(f"✅ {name} correct")
        return
    # Never reveal the expected value: say what was entered and which way it is off.
    if got.size == 1:
        got, want = got.reshape(()), want.reshape(())
        side = "too high" if float(got) > float(want) else "too low"
        if np.isnan(got) or np.isnan(want):
            side = "not a number where a number is needed"
        raise AssertionError(
            f"{name} is not right yet: you got {float(got)}, which is {side}. "
            "Re-read the formula above and check each term."
        )
    bad = ~close
    with np.errstate(invalid="ignore", divide="ignore"):
        rel = np.abs(got - want) / np.abs(want)
    worst = np.nanmax(rel[bad]) if np.isfinite(rel[bad]).any() else float("nan")
    raise AssertionError(
        f"{name} is not right yet: {int(bad.sum())} of {got.size} values differ "
        f"(largest relative difference {worst:.3g}). "
        "Re-read the formula above and check each term."
    )


def check_true(condition: bool | None, name: str, hint: str) -> None:
    """Check that ``condition`` is true; show ``hint`` if it is not."""
    if condition is None:
        print(f"⏳ {name} not attempted yet")
        return
    if not condition:
        raise AssertionError(f"{name} is not right yet. Hint: {hint}")
    print(f"✅ {name} correct")
