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


def table_ids(text: str) -> list[str]:
    """Ids in the first column of the table rows ``| `id` | ...``.

    AFTS: new
    """
    return re.findall(r"^\| `([^`|]+)` \|", text, re.M)


def recipe_table_problems(text: str, ids: list[str]) -> list[str]:
    """Recipe ids missing from, or extra in, the README recipe table.

    AFTS: new
    """
    found = table_ids(text)
    problems = [f"missing: {rid}" for rid in ids if rid not in found]
    problems += [f"extra: {rid}" for rid in dict.fromkeys(found) if rid not in ids]
    problems += [f"duplicate: {rid}" for rid in set(found) if found.count(rid) > 1]
    return sorted(problems)


def package_map_block(text: str) -> str:
    """The first fenced block under the "Package map" heading.

    AFTS: new
    """
    section = text.split("## Package map", 1)[1]
    block = re.search(r"```\n(.*?)```", section, re.S)
    assert block is not None, "no block under 'Package map'"
    return block.group(1)


def missing_from_package_map(text: str, names: list[str]) -> list[str]:
    """Names that do not start an entry (``name/`` or ``name.py``) of the map block.

    AFTS: new
    """
    entries = {
        m.group(1)
        for m in re.finditer(r"^(\w+)(?:/|\.py)", package_map_block(text), re.M)
    }
    return [n for n in names if n not in entries]


def readme_rule_example() -> str:
    """The first python block under "Adding a forecast rule" in the README.

    AFTS: new
    """
    section = README.read_text().split("## Adding a forecast rule", 1)[1]
    block = re.search(r"```python\n(.*?)```", section, re.S)
    assert block is not None, "no python block under 'Adding a forecast rule'"
    return block.group(1)


def test_readme_lists_every_recipe():
    assert recipe_table_problems(README.read_text(), recipe_ids()) == []


def test_readme_check_detects_missing_recipe():
    ids = recipe_ids()
    rows = [f"| `{rid}` | title | 1 | runner |" for rid in ids if rid != "30-spread"]
    prose = "The `30-spread` recipe is described here.\n"
    text = prose + "\n".join(rows)
    assert recipe_table_problems(text, ids) == ["missing: 30-spread"]
    extra = text + "\n| `99` | x | 1 | runner |"
    assert recipe_table_problems(extra, ids) == ["extra: 99", "missing: 30-spread"]


def test_architecture_names_every_package():
    packages = sorted(
        p.name for p in SRC.iterdir() if p.is_dir() and (p / "__init__.py").exists()
    )
    assert "backtest" in packages and "forecasts" in packages
    names = packages + TOP_LEVEL_MODULES
    assert missing_from_package_map(ARCHITECTURE.read_text(), names) == []


def test_architecture_check_detects_missing_package():
    block = "```\ntrading/   x\ncli.py   y\n```\n"
    text = "prose about portfolio\n\n## Package map\n\n" + block
    assert missing_from_package_map(text, ["trading", "portfolio", "cli"]) == [
        "portfolio"
    ]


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
