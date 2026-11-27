"""Parse ``docs/chapter-map.md`` and inspect original scripts."""

from __future__ import annotations

import ast
import importlib
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Row:
    original: str
    new: str
    change: str
    notes: str


@dataclass
class ChapterMap:
    sections: dict[str, list[Row]] = field(default_factory=dict)
    not_yet_ported: list[str] = field(default_factory=list)


NOT_YET = "Not yet ported"


def _cell(text: str) -> str:
    return text.strip().strip("`").strip()


def parse(path: Path) -> ChapterMap:
    """Parse ``## file.py`` tables and the ``## Not yet ported`` list."""
    cmap = ChapterMap()
    current: str | None = None
    for line in path.read_text().splitlines():
        if line.startswith("## "):
            heading = line[3:].strip()
            # Only ``## <file>.py`` and ``## Not yet ported`` are parsed; other
            # sections (e.g. the reverse index) are free-form documentation.
            current = heading if heading == NOT_YET or heading.endswith(".py") else None
            if current is not None and current != NOT_YET:
                if current in cmap.sections:
                    raise ValueError(
                        f"{path.name}: duplicate section heading {current!r}"
                    )
                cmap.sections[current] = []
            continue
        if current is None:
            continue
        stripped = line.strip()
        if current == NOT_YET:
            m = re.match(r"^[-*]\s+`?([\w.]+\.py)`?\s*$", stripped)
            if m:
                cmap.not_yet_ported.append(m.group(1))
        elif stripped.startswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if cells[0] == "original" or set(cells[0]) <= set("-: "):
                continue
            if len(cells) != 4:
                raise ValueError(
                    f"{path.name} section {current!r}: malformed table row "
                    f"(expected 4 cells, got {len(cells)}): {stripped!r}"
                )
            cmap.sections[current].append(Row(*(_cell(c) for c in cells)))
    return cmap


def reverse_index(path: Path) -> dict[str, set[str]]:
    """Parse the ``## Reverse index`` table: new module -> original file stems."""
    index: dict[str, set[str]] = {}
    inside = False
    for line in path.read_text().splitlines():
        if line.startswith("## "):
            inside = line.startswith("## Reverse index")
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not inside or not line.startswith("|") or len(cells) != 2:
            continue
        if cells[0] == "new module" or set(cells[0]) <= set("-: "):
            continue
        index[_cell(cells[0])] = {f.strip() for f in cells[1].split(",")}
    return index


def module_of(dotted: str) -> str:
    """Longest importable module prefix of a dotted path."""
    parts = dotted.split(".")
    for i in range(len(parts), 0, -1):
        name = ".".join(parts[:i])
        try:
            importlib.import_module(name)
        except ModuleNotFoundError:
            continue
        return name
    raise ImportError(f"cannot resolve {dotted}")


def top_level_symbols(path: Path) -> set[str]:
    """Names of top-level functions, classes and assigned constants in a script."""
    names: set[str] = set()
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                names.update(n.id for n in ast.walk(t) if isinstance(n, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def resolve_dotted(dotted: str) -> object:
    """Import the longest module prefix of ``dotted`` then getattr the rest."""
    parts = dotted.split(".")
    for i in range(len(parts), 0, -1):
        try:
            obj = importlib.import_module(".".join(parts[:i]))
        except ModuleNotFoundError:
            continue
        for attr in parts[i:]:
            obj = getattr(obj, attr)
        return obj
    raise ImportError(f"cannot resolve {dotted}")
