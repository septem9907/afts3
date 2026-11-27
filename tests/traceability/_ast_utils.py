"""AST helpers shared by the traceability tests."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path


def module_name(src: Path, path: Path) -> str:
    rel = path.relative_to(src).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def iter_modules(src: Path) -> Iterator[tuple[str, Path]]:
    for path in sorted((src / "afts3").rglob("*.py")):
        yield module_name(src, path), path


def afts3_imports_in_source(
    mod: str, source: str, is_package: bool = False
) -> list[str]:
    """Absolute dotted names of every afts3 module imported by ``source``."""
    found: list[str] = []
    pkg_parts = mod.split(".") if is_package else mod.split(".")[:-1]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if a.name.split(".")[0] == "afts3"]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg_parts[: len(pkg_parts) - (node.level - 1)]
                target = ".".join(base + ([node.module] if node.module else []))
            else:
                target = node.module or ""
            if target.split(".")[0] != "afts3":
                continue
            found.append(target)
            # `from afts3 import analytics` imports a layer, not just `afts3`
            if target == "afts3":
                found += [f"afts3.{a.name}" for a in node.names]
    return found


def afts3_imports(src: Path) -> Iterator[tuple[str, str]]:
    for mod, path in iter_modules(src):
        is_pkg = path.name == "__init__.py"
        for target in afts3_imports_in_source(mod, path.read_text(), is_pkg):
            yield mod, target


def public_functions_in_source(
    source: str,
) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    """Top-level and class-level public functions (name not starting with ``_``)."""
    out: list = []
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(
            node, ast.FunctionDef | ast.AsyncFunctionDef
        ) and not node.name.startswith("_"):
            out.append(node)
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            out += [
                n
                for n in node.body
                if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
                and not n.name.startswith("_")
            ]
    return out


def public_functions(src: Path, packages: tuple[str, ...]):
    for mod, path in iter_modules(src):
        parts = mod.split(".")
        if len(parts) > 1 and parts[1] in packages:
            for fn in public_functions_in_source(path.read_text()):
                yield mod, fn
