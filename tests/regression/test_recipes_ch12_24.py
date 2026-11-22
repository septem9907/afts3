"""Golden-master regression tests: recipes 12-24 reproduce the original scripts.

Later tasks extend the two dicts: ``RECIPES_MATCHING_ORIGINAL`` (the port equals
the original) and ``RECIPES_WITH_FIX`` (recipe id -> golden variant with only the
listed bug fixes applied).
"""

import numpy as np
import pytest

from afts3.chapters import run_recipe
from tests.golden import assert_matches_golden, load_golden

RECIPES_MATCHING_ORIGINAL = ["12", "14"]
# BUG-004 (carry span) and BUG-016 (regime measured on vol, not forecast)
RECIPES_WITH_FIX: dict[str, str] = {
    "13": "13@BUG-004+BUG-016",
    "15": "15@BUG-004",
}
# the output whose difference from the unfixed original proves the fix matters
FIX_OUTPUT = {"13": "forecast__gas", "15": "capped_carry"}
SKIP = {"quant_ratio_lower"}  # BUG-001: the original reports the upper ratio


@pytest.mark.regression
@pytest.mark.parametrize("rid", RECIPES_MATCHING_ORIGINAL)
def test_recipe_matches_original(rid):
    assert_matches_golden(run_recipe(rid), load_golden(rid), skip_stats=SKIP)


@pytest.mark.regression
@pytest.mark.parametrize("rid,fixed", RECIPES_WITH_FIX.items())
def test_recipe_matches_fixed_original(rid, fixed):
    result = run_recipe(rid)
    assert_matches_golden(result, load_golden(fixed), skip_stats=SKIP)
    # the fixes change results: the unfixed original forecast differs
    assert not np.allclose(
        result.outputs[FIX_OUTPUT[rid]].dropna(),
        load_golden(rid).series(FIX_OUTPUT[rid]).dropna(),
    )
