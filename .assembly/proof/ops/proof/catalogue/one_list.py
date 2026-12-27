"""Scenario check of CAT-010: the old way of writing the catalogue goes.

Written by the architect before the code. warehouse/catalog.py loses publish(), publish_skipped() and CATALOG_KEY, the
imports that only they need, and what its first lines say about them. build(), manifest_object() and manifest() stay
word for word: warehouse/publish.py goes on writing review/tables.json with build(). The build itself calls publish() no
more since OPER-014.
"""

from __future__ import annotations

import ast
import importlib
import json
from pathlib import Path
import re
import tempfile
from typing import Any
from unittest import mock

from ops.proof.cases import Cases

PROVES = ["warehouse/catalog.py"]
ROOT = Path(__file__).resolve().parents[3]
PROGRAM = ROOT / "warehouse" / "catalog.py"

# What dbt writes about a project of one source, two tables with a test, and one metric.
MANIFEST: dict[str, Any] = {
    "nodes": {
        "model.z.b": {"resource_type": "model", "schema": "gold", "name": "poc_b", "alias": "b"}
        | {"description": " Table b. ", "columns": {"k": {"description": "Key "}}, "original_file_path": "models/b.sql"}
        | {"depends_on": {"nodes": ["model.z.a"]}},
        "model.z.a": {"resource_type": "model", "schema": "silver", "name": "a", "original_file_path": "models/a.sql"}
        | {"depends_on": {"nodes": ["source.z.s.t"]}},
        "test.z.1": {"resource_type": "test", "name": "unique_b_k", "column_name": "k"}
        | {"test_metadata": {"name": "unique"}, "depends_on": {"nodes": ["model.z.b"]}},
        "test.z.2": {"resource_type": "test", "name": "own_check", "depends_on": {"nodes": ["model.z.b"]}},
    },
    "sources": {
        "source.z.s.t": {"schema": "bronze", "name": "t", "source_name": "s", "description": "Raw."}
        | {"source_meta": {"landing": "x"}}
    },
}
SEMANTIC = {
    "metrics": [{"name": "rate", "label": "Rate", "description": "The rate", "type": "simple", "type_params": {}}],
    "semantic_models": [
        {"name": "facts", "description": "F", "node_relation": {"relation_name": "gold.b"}, "entities": [{"name": "e"}]}
        | {"dimensions": [{"name": "d"}], "measures": [{"name": "m"}]}
    ],
}
BEFORE = {
    "about": "zohelo-data catalog: Bronze sources, Silver/Gold tables with columns, tests and lineage; "
    "MetricFlow metrics.",
    "counts": {"sources": 1, "tables": 2, "metrics": 1},
    "sources": [
        {"id": "source.z.s.t", "table": "bronze.t", "source_system": "s", "description": "Raw."}
        | {"meta": {"landing": "x"}, "downstream": ["model.z.a"]}
    ],
    "tables": [
        {"id": "model.z.a", "table": "silver.a", "layer": "silver", "description": "", "columns": []}
        | {"upstream": ["source.z.s.t"], "tests": [], "path": "models/a.sql", "downstream": ["model.z.b"]},
        {"id": "model.z.b", "table": "gold.b", "layer": "gold", "description": "Table b."}
        | {"columns": [{"name": "k", "description": "Key"}], "upstream": ["model.z.a"], "path": "models/b.sql"}
        | {"tests": ["own_check", "unique(k)"], "downstream": []},
    ],
    "semantic_models": [
        {"name": "facts", "description": "F", "model": "gold.b", "entities": ["e"], "dimensions": ["d"]}
        | {"measures": ["m"]}
    ],
    "metrics": [
        {
            "name": "rate",
            "label": "Rate",
            "description": "The rate",
            "type": "simple",
            "type_params": {},
            "filter": None,
        }
    ],
}


def search() -> str:
    """How often the two words stand in the program."""
    return f"{len(re.findall('_portal_catalog|put_object', PROGRAM.read_text(encoding='utf-8')))} matches"


def names() -> list[str]:
    """The functions and the names in capitals of the program."""
    found = []
    for part in ast.parse(PROGRAM.read_text(encoding="utf-8")).body:
        if isinstance(part, ast.FunctionDef):
            found.append(part.name)
        elif isinstance(part, ast.Assign) and isinstance(part.targets[0], ast.Name):
            found.append(part.targets[0].id)
    return found


def differences() -> str:
    """The answer of build() for the small project against the answer of before."""
    module = importlib.import_module("warehouse.catalog")
    folder = Path(tempfile.mkdtemp())
    (folder / "target").mkdir()
    (folder / "target" / "manifest.json").write_text(json.dumps(MANIFEST), encoding="utf-8")
    (folder / "target" / "semantic_manifest.json").write_text(json.dumps(SEMANTIC), encoding="utf-8")
    with mock.patch.object(module, "PROJECT", folder):
        found = module.build()
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00", found.pop("generated_at")):
        return "no time"
    wrong = [name for name in {*found, *BEFORE} if found.get(name) != BEFORE.get(name)]
    return f"{len(wrong)} differences" + "".join(f", {name}: {found.get(name)}" for name in wrong)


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
    """All scenarios of CAT-010."""
    cases = Cases()
    cases.same("S-CAT-010-1", "search", found=search, expected="0 matches")
    cases.same(
        "S-CAT-010-1",
        "what is left of the program",
        found=names,
        expected=["PROJECT", "build", "manifest_object", "manifest"],
    )
    gone = "publish" not in names()  # before the change build() is the same, which proves nothing
    cases.same(
        "S-CAT-010-2",
        "build()",
        found=lambda: differences() if gone else "publish() is still there",
        expected="0 differences",
    )
    cases.same(
        "S-CAT-010-3", "imports", found=lambda: loads() if gone else "publish() is still there", expected="0 errors"
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
