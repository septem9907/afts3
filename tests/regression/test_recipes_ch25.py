"""Golden-master regression tests: chapter 25 recipes reproduce the original scripts.

Dynamic optimisation (``25``, ``25-costs-buffering``) matches the original exactly:
every golden output (positions are whole contracts, so ``atol`` can stay default)
and statistics group, including the unrounded comparison run. Task 5 extends
``RECIPES_MATCHING_ORIGINAL`` / adds the tactic 4 tests.
"""

import pytest

from afts3.analytics.stats import quant_ratio_upper
from afts3.chapters import recipe_ids, run_recipe
from tests.golden import assert_matches_golden, load_golden

RECIPES_MATCHING_ORIGINAL = ["25", "25-costs-buffering"]
SKIP = {"quant_ratio_lower"}  # BUG-001: the original reports the upper ratio
# NOTE-019: the quantile ratio drops exact zeros. The original's dust positions (about
# 1e-14 contracts) give returns of ~1e-19 on flat days, which are not exact zeros, so
# the golden ratio counts those days (aggregate: 33 more days) where the port has exact
# zeros: 2.0057 against 1.9862. Affected: `quant_ratio_upper` of the aggregate, sp500
# and us2 in `25-costs-buffering`; recipe 25 is unaffected. Every return series matches
# (atol 1e-12); `test_quant_ratio_matches_golden_without_rounding_dust` pins the ratios.
SKIP_PER_RECIPE = {"25-costs-buffering": {"quant_ratio_upper"}}
DUST = 1e-15


@pytest.mark.regression
@pytest.mark.parametrize("rid", RECIPES_MATCHING_ORIGINAL)
def test_recipe_matches_original(rid):
    # BUG-013 (chapter 25 part): the original's asset order comes from
    # `list(set(...))`; the port uses config order. Seeds 0 and 1 give identical
    # positions, so the goldens match.
    assert_matches_golden(
        run_recipe(rid),
        load_golden(rid),
        skip_stats=SKIP | SKIP_PER_RECIPE.get(rid, set()),
    )


@pytest.mark.regression
@pytest.mark.parametrize("rid", RECIPES_MATCHING_ORIGINAL)
def test_quant_ratio_matches_golden_without_rounding_dust(rid):
    # NOTE-019: with the golden's dust set to zero, every ratio of the skipped stat
    # (aggregate and per instrument) equals the port's
    golden, result = load_golden(rid), run_recipe(rid)
    names = [n for n in golden.names() if n.startswith("perc_return_agg")] + [
        n
        for n in golden.names()
        if n.startswith("perc_return__") or n.startswith("perc_return_unrounded__")
    ]
    assert "perc_return_agg" in names
    for name in names:
        expected = golden.series(name)
        port = result.outputs[name].reindex(expected.index)
        clean = expected.where(expected.abs() > DUST, 0.0)
        assert quant_ratio_upper(port) == pytest.approx(
            quant_ratio_upper(clean), rel=1e-9
        ), name


def _contracts_traded(rid: str) -> float:
    outputs = run_recipe(rid).outputs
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
