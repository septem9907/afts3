"""Golden-master regression tests: recipes 12-24 reproduce the original scripts.

Later tasks extend the two dicts: ``RECIPES_MATCHING_ORIGINAL`` (the port equals
the original) and ``RECIPES_WITH_FIX`` (recipe id -> golden variant with only the
listed bug fixes applied).
"""

import pytest

from afts3.chapters import run_recipe
from tests.golden import assert_matches_golden, load_golden

RECIPES_MATCHING_ORIGINAL = ["12", "14"]
RECIPES_WITH_FIX: dict[str, str] = {}
SKIP = {"quant_ratio_lower"}  # BUG-001: the original reports the upper ratio


@pytest.mark.regression
@pytest.mark.parametrize("rid", RECIPES_MATCHING_ORIGINAL)
def test_recipe_matches_original(rid):
    assert_matches_golden(run_recipe(rid), load_golden(rid), skip_stats=SKIP)


@pytest.mark.regression
def test_recipe_matches_fixed_original():
    for rid, fixed in RECIPES_WITH_FIX.items():
        assert_matches_golden(run_recipe(rid), load_golden(fixed), skip_stats=SKIP)
