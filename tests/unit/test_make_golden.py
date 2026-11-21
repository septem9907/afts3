import subprocess
from pathlib import Path

import pytest
from tools import make_golden
from tools.make_golden import GoldenError


def test_worktree_removed_on_failure(tmp_path):
    seen = {}

    def failing_runner(worktree: Path, recipes: list[str], out_dir: Path) -> None:
        seen["worktree"] = worktree
        assert (worktree / "chapter1.py").exists()  # it really is a checkout of main
        raise RuntimeError("boom")

    with pytest.raises(GoldenError, match="recipe '1'"):
        make_golden.generate(["1"], out_dir=tmp_path, runner=failing_runner)
    assert not seen["worktree"].exists()
    listed = subprocess.run(
        ["git", "worktree", "list"], capture_output=True, text=True
    ).stdout
    assert str(seen["worktree"]) not in listed
