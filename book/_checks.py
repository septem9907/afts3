"""Tiny answer checkers used by the exercise cells in the book.

Exercise cells assign ``None`` to an answer variable. A check that receives
``None`` prints a friendly "not attempted yet" note and returns, so an unsolved
notebook still runs from top to bottom.
"""

from __future__ import annotations

import numpy as np


def check_close(actual, expected, name: str, rtol: float = 1e-6) -> None:
    """Check that ``actual`` is numerically close to ``expected``."""
    if actual is None:
        print(f"⏳ {name} not attempted yet")
        return
    ok = np.allclose(
        np.asarray(actual, dtype=float),
        np.asarray(expected, dtype=float),
        rtol=rtol,
        atol=1e-12,
        equal_nan=True,
    )
    if not ok:
        raise AssertionError(
            f"{name} is not right yet: you got {actual}, expected {expected}. "
            "Re-read the formula above and check each term."
        )
    print(f"✅ {name} correct")


def check_true(condition: bool | None, name: str, hint: str) -> None:
    """Check that ``condition`` is true; show ``hint`` if it is not."""
    if condition is None:
        print(f"⏳ {name} not attempted yet")
        return
    if not condition:
        raise AssertionError(f"{name} is not right yet. Hint: {hint}")
    print(f"✅ {name} correct")
