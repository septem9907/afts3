"""Golden-master regression tests: chapters 28-30 (relative-value synthetics).

Recipes ``28`` (``US10_US5``), ``29`` (``US5_US2_US10``), ``30`` (``VIX123``) and
``30-spread`` (``VIX12``) match the original with
only BUG-004 fixed (``28@BUG-004``, ``29@BUG-004``, ``30@BUG-004``; the spread also
BUG-032: ``30-spread@BUG-004+BUG-032``) at the default tolerances and differ from the
original as written, whose carry smoothing is about twice as slow.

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

from afts3.analytics.stats import quant_ratio_upper
from afts3.backtest.engine import prepare_inputs
from afts3.chapters import CONFIG_DIR, ChapterResult, recipe_ids, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from tests.golden import assert_matches_golden, load_golden

SKIP = {"quant_ratio_lower"}  # BUG-001: the original reports the upper ratio
CODES = {
    "28": "US10_US5",
    "29": "US5_US2_US10",
    "30": "VIX123",
    "30-spread": "VIX12",
}
# NOTE-029: the quantile ratio drops exact zeros. On flat days the original and the port
# both leave floating-point dust (|return| < 1e-14) on different days, so the two
# ratios count different days: VIX123 3.4908 against 3.4648, VIX12 2.1113 against
# 2.1034. Every return series matches; `test_quant_ratio_matches_golden_without_dust`
# pins the skipped values with the dust set to zero on both sides.
DUST = 1e-12
SKIP_PER_RECIPE: dict[str, set[tuple[str, str]]] = {
    "30": {("VIX123", "quant_ratio_upper"), ("aggregate", "quant_ratio_upper")},
    "30-spread": {("VIX12", "quant_ratio_upper"), ("aggregate", "quant_ratio_upper")},
}
# the fixed original per recipe: chapter 30's spread also needs the BUG-032 fix
FIXED = {
    "28": "28@BUG-004",
    "29": "29@BUG-004",
    "30": "30@BUG-004",
    "30-spread": "30-spread@BUG-004+BUG-032",
}


@cache
def _run(rid: str) -> ChapterResult:
    return run_recipe(rid)


@pytest.mark.regression
@pytest.mark.parametrize("rid", ["28", "29", "30", "30-spread"])
def test_recipe_matches_fixed_original(rid):
    code, golden, result = CODES[rid], load_golden(FIXED[rid]), _run(rid)
    outputs = dict(result.outputs)
    for name in ("average_position", "position", "perc_return", "buffered_position"):
        key = f"{name}__{code}"
        extra = outputs[key].index.difference(golden.series(key).index)
        assert extra.empty, f"{key}: dates outside the golden index, e.g. {extra[:3]}"
        outputs[key] = outputs[key].reindex(golden.series(key).index)
    assert_matches_golden(
        ChapterResult(outputs, result.stats, result.backtest),
        golden,
        skip_stats=SKIP | SKIP_PER_RECIPE.get(rid, set()),
        unpriced_rows_ok={
            f"buffered_position__{code}": result.outputs[f"adjusted__{code}"].index
        },
    )


@pytest.mark.regression
@pytest.mark.parametrize("rid", ["30", "30-spread"])
def test_quant_ratio_matches_golden_without_dust(rid):
    code, golden, result = CODES[rid], load_golden(FIXED[rid]), _run(rid)
    for group in (code, "aggregate"):
        name = "perc_return_agg" if group == "aggregate" else f"perc_return__{code}"
        expected = golden.series(name).dropna()
        port = result.outputs[name].reindex(expected.index)
        clean = expected.where(expected.abs() > DUST, 0.0)
        assert quant_ratio_upper(port.where(port.abs() > DUST, 0.0)) == pytest.approx(
            quant_ratio_upper(clean), rel=1e-9
        ), name
        # the reported statistic is the one of the series with its dust
        assert result.stats[group]["quant_ratio_upper"] == pytest.approx(
            quant_ratio_upper(port), rel=1e-9
        ), group


@pytest.mark.regression
@pytest.mark.parametrize("rid", ["28", "29", "30", "30-spread"])
def test_recipe_differs_from_original(rid):
    name = f"forecast__{CODES[rid]}"
    original = load_golden(rid).series(name)
    ported = _run(rid).outputs[name].reindex(original.index)
    both = ported.notna() & original.notna()
    assert both.any() and not np.allclose(ported[both], original[both])


def test_recipe_ids_include_28_to_30():
    assert {"28", "29", "30", "30-spread"} <= set(recipe_ids())


@pytest.mark.regression
def test_vix12_realised_vol_near_target():
    """BUG-032: price-difference vol keeps the spread near the 0.10 target.

    The original as written (percentage-return vol on a price at or below zero)
    realises 2.76 a year; the port 0.158.
    """
    realised = _run("30-spread").outputs["perc_return__VIX12"].std() * 16
    # measured: 0.158 with both fixes, 2.76 for the original as written; 0.25 lies
    # well between them and does not pin an unexplained number (BUG-032)
    assert realised < 0.25
    written = load_golden("30-spread").series("perc_return__VIX12").std() * 16
    assert written > 2.0


def test_vix_multiplier_from_catalogue():
    """BUG-008: the multiplier comes from the catalogue, 1000 for every VIX series."""
    inputs = prepare_inputs(
        load_config(CONFIG_DIR / "ch30_calendar_vix.yaml"), ParquetRepository()
    )
    assert inputs["VIX123"].instrument.multiplier == 1000
    assert inputs["VIX123"].instrument.currency == "USD"
