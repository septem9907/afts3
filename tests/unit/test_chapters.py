import pytest

from afts3.chapters import ORIGINAL_CODES, RECIPES, recipe_ids, run_recipe
from afts3.config.models import load_config
from tests.conftest import LEGACY_DIR


def test_recipe_ids_natural_order():
    ids = recipe_ids()
    assert ids.index("4") < ids.index("4-handcrafting") < ids.index("4-selection")
    assert ids.index("4-selection") < ids.index("5")
    assert ids.index("25") + 1 == ids.index("25-costs-buffering")
    assert ids.index("25-costs-buffering") + 1 == ids.index("26")
    assert ids.index("30") + 1 == ids.index("30-spread")
    assert ids[-3:] == ["30-spread", "correlation", "tactic4"]
    assert ids[0] == "1" and len(ids) == 36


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
