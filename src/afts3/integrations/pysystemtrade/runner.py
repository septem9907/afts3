"""Run driver scripts in the sibling pysystemtrade environment, after a pin check.

Drivers (``tools/pst/*.py``) run with the sibling's own interpreter
(``<root>/.venv/bin/python``), never in AFTS3's. AFTS3 refuses to run them unless the
checkout is at ``PINNED_COMMIT`` or on a bridge branch descending from it (the fork's
housekeeping files are accepted, see ``check_pin``), with no
tracked code or configuration file (``*.py``, ``*.yaml``, ``*.yml``, ``*.csv``)
modified (``check_pin``).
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
GIT_TIMEOUT = 30.0
"""Seconds a git command may run before ``run_git`` gives up."""


class PstError(RuntimeError):
    """The sibling checkout or its environment is missing, wrong or failed."""


class GitError(PstError):
    """A git command exited non-zero; ``returncode`` tells which way."""

    def __init__(self, message: str, returncode: int):
        super().__init__(message)
        self.returncode = returncode


def run_git(root: Path, args: Sequence[str]) -> str:
    """Run ``git -C root *args`` and return stdout without its trailing newline.

    Leading whitespace is kept: ``git status --porcelain`` starts with a space.
    A non-zero exit raises ``GitError`` carrying the exit code and git's message; a
    command that runs longer than ``GIT_TIMEOUT`` seconds raises ``PstError`` naming it.

    AFTS: new
    """
    try:
        done = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=GIT_TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        raise PstError(
            f"git {' '.join(args)} in {root} timed out after {GIT_TIMEOUT:g} s"
        ) from exc
    except OSError as exc:
        raise PstError(f"cannot run git: {exc}") from exc
    if done.returncode != 0:
        raise GitError(
            f"git {' '.join(args)} failed in {root} (exit {done.returncode}): "
            f"{done.stderr.strip()}",
            done.returncode,
        )
    return done.stdout.removesuffix("\n")


_BRIDGE_DIR = "afts3_bridge/"
_BRIDGE_NOTES = "AFTS3-PATCHES.md"
_IGNORE_FILE = ".gitignore"
_NOTES_FILE = "CLAUDE.md"
_ACCEPTED = (
    f"{_BRIDGE_DIR}, {_BRIDGE_NOTES}, the root {_IGNORE_FILE} added or modified, "
    f"and the root {_NOTES_FILE} deleted"
)


def _refusal(root: Path, head: str, problem: str, remedy: str) -> PstError:
    return PstError(
        f"pysystemtrade at {root} is at {head}; AFTS3 is pinned to {PINNED_COMMIT}. "
        f"{problem} {remedy}"
    )


_CHECKOUT = "Check out the pinned commit, or the bridge branch descending from it."
_PIN_MOVE = "Or move the pin after the parity tests pass (I§5.5)."


def _is_ancestor(root: Path, git: GitFn) -> bool:
    """Whether the pin is an ancestor of HEAD.

    Exit code 1 means "not an ancestor"; any other git failure (an unknown pin
    object in a shallow clone, say) is raised with git's own message.
    """
    try:
        git(root, ["merge-base", "--is-ancestor", PINNED_COMMIT, "HEAD"])
    except GitError as exc:
        if exc.returncode == 1:
            return False
        raise
    return True


_GUARDED_SUFFIXES = (".py", ".yaml", ".yml", ".csv")
"""Code and configuration: pysystemtrade's defaults, system configs and csvconfig."""


def _modified_guarded_files(status: str) -> list[str]:
    """Tracked code and config paths changed in ``git status --porcelain -z``.

    A path counts when it ends in ``.py``, ``.yaml``, ``.yml`` or ``.csv`` (in any
    case) and has a staged or unstaged change of any kind: modified, added, deleted,
    renamed or copied. Entries are ``XY path`` separated by NUL, paths unquoted; a
    rename or copy (``R``, ``C``) is followed by its original path, and both are
    checked (git reports a copy only from a source changed in the same diff, which
    also has its own entry). Each path is named once, in git's order. Untracked
    (``??``) and ignored (``!!``) entries do not count.
    """
    paths: list[str] = []
    entries = iter(status.split("\0"))
    for entry in entries:
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        origin = next(entries, "") if "R" in code or "C" in code else ""
        if code in ("??", "!!"):
            continue
        for candidate in (path, origin):
            if candidate.lower().endswith(_GUARDED_SUFFIXES) and candidate not in paths:
                paths.append(candidate)
    return paths


def _accepted_change(status: str, path: str) -> bool:
    """Whether one ``--name-status`` entry is a change the pin check accepts."""
    if path.startswith(_BRIDGE_DIR) or path == _BRIDGE_NOTES:
        return True
    if path == _IGNORE_FILE:
        return status in ("A", "M")
    return path == _NOTES_FILE and status == "D"


def pin_foreign_changes(root: Path, git: GitFn | None = None) -> list[str]:
    """Paths that ``PINNED_COMMIT..HEAD`` changes beyond what the pin check accepts.

    Accepted: anything under ``afts3_bridge/``, ``AFTS3-PATCHES.md``, the root
    ``.gitignore`` (added or modified) and the root ``CLAUDE.md`` with status ``D``
    (deleted), as ``git diff --name-status --no-renames -z <pin> HEAD`` lists them.
    A modified or re-added ``CLAUDE.md``, a type-changed ``.gitignore`` and any
    nested ``.gitignore`` or ``CLAUDE.md`` are foreign. Paths come in git's order.

    AFTS: new
    """
    git = run_git if git is None else git
    # --no-renames: a file moved into afts3_bridge/ lists its old path too;
    # -z: unquoted paths, parsed from the unstripped output (run_git keeps NULs)
    out = git(
        root, ["diff", "--name-status", "--no-renames", "-z", PINNED_COMMIT, "HEAD"]
    )
    fields = out.split("\0")
    if fields and fields[-1] == "":
        fields.pop()
    if len(fields) % 2:
        raise PstError(f"cannot parse git diff --name-status output: {out!r}")
    return [
        path
        for status, path in zip(fields[0::2], fields[1::2], strict=True)
        if not _accepted_change(status, path)
    ]


def check_pin(root: Path, git: GitFn | None = None) -> str:
    """Return the checkout's HEAD; raise ``PstError`` unless it matches the pin.

    HEAD is ``PINNED_COMMIT``, or descends from it by commits that change only
    ``afts3_bridge/``, ``AFTS3-PATCHES.md``, the root ``.gitignore`` (added or
    modified) and the root ``CLAUDE.md`` (deleted); see ``pin_foreign_changes``. A
    tracked ``*.py``, ``*.yaml``, ``*.yml`` or ``*.csv`` file with a staged or
    unstaged change (a deletion included) is refused: pysystemtrade's code, its
    defaults and system configs and its ``csvconfig`` files change parity runs and
    production. Other uncommitted files (untracked ones of any kind included) are
    accepted. Each refusal names HEAD, the pin and the paths. ``git`` defaults to
    ``run_git``, looked up when called.

    AFTS: new
    """
    git = run_git if git is None else git
    if not root.is_dir():
        raise PstError(f"no pysystemtrade checkout at {root}; set AFTS3_PST_ROOT")
    head = git(root, ["rev-parse", "HEAD"])
    if head != PINNED_COMMIT:
        if not _is_ancestor(root, git):
            raise _refusal(root, head, "HEAD does not descend from the pin.", _CHECKOUT)
        foreign = pin_foreign_changes(root, git)
        if foreign:
            raise _refusal(
                root,
                head,
                f"HEAD changes files outside what the pin check accepts ({_ACCEPTED}): "
                f"{', '.join(foreign)}.",
                _CHECKOUT + " " + _PIN_MOVE,
            )
    dirty = _modified_guarded_files(git(root, ["status", "--porcelain", "-z"]))
    if dirty:
        raise _refusal(
            root,
            head,
            "Tracked code or config files (*.py, *.yaml, *.yml, *.csv) are "
            f"modified: {', '.join(dirty)}.",
            "Restore or commit them, or use a clean checkout.",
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
    git: GitFn | None = None,
    run: Callable[..., subprocess.CompletedProcess] | None = None,
) -> str:
    """Run ``tools/pst/<name>`` in the sibling environment and return its stdout.

    Checks the pin first. A non-zero exit or a timeout raises ``PstError``. ``git``
    and ``run`` default to ``run_git`` and ``subprocess.run``, looked up when called.

    AFTS: new
    """
    root = pst_root() if root is None else root
    run = subprocess.run if run is None else run
    check_pin(root, git)
    argv: list[str | Path] = [sibling_python(root), TOOLS_PST / name, *args]
    try:
        done = run(argv, cwd=root, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise PstError(f"driver {name} timed out after {timeout:g} s") from exc
    if done.returncode != 0:
        tail = "\n".join((done.stderr or "").splitlines()[-_STDERR_LINES:])
        raise PstError(f"driver {name} exited with code {done.returncode}:\n{tail}")
    return done.stdout
