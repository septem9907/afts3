"""Golden-master regression tests: recipes 12-24 reproduce the original scripts.

Later tasks extend the two dicts: ``RECIPES_MATCHING_ORIGINAL`` (the port equals
the original) and ``RECIPES_WITH_FIX`` (recipe id -> golden variant with only the
listed bug fixes applied).
"""

import numpy as np
import pandas as pd
import pytest

from afts3.backtest.engine import prepare_inputs
from afts3.chapters import ORIGINAL_CODES, RECIPES, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from tests.golden import assert_matches_golden, load_golden

RECIPES_MATCHING_ORIGINAL = ["12", "14", "17", "18", "19", "21"]
# BUG-017 (rule scalar applied once, inside the rule; recipes 22, 23 and 24; recipe 21's
# breakout is unaffected), BUG-004 (carry span; recipe 20 keeps BUG-018 open, so only
# BUG-004 differs), BUG-016 (regime measured on vol, not forecast), BUG-005 and
# BUG-020 (allocation smoothing span and same-day weight), BUG-019 (value span)
RECIPES_WITH_FIX: dict[str, str] = {
    "13": "13@BUG-004+BUG-016",
    "15": "15@BUG-004",
    "16": "16@BUG-004+BUG-005+BUG-020",
    "20": "20@BUG-004",
    "22": "22@BUG-017+BUG-019",
    "23": "23@BUG-017",
    "24": "24@BUG-017",
}
# the output whose difference from the unfixed original proves the fix matters
FIX_OUTPUT = {
    "13": "forecast__gas",
    "15": "capped_carry",
    "16": "perc_return_allocated",
    "20": "forecast__us10",
    "22": "forecast__us10",
    "23": "forecast__us10",
    "24": "forecast__us10",
}
# Recipe 24: pandas 2 (the goldens) and pandas 3 (the port) compute `rolling().skew()`
# with different accumulation, so a handful of forecasts differ at ~1e-9 relative
# (the port is within 5e-13 of scipy's skew). Verified on the skew window values.
RTOL = {"24": 1e-7}
SKIP = {"quant_ratio_lower"}  # BUG-001: the original reports the upper ratio


# NOTE-011: the original buffers over the union of the class price's and the average
# position's dates, so it holds a buffered position on dates without a price (0 before
# the first price); the port buffers over each instrument's own price dates (NaN).
UNION_BUFFERING = {"18", "19"}


def _unpriced_rows_ok(rid: str) -> dict[str, pd.Index]:
    """Buffered-position output -> the instrument's price index (NOTE-011)."""
    if rid not in UNION_BUFFERING:
        return {}
    config = load_config(RECIPES[rid].config)
    inputs = prepare_inputs(config, ParquetRepository())
    return {
        f"buffered_position__{ORIGINAL_CODES[code]}": item.adjusted.index
        for code, item in inputs.items()
    }


@pytest.mark.regression
@pytest.mark.parametrize("rid", RECIPES_MATCHING_ORIGINAL)
def test_recipe_matches_original(rid):
    assert_matches_golden(
        run_recipe(rid),
        load_golden(rid),
        skip_stats=SKIP,
        unpriced_rows_ok=_unpriced_rows_ok(rid),
    )


@pytest.mark.regression
@pytest.mark.parametrize("rid,fixed", RECIPES_WITH_FIX.items())
def test_recipe_matches_fixed_original(rid, fixed):
    result = run_recipe(rid)
    assert_matches_golden(
        result, load_golden(fixed), skip_stats=SKIP, rtol=RTOL.get(rid, 1e-9)
    )
    # the fixes change results: the unfixed original output differs (aligned on
    # its dates, since a lagged output has one more leading NaN)
    original = load_golden(rid).series(FIX_OUTPUT[rid])
    ported = result.outputs[FIX_OUTPUT[rid]].reindex(original.index)
    # compare only where both exist, so a change of NaN pattern alone cannot pass
    both = ported.notna() & original.notna()
    assert not np.allclose(ported[both], original[both])
