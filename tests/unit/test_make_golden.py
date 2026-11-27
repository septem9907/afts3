import subprocess
from pathlib import Path

import pytest
from tools import make_golden
from tools.make_golden import GoldenError


def test_worktree_removed_on_failure(tmp_path):
    seen = {}

    def failing_runner(worktree: Path, recipes: list[str], out_dir: Path) -> None:
        seen["worktree"] = worktree
        assert (worktree / "chapter1.py").exists()  # it really is a checkout of the tag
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


def _fake_git_with(existing: set[str], calls: list):
    def fake_git(*args: str) -> None:
        calls.append(args)
        if args[0] == "rev-parse":
            ref = args[-1].removesuffix("^{commit}")
            if ref not in existing:
                raise subprocess.CalledProcessError(1, ["git", *args])

    return fake_git


TAG = "refs/tags/originals"


def test_ref_is_the_originals_tag():
    calls = []
    fake = _fake_git_with({TAG, "refs/heads/main"}, calls)
    assert make_golden.resolve_originals_ref(fake) == TAG
    assert [c[-1] for c in calls] == [f"{TAG}^{{commit}}"]


def test_ref_ignores_a_branch_named_originals():
    # only a branch exists: the lookup is by the full tag ref, so it is not found
    fake = _fake_git_with({"refs/heads/originals", "refs/remotes/origin/originals"}, [])
    with pytest.raises(GoldenError, match="refs/tags/originals"):
        make_golden.resolve_originals_ref(fake)


def test_ref_does_not_fall_back_to_main():
    # after develop is merged, main no longer holds the originals
    fake = _fake_git_with({"refs/heads/main", "refs/remotes/origin/main"}, [])
    with pytest.raises(GoldenError, match="git fetch --tags"):
        make_golden.resolve_originals_ref(fake)


def test_generate_uses_the_tag_for_the_worktree(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(make_golden, "_git", _fake_git_with({TAG}, calls))
    seen = []
    make_golden.generate(["1"], out_dir=tmp_path, runner=lambda w, r, o: seen.append(r))
    add = [c for c in calls if c[:2] == ("worktree", "add")]
    assert len(add) == 1 and add[0][-1] == TAG
    assert seen == [["1"]]


def test_missing_tag_fails_before_any_worktree(monkeypatch, tmp_path):
    calls = []

    def runner(worktree: Path, recipes: list[str], out_dir: Path) -> None:
        raise AssertionError("the runner must not be called")

    monkeypatch.setattr(make_golden, "_git", _fake_git_with(set(), calls))
    with pytest.raises(GoldenError) as info:
        make_golden.generate(["1"], out_dir=tmp_path, runner=runner)
    message = str(info.value)
    assert "originals" in message and "git fetch --tags" in message
    assert "git tag -a originals 318bcab" in message
    assert not [c for c in calls if c[0] == "worktree"]


def test_git_missing_gives_a_clear_error(monkeypatch, tmp_path):
    def no_git(*args: str) -> None:
        raise FileNotFoundError("git")

    def runner(worktree: Path, recipes: list[str], out_dir: Path) -> None:
        raise AssertionError("the runner must not be called")

    monkeypatch.setattr(make_golden, "_git", no_git)
    with pytest.raises(GoldenError, match="git is not installed"):
        make_golden.generate(["1"], out_dir=tmp_path, runner=runner)
