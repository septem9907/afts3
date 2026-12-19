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


CI_TIMEOUTS = {"lint": 10, "test": 20, "book": 40}


def ci_branch_problems(workflow: dict) -> list[str]:
    """Return what keeps the workflow from running on every branch.

    Checks the push trigger (no ``branches`` filter), the timeout of each job, and a
    concurrency group that cancels older runs but keeps a push run and a pull-request
    run, and two branches, apart. PyYAML reads the key ``on`` as ``True``.

    AFTS: new
    """
    problems = []
    triggers = workflow.get(True, workflow.get("on"))
    if not isinstance(triggers, dict) or "push" not in triggers:
        problems.append("no push trigger")
    else:
        push = triggers["push"] or {}
        if "branches" in push or "branches-ignore" in push:
            problems.append("push trigger filters branches")
    jobs = workflow.get("jobs", {})
    for name, minutes in CI_TIMEOUTS.items():
        if name not in jobs:
            problems.append(f"job {name} is missing")
        elif jobs[name].get("timeout-minutes") != minutes:
            problems.append(f"job {name} needs timeout-minutes: {minutes}")
    for name, job in jobs.items():
        if name not in CI_TIMEOUTS and "timeout-minutes" not in job:
            problems.append(f"job {name} has no timeout-minutes")
    group = workflow.get("concurrency")
    if not isinstance(group, dict):
        problems.append("no concurrency group")
    else:
        if group.get("cancel-in-progress") is not True:
            problems.append("concurrency does not cancel in progress")
        name = str(group.get("group", ""))
        if "github.workflow" not in name or "github.ref" not in name:
            problems.append("concurrency group lacks the workflow and the ref")
        if "github.event_name" not in name:
            problems.append("concurrency group lacks the event name")
    return problems


def test_ci_runs_on_feature_branches():
    workflow = yaml.safe_load(CI_WORKFLOW.read_text())
    assert ci_branch_problems(workflow) == []
    jobs = workflow["jobs"]
    matrix = jobs["test"]["strategy"]["matrix"]["python-version"]
    assert matrix == ["3.12", "3.13"]
    assert jobs["test"]["strategy"]["fail-fast"] is False
    sync = [s["run"] for s in jobs["test"]["steps"] if "uv sync" in s.get("run", "")]
    assert sync == ["uv sync --locked --python ${{ matrix.python-version }}"]
    condition = str(jobs["book"].get("if", ""))
    assert "pull_request" in condition and "refs/heads/develop" in condition


def _ci_workflow() -> dict:
    return yaml.safe_load(CI_WORKFLOW.read_text())


def test_ci_branch_check_detects_a_branches_filter():
    workflow = _ci_workflow()
    workflow[True]["push"] = {"branches": ["develop"]}
    assert ci_branch_problems(workflow) == ["push trigger filters branches"]


def test_ci_branch_check_detects_a_missing_timeout():
    workflow = _ci_workflow()
    del workflow["jobs"]["test"]["timeout-minutes"]
    assert ci_branch_problems(workflow) == ["job test needs timeout-minutes: 20"]
    workflow["jobs"]["extra"] = {"steps": []}
    assert "job extra has no timeout-minutes" in ci_branch_problems(workflow)


def test_ci_branch_check_detects_a_missing_concurrency_group():
    workflow = _ci_workflow()
    del workflow["concurrency"]
    assert ci_branch_problems(workflow) == ["no concurrency group"]


def test_ci_branch_check_detects_cancel_in_progress_false():
    workflow = _ci_workflow()
    workflow["concurrency"]["cancel-in-progress"] = False
    assert ci_branch_problems(workflow) == ["concurrency does not cancel in progress"]


def test_ci_branch_check_detects_a_group_that_mixes_runs():
    workflow = _ci_workflow()
    workflow["concurrency"]["group"] = "ci-${{ github.ref }}"
    assert ci_branch_problems(workflow) == [
        "concurrency group lacks the workflow and the ref",
        "concurrency group lacks the event name",
    ]
    workflow["concurrency"]["group"] = "ci"
    assert len(ci_branch_problems(workflow)) == 2
