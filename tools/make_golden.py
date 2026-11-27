"""Generate golden-master fixtures by running the ORIGINAL scripts.

The scripts come from a worktree of the tag `originals`.

Usage: python tools/make_golden.py [recipes...] [--all]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ALL_RECIPES = [
    *(str(i) for i in range(1, 12)),
    "12",
    "13",
    "14",
    "15",
    "16",
    "17",
    "18",
    "19",
    "20",
    "21",
    "22",
    "23",
    "24",
    "25",
    "25-costs-buffering",
    "tactic4",
    "correlation",
    "4-handcrafting",
    "4-selection",
    "10@BUG-004",
    "11@BUG-004",
    "13@BUG-004+BUG-016",
    "15@BUG-004",
    "16@BUG-004+BUG-005+BUG-020",
    "20@BUG-004",
    "20@BUG-004+BUG-018",
    "22@BUG-017+BUG-019",
    "23@BUG-017",
    "24@BUG-017",
    "4-selection@BUG-012",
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
]


class GoldenError(RuntimeError):
    """Raised when a golden-master recipe cannot be generated."""


def run_in_legacy_env(worktree: Path, recipes: list[str], out_dir: Path) -> None:
    """Run the harness under the legacy (pandas 2) environment."""
    harness = REPO_ROOT / "tools" / "golden" / "run_harness.py"
    cmd = [
        "uv", "run", "--no-project", "--python", "3.12",
        "--with", "pandas>=2.2,<3", "--with", "scipy",
        "--with", "matplotlib", "--with", "pyarrow",
        "python", str(harness),
        "--source", str(worktree), "--out", str(Path(out_dir).resolve()),
        *recipes,
    ]  # fmt: skip
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONHASHSEED": "0"},  # BUG-013: set iteration order
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())


def _git(*args: str) -> None:
    subprocess.run(["git", *args], cwd=REPO_ROOT, check=True, capture_output=True)


ORIGINALS_REF = "refs/tags/originals"


def resolve_originals_ref(git: Callable[..., object] | None = None) -> str:
    """Return the full ref that holds the original scripts: the tag `originals`.

    Only ``refs/tags/originals`` qualifies, with no fallback to ``main``: once
    ``develop`` is merged, ``main`` no longer holds the originals and a fallback
    would silently give the wrong tree. The full ref name means a branch called
    ``originals`` never qualifies. ``git`` runs a git command and raises
    ``subprocess.CalledProcessError`` on failure (default: ``_git``).

    AFTS: new
    """
    run = git if git is not None else _git
    try:
        run("rev-parse", "--verify", "--quiet", f"{ORIGINALS_REF}^{{commit}}")
    except subprocess.CalledProcessError:
        raise GoldenError(
            f"the tag 'originals' ({ORIGINALS_REF}) was not found; the original "
            "scripts are run from a worktree of that tag. A clone normally "
            "fetches tags: run `git fetch --tags`, or recreate the tag with "
            "`git tag -a originals 318bcab`, and try again"
        ) from None
    except FileNotFoundError as exc:
        raise GoldenError(
            "git is not installed or not on PATH: it is needed to read the "
            "original scripts from the tag 'originals'"
        ) from exc
    return ORIGINALS_REF


def generate(
    recipes: list[str],
    out_dir: Path,
    runner: Callable[[Path, list[str], Path], None] = run_in_legacy_env,
) -> None:
    ref = resolve_originals_ref()
    worktree = Path(tempfile.gettempdir()) / f"afts3-golden-{uuid.uuid4().hex}"
    _git("worktree", "add", "--detach", str(worktree), ref)
    try:
        for recipe in recipes:
            try:
                runner(worktree, [recipe], Path(out_dir))
            except Exception as exc:
                raise GoldenError(f"recipe '{recipe}' failed: {exc}") from exc
    finally:
        try:
            _git("worktree", "remove", "--force", str(worktree))
        except subprocess.CalledProcessError:
            shutil.rmtree(worktree, ignore_errors=True)
            _git("worktree", "prune")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipes", nargs="*")
    parser.add_argument("--all", action="store_true", help="every recipe and variant")
    parser.add_argument(
        "--out", type=Path, default=REPO_ROOT / "tests" / "fixtures" / "golden"
    )
    args = parser.parse_args(argv)
    recipes = ALL_RECIPES if args.all or not args.recipes else args.recipes
    generate(recipes, out_dir=args.out)
    print(f"generated golden fixtures for recipes {', '.join(recipes)} in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
