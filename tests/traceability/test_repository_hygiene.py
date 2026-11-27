import re
import subprocess

import yaml

from tests.conftest import REPO_ROOT

CSV_HOME = "tests/fixtures/csv/"
CI_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci.yml"
AGENTS = REPO_ROOT / "AGENTS.md"


def csv_outside_fixtures(paths: list[str]) -> list[str]:
    """Return the tracked ``.csv`` paths that are not under the fixtures folder.

    AFTS: new
    """
    return [p for p in paths if p.endswith(".csv") and not p.startswith(CSV_HOME)]


def test_no_csv_outside_fixtures():
    tracked = subprocess.run(
        ["git", "ls-files", "*.csv"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    assert csv_outside_fixtures(tracked) == []


def test_csv_guard_detects_a_csv():
    paths = ["data/x.csv", f"{CSV_HOME}a.csv", "src/afts3/b.py"]
    assert csv_outside_fixtures(paths) == ["data/x.csv"]


def _documented_ci_commands() -> list[str]:
    """Lint, test and book commands from the Commands block of AGENTS.md."""
    block = re.search(r"## Commands\s+```\n(.*?)```", AGENTS.read_text(), re.S)
    assert block is not None
    commands = []
    for line in block.group(1).splitlines():
        command = line.split("#")[0].strip()
        if command.startswith(("uv run ruff", "uv run black", "uv run isort")):
            commands.append(command)
        elif command == "uv run pytest" or command.startswith("uv run pytest --nbmake"):
            commands.append(command)
    return commands


def missing_ci_commands(documented: list[str], workflow: dict) -> list[str]:
    """Return the documented commands no workflow step runs.

    The plain ``uv run pytest`` must be a whole line of a step (``-q`` allowed),
    so a ``uv run pytest --nbmake ...`` or ``-m ...`` step cannot stand in for it.

    AFTS: new
    """
    lines = [
        line.strip()
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if "run" in step
        for line in step["run"].splitlines()
    ]
    missing = []
    for command in documented:
        if command == "uv run pytest":
            found = any(re.fullmatch(r"uv run pytest( -q)?", ln) for ln in lines)
        else:
            found = any(command in ln for ln in lines)
        if not found:
            missing.append(command)
    return missing


def test_ci_runs_the_documented_commands():
    documented = _documented_ci_commands()
    assert len(documented) == 5  # ruff, black, isort, pytest, nbmake
    workflow = yaml.safe_load(CI_WORKFLOW.read_text())
    assert missing_ci_commands(documented, workflow) == []


def test_ci_check_detects_a_missing_test_job():
    documented = _documented_ci_commands()
    workflow = yaml.safe_load(CI_WORKFLOW.read_text())
    del workflow["jobs"]["test"]
    assert missing_ci_commands(documented, workflow) == ["uv run pytest"]
    workflow["jobs"]["other"] = {"steps": [{"run": "uv run pytest -m regression -q"}]}
    assert missing_ci_commands(documented, workflow) == ["uv run pytest"]
