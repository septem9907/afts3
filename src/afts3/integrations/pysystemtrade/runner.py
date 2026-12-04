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


def check_pin(root: Path, git: GitFn = run_git) -> str:
    """Return the checkout's HEAD; raise ``PstError`` unless it is ``PINNED_COMMIT``.

    AFTS: new
    """
    if not root.is_dir():
        raise PstError(f"no pysystemtrade checkout at {root}; set AFTS3_PST_ROOT")
    head = git(root, ["rev-parse", "HEAD"])
    if head != PINNED_COMMIT:
        raise PstError(
            f"pysystemtrade at {root} is at {head}; AFTS3 is pinned to "
            f"{PINNED_COMMIT}. Check out the pinned commit, or move the pin after "
            "the parity tests pass (I§5.5)."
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
