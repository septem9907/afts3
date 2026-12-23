"""Bridge between AFTS3 and the sibling pysystemtrade checkout.

AFTS3 never imports pysystemtrade (it needs pandas 2; AFTS3 needs pandas 3). The two
exchange files only, and pysystemtrade runs in its own environment.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

PINNED_COMMIT: str = "e70f2c886ed9470f1f076f4021ae2bb7d66b7c31"
"""The pysystemtrade commit this bridge was written and tested against."""

_REPO_ROOT = Path(__file__).resolve().parents[4]


def pst_root(env: Mapping[str, str] | None = None) -> Path:
    """Directory of the pysystemtrade checkout; it need not exist.

    ``AFTS3_PST_ROOT`` (``~`` expanded, resolved) if set, else ``pysystemtrade`` next to
    this repository.

    AFTS: new
    """
    env = os.environ if env is None else env
    value = env.get("AFTS3_PST_ROOT")
    if value:
        return Path(value).expanduser().resolve()
    return (_REPO_ROOT.parent / "pysystemtrade").resolve()
