import re

import numpy as np
import pandas as pd

from afts3.chapters import recipe_ids
from afts3.forecasts import registry
from afts3.risk.volatility import VolEstimate
from tests.conftest import REPO_ROOT

README = REPO_ROOT / "README.md"
ARCHITECTURE = REPO_ROOT / "docs" / "architecture.md"
SRC = REPO_ROOT / "src" / "afts3"
TOP_LEVEL_MODULES = ["chapters", "cli", "timeseries", "instruments", "constants"]


def missing_recipes(text: str, ids: list[str]) -> list[str]:
    """Recipe ids that do not appear in backticks in ``text``.

    AFTS: new
    """
    return [rid for rid in ids if f"`{rid}`" not in text]


def missing_names(text: str, names: list[str]) -> list[str]:
    """Names that do not appear as a whole word in ``text``.

    AFTS: new
    """
    return [n for n in names if not re.search(rf"\b{re.escape(n)}\b", text)]


def readme_rule_example() -> str:
    """The first python block under "Adding a forecast rule" in the README.

    AFTS: new
    """
    section = README.read_text().split("## Adding a forecast rule", 1)[1]
    block = re.search(r"```python\n(.*?)```", section, re.S)
    assert block is not None, "no python block under 'Adding a forecast rule'"
    return block.group(1)


def test_readme_lists_every_recipe():
    assert missing_recipes(README.read_text(), recipe_ids()) == []


def test_readme_check_detects_missing_recipe():
    ids = recipe_ids()
    text = " ".join(f"`{rid}`" for rid in ids if rid != "30-spread")
    assert missing_recipes(text, ids) == ["30-spread"]
    # an id without backticks does not count
    assert missing_recipes("30-spread tactic4", ["30-spread"]) == ["30-spread"]


def test_architecture_names_every_package():
    packages = sorted(
        p.name for p in SRC.iterdir() if p.is_dir() and (p / "__init__.py").exists()
    )
    assert "backtest" in packages and "forecasts" in packages
    names = packages + TOP_LEVEL_MODULES
    assert missing_names(ARCHITECTURE.read_text(), names) == []


def test_architecture_check_detects_missing_package():
    assert missing_names("trading and risk", ["trading", "portfolio"]) == ["portfolio"]


def test_readme_rule_example_registers():
    before = dict(registry._RULES)
    try:
        exec(compile(readme_rule_example(), "README.md", "exec"), {})
        added = set(registry._RULES) - set(before)
        assert added == {"slow_drift"}
        assert "slow_drift" in registry.rule_names()
        entry = registry.get_rule("slow_drift")
        assert entry.params == ("span", "scalar")
        idx = pd.bdate_range("2020-01-01", periods=400)
        price = pd.Series(np.cumsum(np.linspace(0.1, 0.3, 400)) + 100, index=idx)
        vol = VolEstimate(pd.Series(0.2, index=idx), price, True, True)
        forecast = entry.func(registry.RuleInputs(price, price, vol))
        assert forecast.abs().max() <= 20
        assert forecast.iloc[-1] > 0
    finally:
        registry._RULES.clear()
        registry._RULES.update(before)
    assert dict(registry._RULES) == before
