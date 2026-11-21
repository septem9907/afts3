import pytest

from afts3.chapters import ORIGINAL_CODES, RECIPES, run_recipe
from afts3.config.models import load_config
from tests.conftest import LEGACY_DIR


def test_recipe_ids_one_to_eleven():
    assert sorted(RECIPES, key=int) == [str(i) for i in range(1, 12)]


@pytest.mark.parametrize("rid", sorted(RECIPES, key=int))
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
