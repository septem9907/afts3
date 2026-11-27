import re

import pytest

from tests.conftest import REPO_ROOT
from tests.traceability.chapter_map import (
    module_of,
    parse,
    resolve_dotted,
    reverse_index,
    top_level_symbols,
)

CHAPTER_MAP = REPO_ROOT / "docs" / "chapter-map.md"
BUG_LOG = REPO_ROOT / "docs" / "bug-log.md"
CHANGES = {
    "same",
    "renamed",
    "merged",
    "generalised",
    "split",
    "replaced",
    "replaced-by-config",
    "dropped",
}


def test_every_original_file_listed_once(legacy_dir):
    cmap = parse(CHAPTER_MAP)
    listed = list(cmap.sections) + cmap.not_yet_ported
    assert sorted(listed) == sorted(p.name for p in legacy_dir.glob("*.py"))


def test_ported_sections_cover_all_symbols(legacy_dir):
    for fname, rows in parse(CHAPTER_MAP).sections.items():
        assert {r.original for r in rows} == top_level_symbols(legacy_dir / fname)


def test_rows_are_well_formed():
    for rows in parse(CHAPTER_MAP).sections.values():
        for r in rows:
            assert r.change in CHANGES
            assert (r.new == "—") == (r.change == "dropped")


def test_new_locations_import():
    for rows in parse(CHAPTER_MAP).sections.values():
        for r in rows:
            if r.change == "dropped":
                assert r.new == "—" and r.notes
            else:
                resolve_dotted(r.new)


def test_all_files_ported():
    assert parse(CHAPTER_MAP).not_yet_ported == []


def test_bug_log_entries_have_valid_status():
    import re

    text = BUG_LOG.read_text()
    statuses = re.findall(r"^\*\*Resolution:\*\* (\w+)", text, re.M)
    assert statuses
    assert set(statuses) <= {
        "candidate",
        "confirmed",
        "fixed",
        "kept",
        "deviation",
        "open",
    }


def test_parser_handles_ported_sections(tmp_path):
    md = (
        "# Map\n\n## chapter1.py\n\n"
        "| original | new | change | notes |\n|---|---|---|---|\n"
        "| `foo` | `afts3.constants.EPS` | renamed | n |\n"
        "| `bar` | — | dropped | unused |\n\n"
        "## Not yet ported\n\n- chapter2.py\n"
    )
    p = tmp_path / "m.md"
    p.write_text(md)
    cmap = parse(p)
    assert list(cmap.sections) == ["chapter1.py"]
    assert [r.original for r in cmap.sections["chapter1.py"]] == ["foo", "bar"]
    assert cmap.sections["chapter1.py"][0].new == "afts3.constants.EPS"
    assert cmap.not_yet_ported == ["chapter2.py"]


def _files_without_recipe(cmap, recipes) -> list[str]:
    covered = {f for r in recipes.values() for f in r.original_files}
    return sorted(set(cmap.sections) - covered)


def test_ported_files_have_recipes():
    from afts3.chapters import RECIPES

    assert _files_without_recipe(parse(CHAPTER_MAP), RECIPES) == []


def test_ported_file_without_recipe_is_detected():
    from afts3.chapters import RECIPES
    from tests.traceability.chapter_map import ChapterMap

    synthetic = ChapterMap(sections={"chapter1.py": [], "chapter99.py": []})
    assert _files_without_recipe(synthetic, RECIPES) == ["chapter99.py"]


def test_parser_rejects_malformed_row_in_ported_section(tmp_path):
    md = (
        "## chapter1.py\n\n"
        "| original | new | change | notes |\n|---|---|---|---|\n"
        "| `foo` | `afts3.constants.EPS` | renamed |\n"
    )
    p = tmp_path / "m.md"
    p.write_text(md)
    with pytest.raises(ValueError, match=r"chapter1\.py.*foo"):
        parse(p)


def test_parser_rejects_duplicate_section_heading(tmp_path):
    section = (
        "## chapter1.py\n\n| original | new | change | notes |\n|---|---|---|---|\n"
        "| `foo` | `afts3.constants.EPS` | renamed | n |\n\n"
    )
    p = tmp_path / "m.md"
    p.write_text(section + section)
    with pytest.raises(ValueError, match=r"duplicate section heading.*chapter1\.py"):
        parse(p)


def test_parser_ignores_tables_outside_ported_sections(tmp_path):
    md = (
        "## chapter1.py\n\n| original | new | change | notes |\n|---|---|---|---|\n"
        "| `foo` | `afts3.constants.EPS` | renamed | n |\n\n"
        "## Reverse index\n\n| a | b |\n|---|---|\n| x | y |\n"
    )
    p = tmp_path / "m.md"
    p.write_text(md)
    assert list(parse(p).sections) == ["chapter1.py"]


def test_reverse_index_matches_sections():
    expected: dict[str, set[str]] = {}
    for fname, rows in parse(CHAPTER_MAP).sections.items():
        for r in rows:
            if r.change != "dropped":
                module = module_of(r.new)
                expected.setdefault(module, set()).add(fname.removesuffix(".py"))
    assert reverse_index(CHAPTER_MAP) == expected


def _bug_log_ids(text):
    import re

    summary = text[text.index("## Summary") : text.index("## Entries")]
    table = re.findall(r"^\| ((?:BUG|NOTE|MIG)-\d{3}) \|", summary, re.M)
    entries = re.findall(r"^### ((?:BUG|NOTE|MIG)-\d{3}) - ", text, re.M)
    return table, entries


def _summary_matches_entries(text):
    table, entries = _bug_log_ids(text)
    return (
        bool(table)
        and len(table) == len(set(table))
        and len(entries) == len(set(entries))
        and sorted(table) == sorted(entries)
    )


def test_bug_log_summary_and_entries_match():
    assert _summary_matches_entries(BUG_LOG.read_text())


def test_bug_log_id_check_detects_mismatch():
    ok = (
        "## Summary\n\n| ID | x |\n|---|---|\n| BUG-001 | a |\n\n"
        "## Entries\n\n### BUG-001 - a\n"
    )
    assert _summary_matches_entries(ok)
    assert not _summary_matches_entries(ok + "### NOTE-009 - orphan\n")
    assert not _summary_matches_entries(ok + "### BUG-001 - duplicate\n")
    missing = ok.replace("| BUG-001 | a |\n", "| BUG-001 | a |\n| BUG-002 | b |\n")
    assert not _summary_matches_entries(missing)


_TEST_REF = re.compile(r"`(?:[\w./-]+\.py::)?(test_\w+)(?:\[[^`\]]*\])?`")


def fixed_entry_tests(bug_log_text: str) -> dict[str, set[str]]:
    """Map each ``fixed`` bug-log entry to the test names in its Fix location.

    A test name is a backticked ``test_x``, ``test_x[id]`` or ``path.py::test_x``;
    a bare file name such as ``test_x.py`` is not one.

    AFTS: new
    """
    found: dict[str, set[str]] = {}
    for block in re.split(r"^(?=### BUG-)", bug_log_text, flags=re.M):
        head = re.match(r"### (BUG-\d+)", block)
        if head is None or not re.search(r"^\*\*Resolution:\*\* fixed\b", block, re.M):
            continue
        field = re.search(
            r"^\*\*Fix location:\*\*(.*?)(?=^\*\*[A-Za-z0-9 ]+:\*\*|\Z)",
            block,
            re.M | re.S,
        )
        names = _TEST_REF.findall(field.group(1)) if field else []
        found[head.group(1)] = set(names)
    return found


def _test_function_names() -> set[str]:
    names: set[str] = set()
    for path in (REPO_ROOT / "tests").rglob("*.py"):
        names.update(re.findall(r"^\s*def (test_\w+)\(", path.read_text(), re.M))
    return names


def _unproven_fixed_entries(bug_log_text: str, existing: set[str]) -> list[str]:
    problems = []
    for bug, tests in sorted(fixed_entry_tests(bug_log_text).items()):
        if not tests:
            problems.append(f"{bug}: Fix location names no test")
        problems.extend(
            f"{bug}: {name} is not a test function" for name in sorted(tests - existing)
        )
    return problems


def test_fixed_bug_entries_name_existing_tests():
    entries = fixed_entry_tests(BUG_LOG.read_text())
    assert len(entries) >= 20  # the parser found the entries, not nothing
    assert _unproven_fixed_entries(BUG_LOG.read_text(), _test_function_names()) == []


def test_fixed_entry_check_detects_missing_test():
    log = (
        "### BUG-001 - a\n**Resolution:** fixed\n"
        "**Fix location:** `afts3.x.y`; see `test_x.py`.\n**Test:** `test_x`\n\n"
        "### BUG-002 - b\n**Resolution:** fixed\n"
        "**Fix location:** `afts3.x.z`; tests `test_nowhere` and\n"
        "`test_here[28]`.\n\n"
        "### BUG-003 - c\n**Resolution:** fixed\n"
        "**Fix location:** `tests/unit/f.py::test_here`.\n\n"
        "### BUG-004 - d\n**Resolution:** kept\n**Fix location:** none\n"
    )
    assert fixed_entry_tests(log) == {
        "BUG-001": set(),
        "BUG-002": {"test_nowhere", "test_here"},
        "BUG-003": {"test_here"},
    }
    assert _unproven_fixed_entries(log, {"test_here"}) == [
        "BUG-001: Fix location names no test",
        "BUG-002: test_nowhere is not a test function",
    ]
