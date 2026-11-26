import pytest

from afts3.chapters import ORIGINAL_CODES, RECIPES, recipe_ids, run_recipe
from afts3.config.models import load_config
from tests.conftest import LEGACY_DIR


def test_recipe_ids_numeric_then_named():
    ids = recipe_ids()
    numeric = [str(i) for i in range(1, 31)]
    assert ids[: len(numeric)] == numeric
    assert set(ids[len(numeric) :]) == {
        "25-costs-buffering",
        "30-spread",
        "4-handcrafting",
        "4-selection",
        "correlation",
        "tactic4",
    }


@pytest.mark.parametrize("rid", recipe_ids())
def test_recipe_definition(rid):
    recipe = RECIPES[rid]
    assert (recipe.config is None) != (recipe.runner is None)
    for name in recipe.original_files:
        assert (LEGACY_DIR / name).is_file()
    if recipe.config is not None:
        assert load_config(recipe.config).afts_chapter == recipe.afts_chapter


def test_unknown_recipe_lists_ids():
    with pytest.raises(KeyError, match="'1', '2'"):
        run_recipe("99")


def test_config_recipe_output_names():
    result = run_recipe("8")
    assert result.backtest is not None
    codes = [ORIGINAL_CODES[c] for c in result.backtest.config.instruments]
    for code in codes:
        for prefix in (
            "vol", "average_position", "position", "buffered_position",
            "forecast", "perc_return",
        ):  # fmt: skip
            assert f"{prefix}__{code}" in result.outputs
    assert "perc_return_agg" in result.outputs
    assert set(result.stats) == {*codes, "aggregate"}
