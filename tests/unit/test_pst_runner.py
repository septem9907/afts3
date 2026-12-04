import json
import subprocess
from pathlib import Path

import pytest

from afts3.cli import main
from afts3.integrations.pysystemtrade import PINNED_COMMIT
from afts3.integrations.pysystemtrade.runner import (
    TOOLS_PST,
    PstError,
    check_pin,
    run_driver,
)

OTHER = "0" * 40


def _git(head):
    def git(root, args):
        if list(args) == ["status", "--porcelain"]:
            return ""  # a clean checkout
        if list(args)[:2] == ["merge-base", "--is-ancestor"]:
            raise PstError("not an ancestor")  # another commit, unrelated to the pin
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
    assert "uv venv --python 3.12" in str(exc.value)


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
    info = json.dumps({"python": "3.12.0", "pandas": "2.3.3", "sysdata": "/s"})
    monkeypatch.setenv("AFTS3_PST_ROOT", str(root))
    # the defaults are bound when the functions are defined, so patch them there
    monkeypatch.setattr(runner.check_pin, "__defaults__", (_git(head),))
    monkeypatch.setattr(
        runner.run_driver,
        "__kwdefaults__",
        {
            **runner.run_driver.__kwdefaults__,
            "git": _git(head),
            "run": lambda argv, **kw: _done(out=info),
        },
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


def _fake(head, ancestor=True, changed=BRIDGE, status=""):
    def git(root, args):
        args = list(args)
        if args == ["rev-parse", "HEAD"]:
            return head
        if args[:2] == ["merge-base", "--is-ancestor"]:
            assert args[2:] == [PINNED_COMMIT, "HEAD"]
            if not ancestor:
                raise PstError("git merge-base failed: exit 1")
            return ""
        if args == ["diff", "--name-only", PINNED_COMMIT, "HEAD"]:
            return "\n".join(changed)
        if args == ["status", "--porcelain"]:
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
        check_pin(_root(tmp_path), _fake(OTHER, ancestor=False))


def test_check_pin_refuses_modified_tracked_py(tmp_path):
    root = _root(tmp_path)
    for status in (" M sysdata/x.py", "M  sysdata/x.py", "MM afts3_bridge/b.py"):
        with pytest.raises(PstError) as exc:
            check_pin(root, _fake(OTHER, status=status))
        assert status[3:] in str(exc.value)
        assert OTHER in str(exc.value) and PINNED_COMMIT in str(exc.value)
    with pytest.raises(PstError, match=r"x\.py"):  # also at the pin itself
        check_pin(root, _fake(PINNED_COMMIT, status=" M x.py"))


def test_check_pin_accepts_non_py_changes(tmp_path):
    status = " M .gitignore\nD  CLAUDE.md\n?? check-top.ipynb\n?? scratch.py"
    assert check_pin(_root(tmp_path), _fake(OTHER, status=status)) == OTHER
