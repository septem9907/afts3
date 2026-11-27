"""Public functions in domain packages reference the book (or say they are new)."""

import ast
import re

from tests.conftest import REPO_ROOT
from tests.traceability._ast_utils import public_functions, public_functions_in_source

SRC = REPO_ROOT / "src"
PACKAGES = ("analytics", "risk", "forecasts", "portfolio", "trading", "backtest")
AFTS_LINE = re.compile(r"^\s*AFTS: (new|ch\d+.*)$", re.M)


def test_public_functions_have_afts_reference():
    missing = [
        f"{mod}.{fn.name}"
        for mod, fn in public_functions(SRC, packages=PACKAGES)
        if not AFTS_LINE.search(ast.get_docstring(fn) or "")
    ]
    assert missing == []


def test_docstring_check_detects_missing_reference():
    src = (
        'def ok():\n    """Doc.\n\n    AFTS: ch4 calculate_position\n    """\n'
        'def new_one():\n    """Doc.\n\n    AFTS: new\n    """\n'
        'def bad():\n    """No ref."""\n'
        "def _private():\n    pass\n"
    )
    fns = public_functions_in_source(src)
    bad = [f.name for f in fns if not AFTS_LINE.search(ast.get_docstring(f) or "")]
    assert bad == ["bad"]
