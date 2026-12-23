import re
import subprocess
import tomllib

import pytest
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


CI_LINT_COMMANDS = ("uv run ruff", "uv run black", "uv run isort", "uv run mypy")


def _documented_ci_commands() -> list[str]:
    """Lint, test and book commands from the Commands block of AGENTS.md."""
    block = re.search(r"## Commands\s+```\n(.*?)```", AGENTS.read_text(), re.S)
    assert block is not None
    commands = []
    for line in block.group(1).splitlines():
        command = line.split("#")[0].strip()
        if command.startswith(CI_LINT_COMMANDS):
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
    assert len(documented) == 6  # ruff, black, isort, mypy, pytest, nbmake
    workflow = yaml.safe_load(CI_WORKFLOW.read_text())
    assert missing_ci_commands(documented, workflow) == []


def test_ci_check_detects_a_missing_test_job():
    documented = _documented_ci_commands()
    workflow = yaml.safe_load(CI_WORKFLOW.read_text())
    del workflow["jobs"]["test"]
    assert missing_ci_commands(documented, workflow) == ["uv run pytest"]
    workflow["jobs"]["other"] = {"steps": [{"run": "uv run pytest -m regression -q"}]}
    assert missing_ci_commands(documented, workflow) == ["uv run pytest"]


TYPED = {  # only grows: add a package once it is clean
    "analytics", "book", "config", "integrations", "risk", "trading", "__init__.py",
    "chapters.py", "cli.py", "constants.py", "instruments.py", "log.py",
    "timeseries.py",
}  # fmt: skip
MYPY_FLAGS = ("check_untyped_defs", "disallow_incomplete_defs", "disallow_untyped_defs")


def mypy_problems(config: dict) -> list[str]:
    """Return what lets a type error in a checked package through.

    AFTS: new
    """
    missing = {f"src/afts3/{name}" for name in TYPED} - set(config.get("files", []))
    problems = [f"{name} is not checked" for name in sorted(missing)]
    problems += [f"{f} must be true" for f in MYPY_FLAGS if config.get(f) is not True]
    for section in [config, *config.get("overrides", [])]:
        if section.get("ignore_errors") or section.get("disable_error_code"):
            problems.append("errors are ignored")
        if section.get("exclude"):
            problems.append("files are excluded")
    return problems


def _mypy_config() -> dict:
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())["tool"]["mypy"]


def test_mypy_checks_the_clean_packages():
    assert mypy_problems(_mypy_config()) == []


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"files": ["src/afts3/cli.py"]}, "src/afts3/trading is not checked"),
        ({"ignore_errors": True}, "errors are ignored"),
        ({"overrides": [{"module": "afts3.*", "ignore_errors": True}]}, "ignored"),
        ({"disable_error_code": ["arg-type"]}, "errors are ignored"),
        ({"exclude": "trading"}, "files are excluded"),
        ({"disallow_untyped_defs": False}, "disallow_untyped_defs must be true"),
    ],
)
def test_mypy_check_detects(change, expected):
    found = mypy_problems(_mypy_config() | change)
    assert any(expected in problem for problem in found)


CI_TIMEOUTS = {"lint": 10, "test": 20, "book": 40}
CI_CONCURRENCY_GROUP = (
    "${{ github.workflow }}-${{ github.event_name }}-${{ github.ref }}"
)
CI_BOOK_CONDITION = (
    "github.event_name == 'pull_request' || github.ref == 'refs/heads/develop'"
)
CI_SYNC_LINE = "uv sync --locked --python ${{ matrix.python-version }}"
CI_CANCEL = "${{ github.ref != 'refs/heads/develop' }}"


def ci_branch_problems(workflow: dict) -> list[str]:
    """Return what keeps the workflow from running on every branch.

    Checks the triggers (a push with no filter of any kind, pull requests to
    ``develop`` only), the timeout of each job, no ``if`` on ``lint`` and ``test``,
    the exact ``book`` condition, no job that waits for another (it would be skipped
    when that one fails) or hides a failure with ``continue-on-error``, the ``test``
    matrix with nothing excluded, ``fail-fast: false`` and one interpreter for sync and
    run, and the exact concurrency group, which keeps a push run and a pull-request
    run, and two branches, apart. A newer commit cancels the older run, except on
    ``develop``, where a running build finishes. PyYAML reads the key ``on`` as
    ``True``.

    AFTS: new
    """
    problems = []
    triggers = workflow.get(True, workflow.get("on"))
    if not isinstance(triggers, dict):
        problems.append("the trigger must be a mapping with push and pull_request")
        triggers = {}
    if "push" not in triggers:
        problems.append("no push trigger")
    elif triggers["push"]:  # a push value must be empty: any key is a filter
        problems.append("push trigger has a filter")
    if triggers.get("pull_request") != {"branches": ["develop"]}:
        problems.append("pull_request trigger must be branches: [develop]")
    jobs = workflow.get("jobs", {})
    for name, minutes in CI_TIMEOUTS.items():
        if name not in jobs:
            problems.append(f"job {name} is missing")
        elif jobs[name].get("timeout-minutes") != minutes:
            problems.append(f"job {name} needs timeout-minutes: {minutes}")
    for name, job in jobs.items():
        if name not in CI_TIMEOUTS and "timeout-minutes" not in job:
            problems.append(f"job {name} has no timeout-minutes")
    for name in ("lint", "test"):
        if "if" in jobs.get(name, {}):
            problems.append(f"job {name} must run unconditionally")
    if jobs.get("book", {}).get("if") != CI_BOOK_CONDITION:
        problems.append("job book needs the pull request or develop condition")
    for name in CI_TIMEOUTS:
        job = jobs.get(name, {})
        if "needs" in job:
            problems.append(f"job {name} must not wait for another job")
        if any("continue-on-error" in part for part in [job, *job.get("steps", [])]):
            problems.append(f"job {name} can hide a failure")
    problems += _ci_test_job_problems(jobs.get("test", {}))
    group = workflow.get("concurrency")
    if not isinstance(group, dict):
        problems.append("no concurrency group")
    else:
        if group.get("cancel-in-progress") != CI_CANCEL:
            problems.append("concurrency must cancel in progress, except on develop")
        if group.get("group") != CI_CONCURRENCY_GROUP:
            problems.append("concurrency group must be workflow, event name and ref")
    return problems


def _ci_test_job_problems(job: dict) -> list[str]:
    """Return the problems of the ``test`` job's matrix and interpreter."""
    problems = []
    strategy = job.get("strategy") or {}
    if strategy.get("matrix") != {"python-version": ["3.12", "3.13"]}:
        problems.append('test matrix must be python-version: ["3.12", "3.13"]')
    if strategy.get("fail-fast") is not False:
        problems.append("test strategy needs fail-fast: false")
    syncs = [
        s.get("run") for s in job.get("steps", []) if "uv sync" in s.get("run", "")
    ]
    if syncs != [CI_SYNC_LINE]:
        problems.append("test job must sync with the matrix python version")
    if (job.get("env") or {}).get("UV_PYTHON") != "${{ matrix.python-version }}":
        problems.append("test job needs env UV_PYTHON from the matrix")
    return problems


def _ci_workflow() -> dict:
    return yaml.safe_load(CI_WORKFLOW.read_text())


def test_ci_runs_on_feature_branches():
    assert ci_branch_problems(_ci_workflow()) == []


def _set(path: list, value):
    def mutate(workflow: dict) -> None:
        node = workflow
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value

    return mutate


def _delete(path: list):
    def mutate(workflow: dict) -> None:
        node = workflow
        for key in path[:-1]:
            node = node[key]
        del node[path[-1]]

    return mutate


def _add_job(workflow: dict) -> None:
    workflow["jobs"]["extra"] = {"steps": []}


def _drop_sync(workflow: dict) -> None:
    steps = workflow["jobs"]["test"]["steps"]
    workflow["jobs"]["test"]["steps"] = [
        s for s in steps if "uv sync" not in s.get("run", "")
    ]


def _let_step_fail(job: str):
    def mutate(workflow: dict) -> None:
        workflow["jobs"][job]["steps"][-1]["continue-on-error"] = True

    return mutate


ON = True  # PyYAML reads the key ``on`` as True
TRIGGER = "the trigger must be a mapping with push and pull_request"
PULL = "pull_request trigger must be branches: [develop]"
PUSH_FILTER = "push trigger has a filter"
BOOK_IF = "job book needs the pull request or develop condition"
GROUP = "concurrency group must be workflow, event name and ref"
SYNC = "test job must sync with the matrix python version"
MATRIX = 'test matrix must be python-version: ["3.12", "3.13"]'
CANCEL = "concurrency must cancel in progress, except on develop"

CI_MUTATIONS = [
    ("branches filter", _set([ON, "push"], {"branches": ["develop"]}), [PUSH_FILTER]),
    ("branches-ignore", _set([ON, "push"], {"branches-ignore": ["x"]}), [PUSH_FILTER]),
    ("tags only", _set([ON, "push"], {"tags": ["v*"]}), [PUSH_FILTER]),
    ("tags-ignore", _set([ON, "push"], {"tags-ignore": ["**"]}), [PUSH_FILTER]),
    ("paths", _set([ON, "push"], {"paths": ["src/**"]}), [PUSH_FILTER]),
    ("paths-ignore", _set([ON, "push"], {"paths-ignore": ["**"]}), [PUSH_FILTER]),
    ("push removed", _delete([ON, "push"]), ["no push trigger"]),
    ("trigger is a string", _set([ON], "push"), [TRIGGER, "no push trigger", PULL]),
    (
        "trigger is a list",
        _set([ON], ["push", "pull_request"]),
        [TRIGGER, "no push trigger", PULL],
    ),
    ("pull_request removed", _delete([ON, "pull_request"]), [PULL]),
    (
        "pull_request to main",
        _set([ON, "pull_request"], {"branches": ["main"]}),
        [PULL],
    ),
    ("pull_request unfiltered", _set([ON, "pull_request"], None), [PULL]),
    (
        "lint timeout removed",
        _delete(["jobs", "lint", "timeout-minutes"]),
        ["job lint needs timeout-minutes: 10"],
    ),
    (
        "test timeout removed",
        _delete(["jobs", "test", "timeout-minutes"]),
        ["job test needs timeout-minutes: 20"],
    ),
    (
        "book timeout changed",
        _set(["jobs", "book", "timeout-minutes"], 60),
        ["job book needs timeout-minutes: 40"],
    ),
    ("extra job without timeout", _add_job, ["job extra has no timeout-minutes"]),
    (
        "test only on develop",
        _set(["jobs", "test", "if"], "github.ref == 'refs/heads/develop'"),
        ["job test must run unconditionally"],
    ),
    (
        "lint switched off",
        _set(["jobs", "lint", "if"], False),
        ["job lint must run unconditionally"],
    ),
    (
        "book condition inverted",
        _set(["jobs", "book", "if"], "github.event_name != 'pull_request'"),
        [BOOK_IF],
    ),
    (
        "book condition with and",
        _set(["jobs", "book", "if"], CI_BOOK_CONDITION.replace("||", "&&")),
        [BOOK_IF],
    ),
    ("book condition removed", _delete(["jobs", "book", "if"]), [BOOK_IF]),
    (
        "matrix loses 3.13",
        _set(["jobs", "test", "strategy", "matrix", "python-version"], ["3.12"]),
        [MATRIX],
    ),
    (
        "matrix versions as numbers",
        _set(["jobs", "test", "strategy", "matrix", "python-version"], [3.12, 3.13]),
        [MATRIX],
    ),
    (
        "matrix excludes 3.13",
        _set(
            ["jobs", "test", "strategy", "matrix", "exclude"],
            [{"python-version": "3.13"}],
        ),
        [MATRIX],
    ),
    (
        "test waits for lint",
        _set(["jobs", "test", "needs"], "lint"),
        ["job test must not wait for another job"],
    ),
    (
        "lint waits for the book",
        _set(["jobs", "lint", "needs"], ["book"]),
        ["job lint must not wait for another job"],
    ),
    (
        "book waits for test",
        _set(["jobs", "book", "needs"], ["test"]),
        ["job book must not wait for another job"],
    ),
    ("test step may fail", _let_step_fail("test"), ["job test can hide a failure"]),
    ("lint step may fail", _let_step_fail("lint"), ["job lint can hide a failure"]),
    (
        "book job may fail",
        _set(["jobs", "book", "continue-on-error"], True),
        ["job book can hide a failure"],
    ),
    (
        "fail-fast true",
        _set(["jobs", "test", "strategy", "fail-fast"], True),
        ["test strategy needs fail-fast: false"],
    ),
    (
        "fail-fast removed",
        _delete(["jobs", "test", "strategy", "fail-fast"]),
        ["test strategy needs fail-fast: false"],
    ),
    ("sync step removed", _drop_sync, [SYNC]),
    (
        "UV_PYTHON removed",
        _delete(["jobs", "test", "env"]),
        ["test job needs env UV_PYTHON from the matrix"],
    ),
    (
        "UV_PYTHON fixed",
        _set(["jobs", "test", "env", "UV_PYTHON"], "3.12"),
        ["test job needs env UV_PYTHON from the matrix"],
    ),
    ("concurrency removed", _delete(["concurrency"]), ["no concurrency group"]),
    (
        "cancel-in-progress false",
        _set(["concurrency", "cancel-in-progress"], False),
        [CANCEL],
    ),
    (
        "cancel-in-progress on develop too",
        _set(["concurrency", "cancel-in-progress"], True),
        [CANCEL],
    ),
    (
        "group lacks the event name",
        _set(["concurrency", "group"], "${{ github.workflow }}-${{ github.ref }}"),
        [GROUP],
    ),
    (
        "group has ref_type instead of ref",
        _set(
            ["concurrency", "group"],
            "${{ github.workflow }}-${{ github.event_name }}-${{ github.ref_type }}",
        ),
        [GROUP],
    ),
    ("group is constant", _set(["concurrency", "group"], "ci"), [GROUP]),
]


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [(m, e) for _, m, e in CI_MUTATIONS],
    ids=[name for name, _, _ in CI_MUTATIONS],
)
def test_ci_branch_check_detects(mutate, expected):
    workflow = _ci_workflow()
    mutate(workflow)
    assert ci_branch_problems(workflow) == expected
