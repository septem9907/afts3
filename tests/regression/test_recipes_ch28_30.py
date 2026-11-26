"""Golden-master regression tests: chapters 28-30 (relative-value synthetics).

Recipes ``28`` (``US10_US5``) and ``29`` (``US5_US2_US10``) match the original with
only BUG-004 fixed (``28@BUG-004``, ``29@BUG-004``) at the default tolerances and
differ from the original as written (``28``, ``29``), whose carry smoothing is
about twice as slow.

The original sizes positions with the base component's FX series, so its golden
``average_position``, ``position``, ``perc_return`` and ``buffered_position`` live
on the base's price calendar (NOTE-028), longer than the synthetic's. The port keeps
every output on the synthetic's own dates. The test reindexes the first three onto
the golden's index (NaN on the base-only dates, where the golden is NaN too) and
the buffered position likewise, and skips only its rows on dates without a
synthetic price: the original buffers over the union of dates, holding 0 before the
first price and its last value afterwards (NOTE-011). A NaN on a priced date fails.
"""

from functools import cache

import numpy as np
import pytest

from afts3.chapters import ChapterResult, recipe_ids, run_recipe
from tests.golden import assert_matches_golden, load_golden

SKIP = {"quant_ratio_lower"}  # BUG-001: the original reports the upper ratio
CODES = {"28": "US10_US5", "29": "US5_US2_US10"}


@cache
def _run(rid: str) -> ChapterResult:
    return run_recipe(rid)


@pytest.mark.regression
@pytest.mark.parametrize("rid", ["28", "29"])
def test_recipe_matches_fixed_original(rid):
    code, golden, result = CODES[rid], load_golden(f"{rid}@BUG-004"), _run(rid)
    outputs = dict(result.outputs)
    for name in ("average_position", "position", "perc_return", "buffered_position"):
        key = f"{name}__{code}"
        extra = outputs[key].index.difference(golden.series(key).index)
        assert extra.empty, f"{key}: dates outside the golden index, e.g. {extra[:3]}"
        outputs[key] = outputs[key].reindex(golden.series(key).index)
    assert_matches_golden(
        ChapterResult(outputs, result.stats, result.backtest),
        golden,
        skip_stats=SKIP,
        unpriced_rows_ok={
            f"buffered_position__{code}": result.outputs[f"adjusted__{code}"].index
        },
    )


@pytest.mark.regression
@pytest.mark.parametrize("rid", ["28", "29"])
def test_recipe_differs_from_original(rid):
    name = f"forecast__{CODES[rid]}"
    original = load_golden(rid).series(name)
    ported = _run(rid).outputs[name].reindex(original.index)
    both = ported.notna() & original.notna()
    assert both.any() and not np.allclose(ported[both], original[both])


def test_recipe_ids_include_28_29():
    assert {"28", "29"} <= set(recipe_ids())
