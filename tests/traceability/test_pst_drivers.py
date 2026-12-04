"""The ``tools/pst`` drivers run in pysystemtrade's environment: no ``afts3`` import."""

import ast
from pathlib import Path

from tests.conftest import REPO_ROOT

DRIVERS = sorted((REPO_ROOT / "tools" / "pst").glob("*.py"))


def afts3_imports(source: str) -> list[str]:
    """Module names imported from ``afts3`` by ``source`` (``import`` or ``from``)."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if a.name.split(".")[0] == "afts3"]
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and (node.module or "").split(".")[0] == "afts3":
                found.append(node.module or "")
    return found


def test_there_are_drivers_to_check():
    assert {p.name for p in DRIVERS} >= {"check_env.py", "csv_to_store.py"}


def test_no_pst_driver_imports_afts3():
    offenders = {p.name: afts3_imports(Path(p).read_text()) for p in DRIVERS}
    assert {k: v for k, v in offenders.items() if v} == {}


def test_the_guard_sees_every_form_of_afts3_import():
    for source in (
        "import afts3\n",
        "import afts3.data.parquet as p\n",
        "from afts3 import cli\n",
        "from afts3.data.parquet import ParquetRepository\n",
        "def f():\n    from afts3.config import models\n",
    ):
        assert afts3_imports(source), source
    assert afts3_imports("import pandas\nfrom pathlib import Path\n") == []
