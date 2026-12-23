import re

from tests.conftest import REPO_ROOT

PARITY_LOG = REPO_ROOT / "docs" / "parity-log.md"
CLASSES = {
    "convention",
    "design difference",
    "bug in AFTS3",
    "bug in pysystemtrade",
    "open",
}
RESOLUTIONS = {"configured away", "tolerated", "fixed in AFTS3", "kept"}
FIELDS = {"Stage / case", "Symptom", "Cause", "Class", "Resolution", "Effect"}
_TEST_REF = re.compile(r"`(?:[\w./-]+\.py::)?(test_\w+)(?:\[[^`\]]*\])?`")


def parity_entries(text: str) -> dict[str, dict[str, str]]:
    """Map each ``### PST-NNN - title`` entry to its ``**Field:**`` texts.

    AFTS: new
    """
    entries: dict[str, dict[str, str]] = {}
    for block in re.split(r"^(?=### PST-)", text, flags=re.M):
        head = re.match(r"### (PST-\d{3}) - ", block)
        if head is None:
            continue
        fields = {
            m.group(1): m.group(2).strip()
            for m in re.finditer(
                r"^\*\*([^*:]+):\*\*(.*?)(?=^\*\*[^*:]+:\*\*|\Z)",
                block,
                re.M | re.S,
            )
        }
        entries[head.group(1)] = fields
    return entries


def _keyword(value: str, allowed: set[str]) -> str | None:
    for word in sorted(allowed, key=len, reverse=True):
        if re.match(rf"{re.escape(word)}(?!\w)", value):
            return word
    return None


def parity_summary(text: str) -> dict[str, tuple[str, str, str]]:
    """Rows of the summary table: ID to (stage / case, class, resolution)."""
    summary = text[text.index("## Summary") : text.index("## Entries")]
    rows = re.findall(r"^\| (PST-\d{3}) \| (.*?) \| (.*?) \| (.*?) \|$", summary, re.M)
    return {r[0]: (r[1], r[2], r[3]) for r in rows}


def _summary_problems(text: str) -> list[str]:
    summary_ids = re.findall(
        r"^\| (PST-\d{3}) \|",
        text[text.index("## Summary") : text.index("## Entries")],
        re.M,
    )
    entry_ids = re.findall(r"^### (PST-\d{3}) - ", text, re.M)
    problems = []
    if not summary_ids:
        problems.append("summary table has no rows")
    if len(summary_ids) != len(set(summary_ids)):
        problems.append("duplicate summary row")
    if len(entry_ids) != len(set(entry_ids)):
        problems.append("duplicate entry")
    if sorted(summary_ids) != sorted(entry_ids):
        problems.append(f"summary {sorted(summary_ids)} != entries {sorted(entry_ids)}")
        return problems
    summary, entries = parity_summary(text), parity_entries(text)
    for pid, (stage, cls, res) in summary.items():
        entry = entries[pid]
        if stage != entry.get("Stage / case"):
            problems.append(f"{pid}: stage / case differs from its entry")
        if cls != entry.get("Class"):
            problems.append(f"{pid}: class differs from its entry")
        if res != _keyword(entry.get("Resolution", ""), RESOLUTIONS):
            problems.append(f"{pid}: resolution differs from its entry")
    return problems


def _validity_problems(text: str) -> list[str]:
    problems = []
    entries = parity_entries(text)
    if not entries:
        return ["no entries"]
    for pid, fields in entries.items():
        for name in sorted(FIELDS - set(fields)):
            problems.append(f"{pid}: missing field {name}")
        for name in sorted(FIELDS & set(fields)):
            if not fields[name]:
                problems.append(f"{pid}: empty field {name}")
        if fields.get("Class") not in CLASSES:
            problems.append(f"{pid}: invalid class {fields.get('Class')!r}")
        if _keyword(fields.get("Resolution", ""), RESOLUTIONS) is None:
            problems.append(f"{pid}: invalid resolution")
    return problems


def _test_function_names() -> set[str]:
    names: set[str] = set()
    for path in (REPO_ROOT / "tests").rglob("*.py"):
        names.update(re.findall(r"^\s*def (test_\w+)\(", path.read_text(), re.M))
    return names


def _unproven_fixed_entries(text: str, existing: set[str]) -> list[str]:
    problems = []
    for pid, fields in sorted(parity_entries(text).items()):
        resolution = fields.get("Resolution", "")
        if _keyword(resolution, RESOLUTIONS) != "fixed in AFTS3":
            continue
        tests = set(_TEST_REF.findall(resolution))
        if not tests:
            problems.append(f"{pid}: Resolution names no test")
        problems.extend(
            f"{pid}: {name} is not a test function" for name in sorted(tests - existing)
        )
    return problems


def test_parity_summary_matches_entries():
    assert _summary_problems(PARITY_LOG.read_text()) == []
    assert {"PST-001", "PST-002", "PST-003"} <= set(
        parity_entries(PARITY_LOG.read_text())
    )


def test_parity_summary_check_detects_mismatch():
    text = PARITY_LOG.read_text()
    assert _summary_problems(text) == []
    row = re.search(r"^\| PST-003 \|.*\n", text, re.M)
    assert row
    assert _summary_problems(text.replace(row.group(0), "")) != []
    assert _summary_problems(text + "\n### PST-009 - orphan\n") != []
    assert _summary_problems(text + "\n### PST-001 - duplicate\n") != []
    assert _summary_problems(text.replace("| PST-001 |", "| PST-001 | x |", 1)) != []
    assert (
        _summary_problems(
            re.sub(r"^(\| PST-002 \| .*? \| )convention", r"\1open", text, flags=re.M)
        )
        != []
    )


def test_parity_entries_have_valid_class_and_resolution():
    assert _validity_problems(PARITY_LOG.read_text()) == []


def test_parity_validity_check_detects_bad_values():
    entry = (
        "### PST-001 - t\n**Stage / case:** a\n**Symptom:** s\n**Cause:** c\n"
        "**Class:** convention\n**Resolution:** tolerated\n**Effect:** e\n"
    )
    assert _validity_problems(entry) == []
    bad_class = entry.replace("convention", "feature")
    assert _validity_problems(bad_class) == ["PST-001: invalid class 'feature'"]
    bad_res = entry.replace("tolerated", "ignored")
    assert _validity_problems(bad_res) == ["PST-001: invalid resolution"]
    no_effect = entry.replace("**Effect:** e\n", "")
    assert _validity_problems(no_effect) == ["PST-001: missing field Effect"]
    empty = entry.replace("**Cause:** c", "**Cause:**")
    assert _validity_problems(empty) == ["PST-001: empty field Cause"]
    assert _validity_problems("no entries here") == ["no entries"]


def test_fixed_parity_entries_name_existing_tests():
    assert _unproven_fixed_entries(PARITY_LOG.read_text(), _test_function_names()) == []


def test_fixed_parity_check_detects_missing_test():
    log = (
        "### PST-001 - a\n**Resolution:** fixed in AFTS3\n**Effect:** none\n\n"
        "### PST-002 - b\n**Resolution:** fixed in AFTS3 by `test_nowhere`\n\n"
        "### PST-003 - c\n**Resolution:** fixed in AFTS3 "
        "(`tests/u/f.py::test_here`)\n\n"
        "### PST-004 - d\n**Resolution:** kept\n"
    )
    assert _unproven_fixed_entries(log, {"test_here"}) == [
        "PST-001: Resolution names no test",
        "PST-002: test_nowhere is not a test function",
    ]
