"""Golden-master regression tests: portfolio-construction recipes."""

import numpy as np
import pytest

from afts3.chapters import run_recipe
from tests.golden import assert_matches_golden, load_golden


@pytest.mark.regression
def test_correlation_matches_original():
    assert_matches_golden(run_recipe("correlation"), load_golden("correlation"))


@pytest.mark.regression
def test_handcrafting_matches_original():
    result, golden = run_recipe("4-handcrafting"), load_golden("4-handcrafting")
    assert_matches_golden(result, golden)
    assert len(result.outputs["splits"]) == 9


@pytest.mark.regression
def test_selection_matches_fixed_original():  # BUG-012 + BUG-013
    result = run_recipe("4-selection")
    assert_matches_golden(result, load_golden("4-selection@BUG-012"))
    original = load_golden("4-selection").frame("steps")["sr"].to_numpy()
    fixed = result.outputs["steps"]["sr"].to_numpy()
    assert len(original) != len(fixed) or not np.allclose(original, fixed)
