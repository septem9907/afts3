import subprocess

from tools.make_golden import resolve_originals_ref


def _git(repo_root, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo_root, capture_output=True, text=True, check=True
    ).stdout


def test_legacy_copy_matches_main(legacy_dir):
    repo_root = legacy_dir.parents[1]
    # refs/heads/main, or refs/remotes/origin/main in a fresh clone
    ref = resolve_originals_ref(lambda *args: _git(repo_root, *args))
    names = _git(repo_root, "ls-tree", "--name-only", ref).split()
    originals = sorted(n for n in names if n.endswith(".py"))
    assert len(originals) == 36
    for name in originals:
        main_text = _git(repo_root, "show", f"{ref}:{name}")
        assert (legacy_dir / name).read_text() == main_text
