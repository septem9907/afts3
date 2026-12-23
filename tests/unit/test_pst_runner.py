import json
import re
import subprocess
from pathlib import Path

import pytest

from afts3.cli import main
from afts3.integrations.pysystemtrade import PINNED_COMMIT, runner
from afts3.integrations.pysystemtrade.runner import (
    TOOLS_PST,
    GitError,
    PstError,
    check_pin,
    run_driver,
)

OTHER = "0" * 40


def _git(head):
    def git(root, args):
        if list(args) == ["status", "--porcelain", "-z"]:
            return ""  # a clean checkout
        if list(args)[:2] == ["merge-base", "--is-ancestor"]:
            raise GitError("not an ancestor", 1)  # unrelated to the pin
        assert list(args) == ["rev-parse", "HEAD"]
        return head

    return git


def _root(tmp_path: Path, venv: bool = True) -> Path:
    root = tmp_path / "pst"
    root.mkdir()
    if venv:
        py = root / ".venv" / "bin" / "python"
        py.parent.mkdir(parents=True)
        py.write_text("")
    return root


class _Run:
    def __init__(self, result=None, exc=None):
        self.calls = []
        self.result = result
        self.exc = exc

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), kwargs))
        if self.exc:
            raise self.exc
        return self.result


def _done(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


def test_check_pin_accepts_pinned_commit(tmp_path):
    assert check_pin(_root(tmp_path), _git(PINNED_COMMIT)) == PINNED_COMMIT


def test_runner_refuses_other_commit(tmp_path):
    run = _Run(_done())
    with pytest.raises(PstError) as exc:
        run_driver("x.py", [], root=_root(tmp_path), git=_git(OTHER), run=run)
    assert OTHER in str(exc.value) and PINNED_COMMIT in str(exc.value)
    assert run.calls == []


def test_runner_reports_missing_root(tmp_path):
    with pytest.raises(PstError, match="no pysystemtrade checkout at .*AFTS3_PST_ROOT"):
        run_driver("x.py", [], root=tmp_path / "nope", git=_git(PINNED_COMMIT))


def test_runner_reports_missing_venv(tmp_path):
    root = _root(tmp_path, venv=False)
    with pytest.raises(PstError) as exc:
        run_driver("x.py", [], root=root, git=_git(PINNED_COMMIT), run=_Run(_done()))
    message = str(exc.value)
    assert f"no Python environment at {root / '.venv'}" in message
    assert "`uv venv --python 3.12`" in message
    assert '`uv pip install -e ".[parquet,dev]"`' in message
    assert f"inside {root}" in message


def test_run_driver_command_line(tmp_path):
    root = _root(tmp_path)
    run = _Run(_done(out="hello"))
    out = run_driver("x.py", ["a"], root=root, git=_git(PINNED_COMMIT), run=run)
    assert out == "hello"
    argv, kwargs = run.calls[0]
    assert argv == [root / ".venv" / "bin" / "python", TOOLS_PST / "x.py", "a"]
    assert kwargs["cwd"] == root


def test_run_driver_nonzero_exit_raises_with_stderr_tail(tmp_path):
    err = "\n".join(f"line{i}" for i in range(1, 31))
    run = _Run(_done(code=3, err=err))
    with pytest.raises(PstError) as exc:
        run_driver("x.py", [], root=_root(tmp_path), git=_git(PINNED_COMMIT), run=run)
    msg = str(exc.value)
    assert "x.py" in msg and "3" in msg
    assert "line11\n" in msg and msg.endswith("line30")
    assert "line10\n" not in msg


def test_run_driver_timeout(tmp_path):
    run = _Run(exc=subprocess.TimeoutExpired("x", 5))
    with pytest.raises(PstError, match="timed out"):
        run_driver(
            "x.py",
            [],
            root=_root(tmp_path),
            timeout=5,
            git=_git(PINNED_COMMIT),
            run=run,
        )


def _patch_runner(monkeypatch, tmp_path, head):
    """Point the CLI at a fake checkout whose git and driver run are faked."""
    from afts3.integrations.pysystemtrade import runner

    root = _root(tmp_path)
    info = json.dumps(
        {"python": "3.12.0", "pandas": "2.3.3", "packages": {}, "sysdata": "/s"}
    )
    monkeypatch.setenv("AFTS3_PST_ROOT", str(root))
    monkeypatch.setattr(runner, "run_git", _git(head))
    monkeypatch.setattr(
        runner.subprocess, "run", lambda argv, **kw: _done(out=info), raising=True
    )
    return root


def test_cli_pst_check_ok(tmp_path, monkeypatch, capsys):
    root = _patch_runner(monkeypatch, tmp_path, PINNED_COMMIT)
    assert main(["pst", "check"]) == 0
    out = capsys.readouterr().out
    assert f"root: {root}" in out
    assert f"commit: {PINNED_COMMIT}" in out and "pinned: yes" in out
    assert "python: 3.12.0" in out and "pandas: 2.3.3" in out


def test_cli_pst_check_wrong_commit_exits_2(tmp_path, monkeypatch, capsys):
    _patch_runner(monkeypatch, tmp_path, OTHER)
    assert main(["pst", "check"]) == 2
    assert capsys.readouterr().err.startswith("error: ")


BRIDGE = ["afts3_bridge/a.py", "AFTS3-PATCHES.md"]
DIFF = ["diff", "--name-status", "--no-renames", "-z", PINNED_COMMIT, "HEAD"]


def _name_status(changed) -> str:
    """`git diff --name-status -z` output; a bare path has status M."""
    out = ""
    for item in changed:
        status, path = item if isinstance(item, tuple) else ("M", item)
        out += f"{status}\0{path}\0"
    return out


def _status(*entries: str) -> str:
    """`git status --porcelain -z` output: entries joined and ended by NUL."""
    return "".join(entry + "\0" for entry in entries)


def _fake(head, ancestor_code=0, changed=BRIDGE, status=""):
    def git(root, args):
        args = list(args)
        if args == ["rev-parse", "HEAD"]:
            return head
        if args[:2] == ["merge-base", "--is-ancestor"]:
            assert args[2:] == [PINNED_COMMIT, "HEAD"]
            if ancestor_code:
                raise GitError("git merge-base failed", ancestor_code)
            return ""
        if args == DIFF:  # a rename must list its old path too
            return _name_status(changed)
        if args == ["status", "--porcelain", "-z"]:
            return status
        raise AssertionError(args)

    return git


def test_check_pin_accepts_bridge_descendant(tmp_path):
    assert check_pin(_root(tmp_path), _fake(OTHER)) == OTHER


def test_check_pin_refuses_descendant_touching_upstream_files(tmp_path):
    git = _fake(OTHER, changed=BRIDGE + ["sysdata/x.py"])
    with pytest.raises(PstError) as exc:
        check_pin(_root(tmp_path), git)
    assert OTHER in str(exc.value) and PINNED_COMMIT in str(exc.value)
    message = str(exc.value)
    assert "sysdata/x.py" in message and "afts3_bridge/a.py" not in message


def test_check_pin_refuses_a_commit_that_is_not_a_descendant(tmp_path):
    with pytest.raises(PstError, match=OTHER):
        check_pin(_root(tmp_path), _fake(OTHER, ancestor_code=1))


def test_check_pin_passes_on_other_git_failures(tmp_path):
    with pytest.raises(GitError, match="merge-base failed") as exc:
        check_pin(_root(tmp_path), _fake(OTHER, ancestor_code=128))
    assert exc.value.returncode == 128  # not read as "does not descend"


def test_check_pin_refuses_modified_tracked_py(tmp_path):
    root = _root(tmp_path)
    cases = [
        (" M sysdata/x.py", "sysdata/x.py"),  # leading space kept: unstaged
        ("M  sysdata/x.py", "sysdata/x.py"),
        ("MM afts3_bridge/b.py", "afts3_bridge/b.py"),
        (" M my file.py", "my file.py"),  # -z does not quote
        ("R  new.py", "new.py"),
    ]
    for entry, path in cases:
        extra = ["old.py"] if entry.startswith("R") else []
        git = _fake(OTHER, status=_status(entry, *extra))
        with pytest.raises(PstError) as exc:
            check_pin(root, git)
        assert f": {path}" in str(exc.value) or path in str(exc.value)
        assert OTHER in str(exc.value) and PINNED_COMMIT in str(exc.value)
    with pytest.raises(PstError, match=r"x\.py"):  # also at the pin itself
        check_pin(root, _fake(PINNED_COMMIT, status=_status(" M x.py")))


def test_check_pin_names_both_paths_of_a_renamed_py(tmp_path):
    git = _fake(OTHER, status=_status("R  new.py", "old.py"))
    with pytest.raises(PstError, match=r"new\.py, old\.py"):
        check_pin(_root(tmp_path), git)


def _refused_paths(root, status, head=OTHER):
    """The paths a refusal names, after ``modified: `` and before the final dot."""
    with pytest.raises(PstError) as exc:
        check_pin(root, _fake(head, status=status))
    message = str(exc.value)
    assert head in message and PINNED_COMMIT in message
    return message.split("modified: ", 1)[1].split(". ", 1)[0].split(", ")


def test_check_pin_refuses_modified_tracked_yaml(tmp_path):
    root = _root(tmp_path)
    cases = [
        ((" M sysdata/config/defaults.yaml",), ["sysdata/config/defaults.yaml"]),
        (("M  systems/provided/futures_chapter15/futuresconfig.yaml",),
         ["systems/provided/futures_chapter15/futuresconfig.yaml"]),
        (("MM private_config.yml",), ["private_config.yml"]),
        (("A  new.yaml",), ["new.yaml"]),  # a staged new file is tracked
        (("D  gone.yaml",), ["gone.yaml"]),  # a deletion is a modification
        ((" D gone.yml",), ["gone.yml"]),  # unstaged deletion
        (("R  moved.yaml", "old.yaml"), ["moved.yaml", "old.yaml"]),
        # git reports a copy only from a source changed in the same diff, which
        # has its own entry: both paths are named, each once
        (("C  copy.yaml", "source.yaml", "M  source.yaml"),
         ["copy.yaml", "source.yaml"]),
        ((" M CONFIG.YAML",), ["CONFIG.YAML"]),  # the extension in any case
    ]  # fmt: skip
    for entries, paths in cases:
        assert _refused_paths(root, _status(*entries)) == paths, entries
    # also at the pin itself
    assert _refused_paths(root, _status(" M defaults.yaml"), head=PINNED_COMMIT) == [
        "defaults.yaml"
    ]


def test_check_pin_refuses_modified_tracked_csv(tmp_path):
    root = _root(tmp_path)
    csv = "data/futures/csvconfig/instrumentconfig.csv"
    for entry in (f" M {csv}", f"M  {csv}", f"D  {csv}", f" D {csv}", f"A  {csv}"):
        assert _refused_paths(root, _status(entry)) == [csv], entry
    status = _status(
        " M .gitignore", f" M {csv}", "M  data/futures/csvconfig/spreadcosts.csv"
    )
    assert _refused_paths(root, status) == [
        csv,
        "data/futures/csvconfig/spreadcosts.csv",
    ]


def test_check_pin_accepts_owner_non_config_changes(tmp_path):
    status = _status(
        " M .gitignore",  # the owner's state in the sibling
        "D  CLAUDE.md",
        "?? check-top.ipynb",
        " M README.md",
        "M  docs/notes.txt",
        "?? s.py",  # untracked files of any kind
        "?? new.yaml",
        "?? data.csv",
        "!! ignored.csv",  # ignored
    )
    assert check_pin(_root(tmp_path), _fake(OTHER, status=status)) == OTHER


CONFIG_FILES = {
    "sysdata/config/defaults.yaml": "".join(f"key{i}: {i}\n" for i in range(8)),
    "data/futures/csvconfig/instrumentconfig.csv": "Instrument,Pointsize\nX,5\n",
    "private.yml": "p: 1\n",
}


def _repo(tmp_path, monkeypatch):
    """A real repository with one commit (the "pin"): two .py files, config files
    (``CONFIG_FILES``) and the owner's ``.gitignore`` and ``CLAUDE.md``."""
    root = tmp_path / "repo"
    root.mkdir()
    for name, value in (("NAME", "t"), ("EMAIL", "t@example.org")):
        monkeypatch.setenv(f"GIT_AUTHOR_{name}", value)
        monkeypatch.setenv(f"GIT_COMMITTER_{name}", value)

    def git(*args):
        return runner.run_git(root, ["-c", "commit.gpgsign=false", *args])

    git("init", "-q")
    (root / "sysdata").mkdir()
    (root / "sysdata" / "x.py").write_text("x = 1\n")
    (root / "my file.py").write_text("y = 1\n")
    (root / "notes.md").write_text("n\n")
    (root / ".gitignore").write_text("build/\n")
    (root / "CLAUDE.md").write_text("c\n")
    for path, text in CONFIG_FILES.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    git("add", ".")
    git("commit", "-q", "-m", "pin")
    pin = git("rev-parse", "HEAD")
    monkeypatch.setattr(runner, "PINNED_COMMIT", pin)
    return root, git, pin


def test_check_pin_with_real_git_refuses_unstaged_and_staged_py(tmp_path, monkeypatch):
    root, git, pin = _repo(tmp_path, monkeypatch)
    assert check_pin(root) == pin
    (root / "sysdata" / "x.py").write_text("x = 2\n")  # unstaged: " M path"
    with pytest.raises(PstError, match=r"modified: sysdata/x\.py\."):
        check_pin(root)
    git("add", "sysdata/x.py")  # staged: "M  path"
    with pytest.raises(PstError, match=r"modified: sysdata/x\.py\."):
        check_pin(root)


def test_check_pin_with_real_git_refuses_a_path_with_a_space(tmp_path, monkeypatch):
    root, _, _ = _repo(tmp_path, monkeypatch)
    (root / "my file.py").write_text("y = 2\n")  # porcelain v1 would quote it
    with pytest.raises(PstError, match="my file.py"):
        check_pin(root)


def test_check_pin_with_real_git_refuses_a_renamed_py(tmp_path, monkeypatch):
    root, git, _ = _repo(tmp_path, monkeypatch)
    git("mv", "sysdata/x.py", "sysdata/z.py")
    with pytest.raises(PstError, match=r"sysdata/z\.py, sysdata/x\.py"):
        check_pin(root)


def test_check_pin_with_real_git_accepts_owner_state_and_untracked_config(
    tmp_path, monkeypatch
):
    root, git, pin = _repo(tmp_path, monkeypatch)
    (root / ".gitignore").write_text("build/\n.venv/\n")  # " M .gitignore"
    git("rm", "-q", "CLAUDE.md")  # "D  CLAUDE.md": a staged deletion of a .md
    (root / "check-top.ipynb").write_text("{}\n")  # "?? check-top.ipynb"
    (root / "notes.md").write_text("changed\n")
    (root / "scratch.py").write_text("untracked\n")
    (root / "new.yaml").write_text("untracked: 1\n")
    (root / "new.csv").write_text("a,b\n")
    status = runner.run_git(root, ["status", "--porcelain", "-z"]).split("\0")
    assert {" M .gitignore", "D  CLAUDE.md", "?? check-top.ipynb"} <= set(status)
    assert {"?? new.yaml", "?? new.csv", "?? scratch.py"} <= set(status)
    assert check_pin(root) == pin


def test_check_pin_with_real_git_refuses_modified_config_files(tmp_path, monkeypatch):
    root, git, pin = _repo(tmp_path, monkeypatch)
    for path, text in CONFIG_FILES.items():
        (root / path).write_text(text + "changed: 1\n")  # unstaged: " M path"
        with pytest.raises(PstError, match=rf"modified: {re.escape(path)}\."):
            check_pin(root)
        git("add", path)  # staged: "M  path"
        with pytest.raises(PstError, match=rf"modified: {re.escape(path)}\."):
            check_pin(root)
        (root / path).write_text(text)  # restored: index and file equal HEAD
        git("add", path)
        assert check_pin(root) == pin


def test_check_pin_with_real_git_refuses_a_deleted_config_file(tmp_path, monkeypatch):
    root, git, _ = _repo(tmp_path, monkeypatch)
    (root / "private.yml").unlink()  # unstaged deletion: " D private.yml"
    with pytest.raises(PstError, match=r"modified: private\.yml\."):
        check_pin(root)
    csv = "data/futures/csvconfig/instrumentconfig.csv"
    git("rm", "-q", csv)  # staged deletion: "D  path"
    with pytest.raises(PstError, match=rf"modified: {re.escape(csv)}, private\.yml\."):
        check_pin(root)


def test_check_pin_with_real_git_refuses_a_copied_config_file(tmp_path, monkeypatch):
    root, git, _ = _repo(tmp_path, monkeypatch)
    git("config", "status.renames", "copies")  # porcelain then reports copies
    source = "sysdata/config/defaults.yaml"
    (root / "sysdata" / "config" / "copy.yaml").write_text(CONFIG_FILES[source])
    (root / source).write_text(CONFIG_FILES[source] + "changed: 1\n")
    git("add", "sysdata/config")
    status = runner.run_git(root, ["status", "--porcelain", "-z"])
    assert status.startswith(f"C  sysdata/config/copy.yaml\0{source}\0")  # a copy
    with pytest.raises(
        PstError, match=rf"modified: sysdata/config/copy\.yaml, {re.escape(source)}\."
    ):
        check_pin(root)


def test_check_pin_with_real_git_accepts_a_bridge_commit(tmp_path, monkeypatch):
    root, git, _ = _repo(tmp_path, monkeypatch)
    (root / "afts3_bridge").mkdir()
    (root / "afts3_bridge" / "hook.py").write_text("h = 1\n")
    (root / "AFTS3-PATCHES.md").write_text("p\n")
    git("add", ".")
    git("commit", "-q", "-m", "bridge")
    assert check_pin(root) == git("rev-parse", "HEAD")


def test_check_pin_with_real_git_refuses_a_file_moved_into_the_bridge(
    tmp_path, monkeypatch
):
    root, git, _ = _repo(tmp_path, monkeypatch)
    (root / "afts3_bridge").mkdir()
    git("mv", "sysdata/x.py", "afts3_bridge/x.py")  # git diff shows a rename
    git("commit", "-q", "-m", "move")
    with pytest.raises(PstError, match=r"outside .*: sysdata/x\.py"):
        check_pin(root)


def test_check_pin_with_real_git_refuses_an_unrelated_head(tmp_path, monkeypatch):
    root, git, _ = _repo(tmp_path, monkeypatch)
    git("checkout", "-q", "--orphan", "other")
    git("commit", "-q", "--allow-empty", "-m", "other")
    with pytest.raises(PstError, match="does not descend"):
        check_pin(root)


def _info_patch(monkeypatch, tmp_path, info):
    from afts3.integrations.pysystemtrade import runner

    root = _root(tmp_path)
    monkeypatch.setenv("AFTS3_PST_ROOT", str(root))
    monkeypatch.setattr(runner, "run_git", _git(PINNED_COMMIT))
    monkeypatch.setattr(
        runner.subprocess, "run", lambda argv, **kw: _done(out=json.dumps(info))
    )


@pytest.mark.parametrize(
    "info",
    [
        {"pandas": "2.3.3", "packages": {}},
        {"python": "3.12.0", "packages": {}},
        {"python": "3.12.0", "pandas": "2.3.3"},
        {"python": "3.12.0", "pandas": "2.3.3", "packages": ["pandas"]},
        {},
        [],
        "text",
        None,
    ],
    ids=[
        "no-python",
        "no-pandas",
        "no-packages",
        "packages-list",
        "empty",
        "list",
        "string",
        "null",
    ],
)
def test_cli_pst_check_driver_output_without_a_required_key_exits_2(
    tmp_path, monkeypatch, capsys, info
):
    _info_patch(monkeypatch, tmp_path, info)
    assert main(["pst", "check"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "Traceback" not in err
    assert "check_env.py" in err


TESTED = """\
# recorded by hand
ib-async==2.2.0
numpy==2.5.5
pandas==2.3.3
pyarrow==25.0.1
pymongo==4.20.2
"""
AS_TESTED = {
    "pandas": "2.3.3",
    "numpy": "2.5.5",
    "pyarrow": "25.0.1",
    "ib_async": "2.2.0",
    "pymongo": "4.20.2",
}


def _check_environment(monkeypatch, tmp_path, capsys, packages, tested=TESTED):
    """Run `pst check` on a fake environment; return the lines after `pandas:`."""
    from afts3.integrations.pysystemtrade import environment

    record = tmp_path / "environment-tested.txt"
    if tested is not None:
        record.write_text(tested)
    monkeypatch.setattr(environment, "TESTED_ENVIRONMENT", record)
    info = {"python": "3.12.0", "pandas": "2.3.3", "packages": packages}
    _info_patch(monkeypatch, tmp_path, info)
    assert main(["pst", "check"]) == 0  # a difference warns, it never refuses
    lines = capsys.readouterr().out.splitlines()
    return lines[lines.index("pandas: 2.3.3") + 1 :]


def test_cli_pst_check_says_the_environment_is_as_tested(tmp_path, monkeypatch, capsys):
    shown = _check_environment(monkeypatch, tmp_path, capsys, AS_TESTED)
    assert shown == ["environment: as tested"]


def test_cli_pst_check_warns_once_for_each_differing_version(
    tmp_path, monkeypatch, capsys
):
    packages = AS_TESTED | {"numpy": "2.6.0", "pymongo": None}
    shown = _check_environment(monkeypatch, tmp_path, capsys, packages)
    assert shown == [
        "warning: numpy 2.6.0 is installed; the tested environment has 2.5.5",
        "warning: pymongo is not installed; the tested environment has 4.20.2",
    ]


def test_cli_pst_check_never_says_as_tested_for_a_package_it_did_not_see(
    tmp_path, monkeypatch, capsys
):
    packages = {k: v for k, v in AS_TESTED.items() if k != "numpy"}
    shown = _check_environment(monkeypatch, tmp_path, capsys, packages)
    assert shown == [
        "warning: numpy is not installed; the tested environment has 2.5.5"
    ]


def test_cli_pst_check_warns_when_the_record_does_not_list_a_package(
    tmp_path, monkeypatch, capsys
):
    tested = TESTED.replace("pandas==2.3.3\n", "")
    shown = _check_environment(monkeypatch, tmp_path, capsys, AS_TESTED, tested)
    assert shown == [
        "warning: pandas 2.3.3 is installed; the tested environment does not list it"
    ]


def test_cli_pst_check_warns_when_there_is_no_record(tmp_path, monkeypatch, capsys):
    shown = _check_environment(monkeypatch, tmp_path, capsys, AS_TESTED, tested=None)
    assert len(shown) == 1
    assert shown[0].startswith("warning: cannot read the tested environment: ")
    assert "environment-tested.txt" in shown[0]


def test_cli_pst_check_asks_the_driver_for_the_compared_packages(tmp_path, monkeypatch):
    from afts3.integrations.pysystemtrade import environment, runner

    _info_patch(monkeypatch, tmp_path, {})
    run = _Run(_done(out="{}"))
    monkeypatch.setattr(runner.subprocess, "run", run)
    main(["pst", "check"])
    argv = run.calls[0][0]
    assert argv[1:] == [TOOLS_PST / "check_env.py", *environment.COMPARED_PACKAGES]


def test_the_recorded_environment_lists_every_compared_package():
    from afts3.integrations.pysystemtrade import environment

    assert set(environment.COMPARED_PACKAGES) == set(AS_TESTED)
    none = dict.fromkeys(environment.COMPARED_PACKAGES)
    unlisted = [w for w in environment.environment_warnings(none) if " has " not in w]
    assert unlisted == []
    assert len(environment.environment_warnings(none)) == len(none)


def test_check_pin_with_the_real_git_on_a_directory_that_is_not_a_repository(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    root = tmp_path / "plain"
    root.mkdir()
    with pytest.raises(GitError) as exc:
        check_pin(root)
    assert exc.value.returncode != 0
    assert "rev-parse" in str(exc.value) and str(root) in str(exc.value)


def test_run_git_returns_stdout_of_the_real_git(tmp_path):
    assert runner.run_git(tmp_path, ["--version"]).startswith("git version")


def test_run_git_timeout_raises_pst_error_naming_the_command(tmp_path, monkeypatch):
    seen = {}

    def slow(argv, **kwargs):
        seen.update(kwargs)
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    monkeypatch.setattr(runner.subprocess, "run", slow)
    with pytest.raises(PstError) as exc:
        runner.run_git(tmp_path, ["status", "--porcelain", "-z"])
    message = str(exc.value)
    assert "git status --porcelain -z" in message and "timed out" in message
    assert f"{runner.GIT_TIMEOUT:g} s" in message
    assert isinstance(exc.value.__cause__, subprocess.TimeoutExpired)
    assert seen["timeout"] == runner.GIT_TIMEOUT and 0 < runner.GIT_TIMEOUT <= 60


class _Repo:
    """A real git repository; its first commit is the pin."""

    def __init__(self, path: Path):
        self.path = path

    def run(self, *args: str) -> str:
        done = subprocess.run(
            [
                "git",
                "-C",
                str(self.path),
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@t",
                *args,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.strip()

    def head(self) -> str:
        return self.run("rev-parse", "HEAD")


def _real_repo(tmp_path: Path, monkeypatch) -> _Repo:
    """A real git repository whose first commit is the pin."""
    path = tmp_path / "real"
    path.mkdir()
    repo = _Repo(path)

    run = repo.run
    run("init", "-q")
    (path / "CLAUDE.md").write_text("notes\n")
    (path / ".gitignore").write_text("a\n")
    (path / "sysdata").mkdir()
    (path / "sysdata" / "x.py").write_text("x = 1\n")
    (path / "sub").mkdir()
    (path / "sub" / ".gitignore").write_text("b\n")
    (path / "sub" / "CLAUDE.md").write_text("n\n")
    (path / "README.md").write_text("r\n")
    run("add", "-A")
    run("commit", "-qm", "pin")
    monkeypatch.setattr(runner, "PINNED_COMMIT", repo.head())
    return repo


def _commit(repo: _Repo, **files: str | None) -> None:
    """Commit files given as path=text; None deletes (path uses ``__`` for ``/``)."""
    for name, text in files.items():
        path = repo.path / name.replace("__", "/")
        if text is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
    repo.run("add", "-A")
    repo.run("commit", "-qm", "change")


def test_real_git_accepts_a_changed_root_gitignore(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{".gitignore": "a\n.venv/\nnotebooks/\n"})
    assert check_pin(repo.path) == repo.head()


def test_real_git_accepts_a_deleted_root_claude_md(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{"CLAUDE.md": None})
    check_pin(repo.path)


def test_real_git_accepts_housekeeping_together_with_bridge_files(
    tmp_path, monkeypatch
):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(
        repo,
        **{
            "afts3_bridge__a.py": "a = 1\n",
            "AFTS3-PATCHES.md": "p\n",
            ".gitignore": "z\n",
            "CLAUDE.md": None,
        },
    )
    check_pin(repo.path)


def test_real_git_accepts_a_root_gitignore_added_after_deletion(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{".gitignore": None})
    _commit(repo, **{".gitignore": "again\n"})  # net change against the pin: M
    check_pin(repo.path)


def test_real_git_refuses_a_modified_root_claude_md(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{"CLAUDE.md": "changed\n"})
    with pytest.raises(PstError, match=r"CLAUDE\.md") as exc:
        check_pin(repo.path)
    assert "deleted" in str(exc.value) and ".gitignore" in str(exc.value)


def test_real_git_refuses_claude_md_deleted_then_re_added_differently(
    tmp_path, monkeypatch
):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{"CLAUDE.md": None})
    _commit(repo, **{"CLAUDE.md": "new\n"})
    with pytest.raises(PstError, match=r"CLAUDE\.md"):
        check_pin(repo.path)


def test_real_git_refuses_a_deleted_root_gitignore(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{".gitignore": None})
    with pytest.raises(PstError, match=r"\.gitignore"):
        check_pin(repo.path)


def test_real_git_refuses_a_nested_gitignore(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{"sub__.gitignore": "c\n"})
    with pytest.raises(PstError, match=r"sub/\.gitignore"):
        check_pin(repo.path)


def test_real_git_refuses_a_nested_claude_md_deletion(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{"sub__CLAUDE.md": None})
    with pytest.raises(PstError, match=r"sub/CLAUDE\.md"):
        check_pin(repo.path)


def test_real_git_refuses_a_lookalike_of_the_bridge_directory(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{"afts3_bridge_x__a.py": "a = 1\n"})
    with pytest.raises(PstError, match=r"afts3_bridge_x/a\.py"):
        check_pin(repo.path)


def test_real_git_refuses_a_lookalike_of_the_patches_file(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{"AFTS3-PATCHES.md.bak": "p\n"})
    with pytest.raises(PstError, match=r"AFTS3-PATCHES\.md\.bak"):
        check_pin(repo.path)


def test_real_git_names_a_path_with_a_newline_whole(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{"odd\nname.txt": "x\n"})
    with pytest.raises(PstError) as exc:
        check_pin(repo.path)
    assert "odd\nname.txt" in str(exc.value)


def test_real_git_refuses_another_root_file_and_names_only_it(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{"README.md": "changed\n", ".gitignore": "q\n", "CLAUDE.md": None})
    with pytest.raises(PstError) as exc:
        check_pin(repo.path)
    message = str(exc.value)
    assert "README.md" in message
    assert "HEAD changes files outside" in message
    assert "CLAUDE.md:" not in message and ".gitignore:" not in message


def test_real_git_names_a_path_with_spaces_and_unicode_whole(tmp_path, monkeypatch):
    repo = _real_repo(tmp_path, monkeypatch)
    _commit(repo, **{"my file é.txt": "x\n"})
    with pytest.raises(PstError, match="my file é.txt"):
        check_pin(repo.path)


def test_refusal_message_names_what_is_accepted(tmp_path):
    git = _fake(OTHER, changed=["sysdata/x.py"])
    with pytest.raises(PstError) as exc:
        check_pin(_root(tmp_path), git)
    message = str(exc.value)
    for accepted in ("afts3_bridge/", "AFTS3-PATCHES.md", ".gitignore", "CLAUDE.md"):
        assert accepted in message
