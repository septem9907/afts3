"""Golden-master regression tests: chapter 25 recipes reproduce the original scripts.

Dynamic optimisation (``25``, ``25-costs-buffering``) matches the original exactly:
every golden output (positions are whole contracts, so ``atol`` can stay default)
and statistics group, including the unrounded comparison run. Task 5 extends
``RECIPES_MATCHING_ORIGINAL`` / adds the tactic 4 tests.
"""

from functools import cache

import pytest

from afts3.analytics.stats import quant_ratio_upper
from afts3.chapters import ChapterResult, recipe_ids, run_recipe
from tests.golden import assert_matches_golden, load_golden

RECIPES_MATCHING_ORIGINAL = ["25", "25-costs-buffering"]
SKIP = {"quant_ratio_lower"}  # BUG-001: the original reports the upper ratio
# NOTE-019: the quantile ratio drops exact zeros. The original's dust positions (about
# 1e-14 contracts) give returns of ~1e-19 on flat days, which are not exact zeros, so
# the golden ratio counts those days (aggregate: 33 more days) where the port has exact
# zeros: 2.0057 against 1.9862. Exactly these three statistics differ (eurostx, us10
# and `unrounded` match and stay compared; recipe 25 is unaffected). Every return
# series matches (atol 1e-12); `test_quant_ratio_matches_golden_without_rounding_dust`
# pins the skipped values.
SKIP_PER_RECIPE: dict[str, set[tuple[str, str]]] = {
    "25-costs-buffering": {
        ("aggregate", "quant_ratio_upper"),
        ("sp500", "quant_ratio_upper"),
        ("us2", "quant_ratio_upper"),
    }
}
DUST = 1e-15
INSTRUMENTS = ["eurostx", "sp500", "us10", "us2"]


@cache
def _run(rid: str) -> ChapterResult:
    return run_recipe(rid)


def _return_series_name(group: str) -> str:
    return {
        "aggregate": "perc_return_agg",
        "unrounded": "perc_return_unrounded_agg",
    }.get(group, f"perc_return__{group}")


@pytest.mark.regression
@pytest.mark.parametrize("rid", RECIPES_MATCHING_ORIGINAL)
def test_recipe_matches_original(rid):
    # BUG-013 (chapter 25 part): the original's asset order comes from
    # `list(set(...))`; the port uses config order. Seeds 0 and 1 give identical
    # positions, so the goldens match.
    assert_matches_golden(
        _run(rid),
        load_golden(rid),
        skip_stats=SKIP | SKIP_PER_RECIPE.get(rid, set()),
    )


@pytest.mark.regression
@pytest.mark.parametrize("rid", RECIPES_MATCHING_ORIGINAL)
def test_quant_ratio_matches_golden_without_rounding_dust(rid):
    # NOTE-019: with the golden's dust set to zero, the ratio of every return series
    # (aggregate, unrounded aggregate, each instrument) equals the port's ...
    golden, result = load_golden(rid), _run(rid)
    groups = ["aggregate", "unrounded", *INSTRUMENTS]
    for group in groups:
        name = _return_series_name(group)
        expected = golden.series(name)
        clean = expected.where(expected.abs() > DUST, 0.0)
        port = result.outputs[name].reindex(expected.index)
        assert quant_ratio_upper(port) == pytest.approx(
            quant_ratio_upper(clean), rel=1e-9
        ), name
    # ... and so does the reported statistic of every skipped group
    for group, stat in SKIP_PER_RECIPE.get(rid, set()):
        expected = golden.series(_return_series_name(group))
        clean = expected.where(expected.abs() > DUST, 0.0)
        assert result.stats[group][stat] == pytest.approx(
            quant_ratio_upper(clean), rel=1e-9
        ), (group, stat)


def _contracts_traded(rid: str) -> float:
    outputs = _run(rid).outputs
    return sum(
        float(series.diff().abs().sum())
        for name, series in outputs.items()
        if name.startswith("optimised_position__")
    )


@pytest.mark.regression
def test_costs_and_buffering_trade_less():
    assert _contracts_traded("25-costs-buffering") < _contracts_traded("25")


@pytest.mark.regression
def test_recipe_ids_include_m4():
    ids = recipe_ids()
    assert "25" in ids and "25-costs-buffering" in ids
