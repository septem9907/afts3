"""The pysystemtrade pin, the sibling-checkout locator and the skip rule."""

import re
from pathlib import Path

from afts3.integrations.pysystemtrade import PINNED_COMMIT, pst_root
from tests.conftest import REPO_ROOT, pst_skip_reason


def test_pinned_commit_is_full_sha():
    assert re.fullmatch("[0-9a-f]{40}", PINNED_COMMIT)


def test_pst_root_from_env(tmp_path):
    assert pst_root({"AFTS3_PST_ROOT": str(tmp_path)}) == tmp_path.resolve()


def test_pst_root_expands_user_and_resolves(tmp_path):
    root = pst_root({"AFTS3_PST_ROOT": "~/some/../pysystemtrade"})
    assert root == (Path.home() / "pysystemtrade").resolve()


def test_pst_root_default_is_sibling():
    assert pst_root({}) == (REPO_ROOT.parent / "pysystemtrade").resolve()


def test_pst_skip_reason():
    reason = pst_skip_reason({})
    assert reason is not None and "AFTS3_PST_ROOT" in reason
    assert pst_skip_reason({"AFTS3_PST_ROOT": "../pysystemtrade"}) is None
