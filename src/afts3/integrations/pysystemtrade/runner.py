"""Run driver scripts in the sibling pysystemtrade environment, after a pin check.

Drivers (``tools/pst/*.py``) run with the sibling's own interpreter
(``<root>/.venv/bin/python``), never in AFTS3's. AFTS3 refuses to run them unless the
checkout is at ``PINNED_COMMIT``.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from afts3.integrations.pysystemtrade import _REPO_ROOT, PINNED_COMMIT, pst_root

TOOLS_PST: Path = _REPO_ROOT / "tools" / "pst"
"""Directory of the driver scripts."""

GitFn = Callable[[Path, Sequence[str]], str]

_STDERR_LINES = 20


class PstError(RuntimeError):
    """The sibling checkout or its environment is missing, wrong or failed."""


def run_git(root: Path, args: Sequence[str]) -> str:
    """Run ``git -C root *args`` and return stripped stdout.

    AFTS: new
    """
    try:
        done = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise PstError(f"cannot run git: {exc}") from exc
    if done.returncode != 0:
        raise PstError(f"git {' '.join(args)} failed in {root}: {done.stderr.strip()}")
    return done.stdout.strip()


_BRIDGE_DIR = "afts3_bridge/"
_BRIDGE_NOTES = "AFTS3-PATCHES.md"


def _refusal(root: Path, head: str, problem: str) -> PstError:
    return PstError(
        f"pysystemtrade at {root} is at {head}; AFTS3 is pinned to {PINNED_COMMIT}. "
        f"{problem} Check out the pinned commit (or the bridge branch), or move the "
        "pin after the parity tests pass (I§5.5)."
    )


def _is_ancestor(root: Path, git: GitFn) -> bool:
    """Whether the pin is an ancestor of HEAD (``git`` raises when it is not)."""
    try:
        git(root, ["merge-base", "--is-ancestor", PINNED_COMMIT, "HEAD"])
    except PstError:
        return False
    return True


def _modified_python_files(status: str) -> list[str]:
    """Tracked ``.py`` paths changed (staged or not) in ``git status --porcelain``."""
    paths = []
    for line in status.splitlines():
        code, path = line[:2], line[3:]
        if code == "??" or not path.endswith(".py"):
            continue
        paths.append(path)
    return paths


def check_pin(root: Path, git: GitFn = run_git) -> str:
    """Return the checkout's HEAD; raise ``PstError`` unless it matches the pin.

    HEAD is ``PINNED_COMMIT``, or descends from it by commits that touch only
    ``afts3_bridge/`` and ``AFTS3-PATCHES.md`` (the bridge branch of the fork). A
    tracked ``.py`` file with a staged or unstaged change is refused; other
    uncommitted files are accepted. Each refusal names HEAD, the pin and the paths.

    AFTS: new
    """
    if not root.is_dir():
        raise PstError(f"no pysystemtrade checkout at {root}; set AFTS3_PST_ROOT")
    head = git(root, ["rev-parse", "HEAD"])
    if head != PINNED_COMMIT:
        if not _is_ancestor(root, git):
            raise _refusal(root, head, "HEAD does not descend from the pin.")
        changed = git(root, ["diff", "--name-only", PINNED_COMMIT, "HEAD"]).splitlines()
        foreign = [
            path
            for path in changed
            if not (path.startswith(_BRIDGE_DIR) or path == _BRIDGE_NOTES)
        ]
        if foreign:
            raise _refusal(
                root,
                head,
                f"HEAD changes files outside {_BRIDGE_DIR} and {_BRIDGE_NOTES}: "
                f"{', '.join(foreign)}.",
            )
    dirty = _modified_python_files(git(root, ["status", "--porcelain"]))
    if dirty:
        raise _refusal(
            root, head, f"Tracked Python files are modified: {', '.join(dirty)}."
        )
    return head


def sibling_python(root: Path) -> Path:
    """The sibling environment's interpreter; ``PstError`` if it does not exist.

    AFTS: new
    """
    python = root / ".venv" / "bin" / "python"
    if not python.exists():
        raise PstError(
            f"no Python environment at {root / '.venv'}; create it with "
            f'`uv venv --python 3.12` and `uv pip install -e ".[parquet,dev]"` '
            f"inside {root}"
        )
    return python


def run_driver(
    name: str,
    args: Sequence[str],
    *,
    root: Path | None = None,
    timeout: float = 1800.0,
    git: GitFn = run_git,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> str:
    """Run ``tools/pst/<name>`` in the sibling environment and return its stdout.

    Checks the pin first. A non-zero exit or a timeout raises ``PstError``.

    AFTS: new
    """
    root = pst_root() if root is None else root
    check_pin(root, git)
    argv = [sibling_python(root), TOOLS_PST / name, *args]
    try:
        done = run(argv, cwd=root, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise PstError(f"driver {name} timed out after {timeout:g} s") from exc
    if done.returncode != 0:
        tail = "\n".join((done.stderr or "").splitlines()[-_STDERR_LINES:])
        raise PstError(f"driver {name} exited with code {done.returncode}:\n{tail}")
    return done.stdout
