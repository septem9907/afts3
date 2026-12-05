import re
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from afts3.integrations.pysystemtrade import PINNED_COMMIT, pst_root
from tests.conftest import REPO_ROOT

MAP = REPO_ROOT / "docs" / "pysystemtrade-map.md"
SRC = REPO_ROOT / "src" / "afts3"
_CELL_SPLIT = re.compile(r"(?<!\\)\|")  # a pipe escaped as \| stays in its cell
GitFn = Callable[[Path, Sequence[str]], bool]


def pst_paths(map_text: str) -> list[str]:
    """Every backticked path in a table column headed ``pysystemtrade``.

    A path is ``pkg.module.Name``, ``pkg.module.Class.method``, ``path/file.ext`` or
    ``path/file.yaml:key``.

    AFTS: new
    """
    paths: list[str] = []
    column: int | None = None
    for line in map_text.splitlines():
        if not line.startswith("|"):
            column = None
            continue
        cells = [c.strip() for c in _CELL_SPLIT.split(line.strip().strip("|"))]
        if column is None:
            names = [c.lower() for c in cells]
            column = names.index("pysystemtrade") if "pysystemtrade" in names else -1
            continue
        if column >= 0 and column < len(cells):
            paths.extend(re.findall(r"`([^`]+)`", cells[column]))
    return paths


_PST_LINE = re.compile(r"^[ \t]*(PST:.*?)[ \t]*$", re.M)
_DOTTED_PATH = re.compile(r"PST:[ \t]*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)")


def docstring_pst_lines(source: str) -> list[str]:
    """The dotted paths of well-formed docstring lines ``PST: pkg.module.Name``."""
    found = (_DOTTED_PATH.fullmatch(line) for line in _PST_LINE.findall(source))
    return [match.group(1) for match in found if match]


def malformed_pst_lines(source: str) -> list[str]:
    """Docstring lines starting with ``PST:`` that are not exactly one dotted path.

    AFTS: new
    """
    return [
        line for line in _PST_LINE.findall(source) if not _DOTTED_PATH.fullmatch(line)
    ]


def _undocumented(sources: dict[str, str], map_text: str) -> list[str]:
    mapped = set(pst_paths(map_text))
    return sorted(
        f"{name}: {path}"
        for name, source in sources.items()
        for path in docstring_pst_lines(source)
        if path not in mapped
    )


def _git_ok(root: Path, args: Sequence[str]) -> bool:
    done = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=False
    )
    return done.returncode == 0


def path_missing_at_pin(path: str, root: Path, pin: str, git: GitFn) -> str | None:
    """Why ``path`` is not in the checkout at ``pin``, or None when it is."""
    if ":" in path:
        file, key = path.split(":", 1)
        if not git(root, ["cat-file", "-e", f"{pin}:{file}"]):
            return f"{path}: file {file} not at {pin[:8]}"
        # [[:blank:]], not \s: git's POSIX regex on macOS has no \s, and inside a
        # bracket a raw \t would be a backslash or a t, so an indented key needs
        # the POSIX class (space or tab)
        pattern = rf"^[[:blank:]]*{re.escape(key)}:"
        if not git(root, ["grep", "-qE", pattern, pin, "--", file]):
            return f"{path}: key {key} not in {file}"
        return None
    if "/" in path:
        if not git(root, ["cat-file", "-e", f"{pin}:{path}"]):
            return f"{path}: file not at {pin[:8]}"
        return None
    module, _, name = path.rpartition(".")
    base = module.replace(".", "/")
    for candidate in (f"{base}.py", f"{base}/__init__.py"):
        if git(root, ["cat-file", "-e", f"{pin}:{candidate}"]):
            # no \b: git's POSIX regex on macOS does not support it
            pattern = rf"^(class|def) {re.escape(name)}([^A-Za-z0-9_]|$)"
            if git(root, ["grep", "-qE", pattern, pin, "--", candidate]):
                return None
            return f"{path}: no class or def {name} in {candidate}"
    owner_module, _, owner = module.rpartition(".")
    owner_base = owner_module.replace(".", "/")
    for candidate in (f"{owner_base}.py", f"{owner_base}/__init__.py"):
        if owner_module and git(root, ["cat-file", "-e", f"{pin}:{candidate}"]):
            return _method_missing(path, (candidate, owner, name), root, pin, git)
    return f"{path}: neither {base}.py nor {base}/__init__.py at {pin[:8]}"


def _method_missing(
    path: str, where: tuple[str, str, str], root: Path, pin: str, git: GitFn
) -> str | None:
    """For ``pkg.module.Class.method``: why it is not at ``pin``; None when it is.

    The check needs the class in the module file and a ``def`` of that name indented
    under some class (it does not parse which class holds it).
    """
    file, owner, name = where
    if not git(
        root,
        [
            "grep",
            "-qE",
            rf"^class {re.escape(owner)}([^A-Za-z0-9_]|$)",
            pin,
            "--",
            file,
        ],
    ):
        return f"{path}: no class {owner} in {file}"
    method = rf"^[[:blank:]]+def {re.escape(name)}([^A-Za-z0-9_]|$)"
    if not git(root, ["grep", "-qE", method, pin, "--", file]):
        return f"{path}: no method {name} in {file}"
    return None


def _missing_at_pin(map_text: str, root: Path, pin: str, git: GitFn) -> list[str]:
    found = (path_missing_at_pin(p, root, pin, git) for p in pst_paths(map_text))
    return [m for m in found if m]


def test_pst_paths_reads_only_the_pysystemtrade_column():
    text = (
        "| AFTS3 | pysystemtrade | Notes |\n|---|---|---|\n"
        "| `a.B` | `x.y.Z`, `p/q.csv` and `d/c.yaml:key` | see `PST-001` |\n"
        "| `c` | — | none |\n"
        "| `\\|d\\| x` | `k/m.yaml:key2` | n |\n\n"
        "| Other | Notes |\n|---|---|\n| `u.V` | `w.X` |\n"
    )
    assert pst_paths(text) == ["x.y.Z", "p/q.csv", "d/c.yaml:key", "k/m.yaml:key2"]


def test_map_names_pysystemtrade_paths():
    paths = pst_paths(MAP.read_text())
    assert len(paths) >= 10


def test_pst_docstring_lines_are_in_map():
    sources = {str(p.relative_to(REPO_ROOT)): p.read_text() for p in SRC.rglob("*.py")}
    assert sum(len(docstring_pst_lines(s)) for s in sources.values()) >= 6
    assert _undocumented(sources, MAP.read_text()) == []


def test_pst_docstring_lines_are_one_dotted_path():
    sources = {str(p.relative_to(REPO_ROOT)): p.read_text() for p in SRC.rglob("*.py")}
    assert sum(len(docstring_pst_lines(s)) for s in sources.values()) >= 6
    bad = {name: malformed_pst_lines(s) for name, s in sources.items()}
    assert {name: lines for name, lines in bad.items() if lines} == {}


def test_malformed_pst_lines_are_detected():
    source = (
        '    """x.\n\n    AFTS: new\n'
        "    PST: a.b.Known\n"
        "    PST: a.b.Known trailing text\n"
        "    PST:\n"
        "    PST: path/file.yaml:key\n"
        "    PST: a.b.C, d.e.F\n"
        "    PST: nodots\n"
        "    PST: a.b.C.\n"
        '    """\n'
        "TOOLS_PST: Path = ROOT / 'tools'\n"
        "# PST: a comment is not a docstring line\n"
    )
    assert malformed_pst_lines(source) == [
        "PST: a.b.Known trailing text",
        "PST:",
        "PST: path/file.yaml:key",
        "PST: a.b.C, d.e.F",
        "PST: nodots",
        "PST: a.b.C.",
    ]
    assert docstring_pst_lines(source) == ["a.b.Known"]


def test_docstring_check_detects_missing():
    sources = {
        "m.py": (
            '    """x.\n\n    AFTS: new\n    PST: a.b.Known\n'
            '    PST: a.b.Missing\n    """\n'
            "TOOLS_PST: Path = ROOT / 'tools'\n"
            "# PST: not.a.docstring_line\n"
        )
    }
    assert docstring_pst_lines(sources["m.py"]) == ["a.b.Known", "a.b.Missing"]
    table = "| AFTS3 | pysystemtrade |\n|---|---|\n| `f` | `a.b.Known` |\n"
    assert _undocumented(sources, table) == ["m.py: a.b.Missing"]
    # a mention outside the pysystemtrade column does not count
    prose = table + "\nSee `a.b.Missing`.\n"
    assert _undocumented(sources, prose) == ["m.py: a.b.Missing"]


@pytest.mark.pysystemtrade
def test_map_paths_exist_at_pin():
    root = pst_root()
    problems = _missing_at_pin(MAP.read_text(), root, PINNED_COMMIT, _git_ok)
    assert problems == []


def _fake_git(files: dict[str, str]) -> GitFn:
    """A git whose pin holds ``files`` (path to text)."""

    def git(root: Path, args: Sequence[str]) -> bool:
        if args[0] == "cat-file":
            return args[2].split(":", 1)[1] in files
        # Python's re has no POSIX classes: translate the one the checks use
        pattern = args[2].replace("[[:blank:]]", "[ \t]")
        return bool(re.search(pattern, files.get(args[-1], ""), re.M))

    return git


def test_map_path_check_detects_missing():
    git = _fake_git(
        {
            "a/b.py": "class Name(object):\n    pass\n",
            "c/__init__.py": "def func():\n    pass\n",
            "d/e.csv": "",
            "f/g.yaml": "top:\n  key: 1\n",
        }
    )
    pin = "0123456789abcdef"
    ok = (
        "| AFTS3 | pysystemtrade |\n|---|---|\n"
        "| `x` | `a.b.Name`, `c.func`, `d/e.csv`, `f/g.yaml:key` |\n"
    )
    assert _missing_at_pin(ok, Path("."), pin, git) == []
    bad = (
        "| AFTS3 | pysystemtrade |\n|---|---|\n"
        "| `x` | `a.b.Nme`, `a.z.Name`, `d/e.cvs`, `f/g.yaml:kee`, `f/h.yaml:key` |\n"
    )
    problems = _missing_at_pin(bad, Path("."), pin, git)
    assert len(problems) == 5
    assert "a.b.Nme: no class or def Nme in a/b.py" in problems
    assert any(p.startswith("a.z.Name: neither a/z.py") for p in problems)
    assert any(p.startswith("d/e.cvs: file not at") for p in problems)
    assert "f/g.yaml:kee: key kee not in f/g.yaml" in problems
    assert any(p.startswith("f/h.yaml:key: file f/h.yaml") for p in problems)


def test_yaml_key_check_finds_an_indented_key_with_real_git(tmp_path):
    # the fake git above uses Python's re; the real check runs git's own regex,
    # which on macOS has no \s
    def git(*args):
        subprocess.run(
            ["git", "-C", str(tmp_path), *args], check=True, capture_output=True
        )

    git("init", "-q")
    (tmp_path / "f.yaml").write_text("top: 1\nouter:\n  inner_key: 2\n")
    git("add", "f.yaml")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "f")
    assert path_missing_at_pin("f.yaml:top", tmp_path, "HEAD", _git_ok) is None
    assert path_missing_at_pin("f.yaml:inner_key", tmp_path, "HEAD", _git_ok) is None
    assert path_missing_at_pin("f.yaml:nokey", tmp_path, "HEAD", _git_ok) == (
        "f.yaml:nokey: key nokey not in f.yaml"
    )


def test_map_path_check_finds_class_methods():
    git = _fake_git(
        {"a/b.py": "class Name(object):\n    def method(self):\n        pass\n"}
    )
    pin = "0123456789abcdef"
    ok = "| AFTS3 | pysystemtrade |\n|---|---|\n| `x` | `a.b.Name.method` |\n"
    assert _missing_at_pin(ok, Path("."), pin, git) == []
    bad = (
        "| AFTS3 | pysystemtrade |\n|---|---|\n"
        "| `x` | `a.b.Name.metod`, `a.b.Nme.method`, `a.z.Name.method` |\n"
    )
    assert _missing_at_pin(bad, Path("."), pin, git) == [
        "a.b.Name.metod: no method metod in a/b.py",
        "a.b.Nme.method: no class Nme in a/b.py",
        "a.z.Name.method: neither a/z/Name.py nor a/z/Name/__init__.py at 01234567",
    ]


def test_method_check_accepts_a_def_of_another_class_in_the_same_file():
    # a known limit, kept as is: the check wants the class and an indented def of
    # that name in one file, not that the def sits under that class. If this
    # changes, cited files that define several classes need a second look.
    git = _fake_git(
        {
            "a/b.py": (
                "class One:\n    pass\n\n"
                "class Two:\n    def method(self):\n        pass\n"
            )
        }
    )
    table = "| AFTS3 | pysystemtrade |\n|---|---|\n| `x` | `a.b.One.method` |\n"
    assert _missing_at_pin(table, Path("."), "0123456789abcdef", git) == []
