"""Tiny answer checkers used by the exercise cells in the book.

Exercise cells assign ``None`` to an answer variable. A check that receives
``None`` prints a friendly "not attempted yet" note and returns, so an unsolved
notebook still runs from top to bottom.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike


def check_close(
    actual: ArrayLike | None, expected: ArrayLike, name: str, rtol: float = 1e-6
) -> None:
    """Check that ``actual`` is close to ``expected``."""
    if actual is None:
        print(f"⏳ {name} not attempted yet")
        return
    got = np.asarray(actual, dtype=float)
    want = np.asarray(expected, dtype=float)
    if want.size == 1 and got.size > 1:
        raise AssertionError(
            f"{name} is not right yet: it has {got.size} values, but the answer is a "
            "single number. Re-read the exercise."
        )
    if got.size == 1 and want.size == 1:
        got, want = got.reshape(()), want.reshape(())
    elif got.shape != want.shape:
        raise AssertionError(
            f"{name} is not right yet: it has shape {got.shape}, which is not the "
            "shape the answer needs. Re-read the exercise."
        )
    close = np.isclose(got, want, rtol=rtol, atol=1e-12, equal_nan=True)
    if close.all():
        print(f"✅ {name} correct")
        return
    # Never reveal the expected value, or anything that would let you solve for it.
    if got.ndim == 0:
        value = float(got)
        if np.isnan(value):
            verdict = "not a number, and a number is needed"
        elif np.isnan(float(want)):
            verdict = "a number that differs from the answer"
        else:
            verdict = "too high" if value > float(want) else "too low"
        raise AssertionError(
            f"{name} is not right yet: you got {value}, which is {verdict}. "
            "Re-read the formula above and check each term."
        )
    bad = (~close).ravel()
    first = int(np.argmax(bad))
    raise AssertionError(
        f"{name} is not right yet: {int(bad.sum())} of {got.size} values differ; the "
        f"first is at position {first} (you entered {got.ravel()[first]}). "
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
