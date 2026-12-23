"""Compare pysystemtrade's installed packages with the recorded, tested ones.

``tools/pst/environment-tested.txt`` is the output of ``uv pip freeze`` in the sibling
environment in which the bridge tests passed. pysystemtrade has no lock file, so a
reinstall can change a package under the same pin. A difference is worth a warning and
never a refusal: it may be harmless.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from afts3.integrations.pysystemtrade.runner import TOOLS_PST

TESTED_ENVIRONMENT: Path = TOOLS_PST / "environment-tested.txt"
"""The recorded environment, one ``name==version`` a line."""

COMPARED_PACKAGES = ("pandas", "numpy", "pyarrow", "ib_async", "pymongo")
"""The packages whose version can change prices, files or orders."""


def _normalised(name: str) -> str:
    """One spelling per package: pip lists ``ib_async`` as ``ib-async``."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _tested_versions(record: Path) -> dict[str, str]:
    lines = (line.partition("#")[0].strip() for line in record.read_text().splitlines())
    pairs = (line.split("==", 1) for line in lines if "==" in line)
    return {_normalised(name.strip()): version.strip() for name, version in pairs}


def environment_warnings(installed: Mapping[str, str | None]) -> list[str]:
    """One sentence for each package whose version is not the tested one.

    ``installed`` maps the ``COMPARED_PACKAGES`` to versions; ``None``, or no entry,
    is a package that is not installed. An unreadable record gives one sentence
    saying so.

    AFTS: new
    """
    try:
        tested = _tested_versions(TESTED_ENVIRONMENT)
    except (OSError, UnicodeDecodeError) as exc:
        return [f"cannot read the tested environment: {exc}"]
    warnings = []
    for name in COMPARED_PACKAGES:
        version = installed.get(name)
        expected = tested.get(_normalised(name))
        if version == expected:
            continue
        found = "is not installed" if version is None else f"{version} is installed"
        known = "does not list it" if expected is None else f"has {expected}"
        warnings.append(f"{name} {found}; the tested environment {known}")
    return warnings
