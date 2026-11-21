"""Golden-master regression tests: recipes 1-11 reproduce the original scripts."""

import numpy as np
import pytest

from afts3.chapters import run_recipe
from tests.golden import assert_matches_golden, load_golden

RECIPES_MATCHING_ORIGINAL = ["1", "2", "3", "4", "5", "6", "7", "8", "9"]
# BUG-004: the originals pass the carry span as ``com``; the goldens for 10 and
# 11 are produced with only that keyword fixed.
RECIPES_WITH_FIX = {"10": "10@BUG-004", "11": "11@BUG-004"}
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
    # the fix changes results: the unfixed original forecast differs
    assert not np.allclose(
        result.outputs["forecast__gas"].dropna(),
        load_golden(rid).series("forecast__gas").dropna(),
    )


def test_unknown_recipe_id():
    with pytest.raises(KeyError, match="'11'"):
        run_recipe("99")
