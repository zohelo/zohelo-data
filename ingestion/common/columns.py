"""Compares the declared columns of a file with the columns the file has, and lists the programs that compare columns by
themselves."""

from __future__ import annotations

import ast
import os
import pathlib
from pathlib import Path
import subprocess

FIELD_WORDS = ("header", "column", "field")


def difference(declared: list[str], found: list[str]) -> str:
    """The words that tell how the found columns differ from the declared ones; empty when they are the same."""
    missing = [name for name in declared if name not in found]
    new = [name for name in found if name not in declared]
    if not missing and not new:
        return "same columns, other order" if declared != found else ""
    if not missing:
        return f"only new columns: {', '.join(new)}"
    parts = [f"missing: {', '.join(missing)}"]
    if new:
        parts.append(f"new: {', '.join(new)}")
    return "; ".join(parts)


def check_pull_request(root: Path) -> list[str]:
    """The refusals of the changed programs under ingestion/to_bronze that compare columns by themselves."""
    names = _comparing(root)
    print(f"{len(names)} programs compare columns by themselves")
    for name in names:
        print(name)
    changed = _changed(root)
    return [
        f"{name} compares columns by itself and is changed in this pull request" for name in names if name in changed
    ]


def _comparing(root: Path) -> list[str]:
    """The paths from the root of the programs under ingestion/to_bronze that compare columns by themselves."""
    found: list[str] = []
    for path in sorted(pathlib.Path(root / "ingestion/to_bronze").rglob("*.py")):
        if _compares_itself(path.read_text(encoding="utf-8")):
            found.append(path.relative_to(root).as_posix())
    return found


def _compares_itself(text: str) -> bool:
    """True when an if compares a name with a field word in it and raises an error below it."""
    for node in ast.walk(ast.parse(text)):
        if (
            isinstance(node, ast.If)
            and _compares_field(node.test)
            and any(isinstance(inner, ast.Raise) for statement in node.body for inner in ast.walk(statement))
        ):
            return True
    return False


def _compares_field(test: ast.expr) -> bool:
    """True when the test is a comparison and one of the names it uses has a field word in it."""
    if not isinstance(test, ast.Compare):
        return False
    return any(_has_field_word(part) for part in [test.left, *test.comparators])


def _has_field_word(part: ast.expr) -> bool:
    """True when a name used in the part has a field word in it, in any case."""
    names = [node.id for node in ast.walk(part) if isinstance(node, ast.Name)]
    return any(word in name.lower() for name in names for word in FIELD_WORDS)


def _changed(root: Path) -> set[str]:
    """The paths that differ from the base branch of the pull request."""
    base = f"origin/{os.environ.get('GITHUB_BASE_REF') or 'main'}"
    done = subprocess.run(
        ["git", "diff", "--name-only", base, "HEAD"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return set(done.stdout.split())
