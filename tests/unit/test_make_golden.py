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


def test_legacy_env_sets_hash_seed(monkeypatch, tmp_path):
    seen = {}

    def fake_run(cmd, **kwargs):
        seen["env"] = kwargs.get("env")

        class Result:
            returncode = 0
            stderr = stdout = ""

        return Result()

    monkeypatch.setattr(make_golden.subprocess, "run", fake_run)
    make_golden.run_in_legacy_env(tmp_path, ["4-selection"], tmp_path)
    assert seen["env"] is not None
    assert seen["env"]["PYTHONHASHSEED"] == "0"


def test_all_recipes_cover_m2_and_variants():
    for rid in [
        "1",
        "11",
        "correlation",
        "4-handcrafting",
        "4-selection",
        "10@BUG-004",
        "11@BUG-004",
        "4-selection@BUG-012",
        "25",
        "25-costs-buffering",
        "tactic4",
        "tactic4@BUG-004",
        "26",
        "26@BUG-028",
        "27",
        "27@BUG-028",
        "27@BUG-028+BUG-029",
        "28",
        "28@BUG-004",
        "29",
        "29@BUG-004",
        "30",
        "30@BUG-004",
        "30-spread",
        "30-spread@BUG-004+BUG-032",
    ]:
        assert rid in make_golden.ALL_RECIPES


def test_missing_main_branch_fails_before_any_worktree(monkeypatch, tmp_path):
    calls = []

    def fake_git(*args: str) -> None:
        calls.append(args)
        if args[0] == "rev-parse":
            raise subprocess.CalledProcessError(128, ["git", *args])

    def runner(worktree: Path, recipes: list[str], out_dir: Path) -> None:
        raise AssertionError("the runner must not be called")

    monkeypatch.setattr(make_golden, "_git", fake_git)
    with pytest.raises(GoldenError, match="no local branch 'main'"):
        make_golden.generate(["1"], out_dir=tmp_path, runner=runner)
    assert calls == [("rev-parse", "--verify", "main")]
