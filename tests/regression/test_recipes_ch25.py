"""Golden-master regression tests: chapter 25 recipes reproduce the original scripts.

Dynamic optimisation (``25``, ``25-costs-buffering``) matches the original exactly:
every golden output (positions are whole contracts, so ``atol`` can stay default)
and statistics group, including the unrounded comparison run. ``tactic4`` matches the
golden with only BUG-004 fixed and differs from the original; its ``portfolio_risk``
output is ours (NOTE-018) and has no golden.
"""

from functools import cache

import numpy as np
import pandas as pd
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


TACTIC4_FIXED = "tactic4@BUG-004"
# the output whose difference from the unfixed original proves the fix matters
TACTIC4_FIX_OUTPUT = "forecast__sp500"


@pytest.mark.regression
def test_tactic4_matches_fixed_original():
    # BUG-004 (ewm span passed as com in the carry smoothing, through chapter 11)
    result = _run("tactic4")
    assert_matches_golden(result, load_golden(TACTIC4_FIXED), skip_stats=SKIP)
    # the fix changes results: the unfixed original output differs
    original = load_golden("tactic4").series(TACTIC4_FIX_OUTPUT)
    ported = result.outputs[TACTIC4_FIX_OUTPUT].reindex(original.index)
    both = ported.notna() & original.notna()
    assert not np.allclose(ported[both], original[both])


@pytest.mark.regression
def test_tactic4_portfolio_risk_is_plausible():
    # NOTE-018: ours, no golden. Covariances start in 2000 (DATA_START), so before
    # that the risk is NaN once a position is held (0.0 while flat); afterwards it
    # is finite and near the 20% target
    result = _run("tactic4")
    risk = result.outputs["portfolio_risk"]
    assert isinstance(risk, pd.Series)
    early = risk[risk.index < "2000-01-02"]
    assert early.isna().sum() > 4000 and (early.dropna() == 0).all()
    later = risk[risk.index >= "2001-01-01"]
    assert later.notna().all() and (later >= 0).all()
    assert 0.1 < later.mean() < 0.3
    extra = result.stats["extra"]
    assert extra["mean_portfolio_risk"] == pytest.approx(risk.mean())
    assert extra["max_portfolio_risk"] == pytest.approx(risk.max())
    assert extra["max_portfolio_risk"] < 1.0


@pytest.mark.regression
def test_recipe_ids_include_tactic4():
    assert "tactic4" in recipe_ids()
