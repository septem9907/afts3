"""Golden-master regression tests: chapters 26 and 27 (hourly event simulation).

Recipe ``26`` (fast mean reversion) matches the original with only BUG-028 fixed
(``26@BUG-028``: daily values count as known from the next midnight) and differs
from the original as written. Every golden output matches, trade by trade
(8 721 trades), at the default tolerances.
"""

from functools import cache

import numpy as np
import pytest

from afts3.chapters import ChapterResult, recipe_ids, run_recipe
from tests.golden import assert_matches_golden, load_golden

SKIP = {"quant_ratio_lower"}  # BUG-001: the original reports the upper ratio


@cache
def _run(rid: str) -> ChapterResult:
    return run_recipe(rid)


@pytest.mark.regression
def test_recipe_26_matches_fixed_original():
    # BUG-028 (daily rows used on their own date), BUG-030 and BUG-031 have no
    # effect on the trades of sp500 beyond BUG-028
    result = _run("26")
    assert_matches_golden(result, load_golden("26@BUG-028"), skip_stats=SKIP)
    assert len(result.outputs["trade_qty__sp500"]) == 8721


@pytest.mark.regression
def test_recipe_26_differs_from_original_as_written():
    result = _run("26")
    original = load_golden("26")
    as_written = original.series("equilibrium__sp500")
    ported = result.outputs["equilibrium__sp500"].reindex(as_written.index)
    both = ported.notna() & as_written.notna()
    assert not np.allclose(ported[both], as_written[both])
    assert len(result.outputs["trade_qty__sp500"]) != len(
        original.series("trade_qty__sp500")
    )


@pytest.mark.regression
def test_recipe_ids_include_26():
    assert "26" in recipe_ids()
