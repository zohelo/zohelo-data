"""Scenario check of CAT-022: the old way of writing the catalogue goes.

Written by the architect before the code. warehouse/catalog.py loses publish(), publish_skipped() and CATALOG_KEY, the
imports that only they need, and what its first lines say about them. build(), manifest_object() and manifest() stay
word for word: warehouse/publish.py goes on writing review/tables.json with build(). The build itself calls publish() no
more since OPER-014.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path
import re

from ops.proof.cases import Cases

PROVES = ["warehouse/catalog.py"]
ROOT = Path(__file__).resolve().parents[3]
PROGRAM = ROOT / "warehouse" / "catalog.py"


def names() -> list[str]:
    """The functions and the names in capitals of the program."""
    found = []
    for part in ast.parse(PROGRAM.read_text(encoding="utf-8")).body:
        if isinstance(part, ast.FunctionDef):
            found.append(part.name)
        elif isinstance(part, ast.Assign) and isinstance(part.targets[0], ast.Name):
            found.append(part.targets[0].id)
    return found


def loads() -> str:
    """Every program that imports the file is loaded, and every name it takes from it is looked up."""
    program = importlib.import_module("warehouse.catalog")
    errors, readers = [], 0
    for folder in ("ingestion", "ops", "warehouse"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            name = path.relative_to(ROOT).with_suffix("").as_posix().replace("/", ".")
            text = path.read_text(encoding="utf-8")
            if name.startswith("ops.proof") or not re.search(r"warehouse(\.| import .*\b)catalog\b", text):
                continue
            aliases: set[str] = set()
            for part in ast.walk(ast.parse(text)):
                if isinstance(part, ast.ImportFrom) and part.module == "warehouse":
                    aliases |= {one.asname or one.name for one in part.names if one.name == "catalog"}
            if not aliases:
                continue
            readers += 1
            importlib.import_module(name)
            taken = {
                part.attr
                for part in ast.walk(ast.parse(text))
                if isinstance(part, ast.Attribute) and isinstance(part.value, ast.Name) and part.value.id in aliases
            }
            errors += [f"{name}: {one}" for one in sorted(taken) if not hasattr(program, one)]
    return f"{len(errors)} errors" + "".join(f", {error}" for error in errors) if readers else "no program found"


def main() -> int:
    """All scenarios of CAT-022."""
    cases = Cases()
    gone = "publish" not in names()  # before the change build() is the same, which proves nothing
    cases.same(
        "S-CAT-022-3", "imports", found=lambda: loads() if gone else "publish() is still there", expected="0 errors"
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
