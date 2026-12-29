"""Copies the silver tables of one source to another provider of the same open formats and reads them back there.

Run by hand: python -m ops.runs.other_provider <source>. The other provider is given by OTHER_<name> settings
for each of the four settings that change with the provider. Also finds the Python files that open the storage
or the catalogue themselves, and the files that name the storage address, so that only the known ones do it.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
import json
import os
from pathlib import Path
from typing import Any

from ingestion.common import r2

SETTINGS = (
    "STORAGE_ENDPOINT_URL",
    "STORAGE_WRITE_ACCESS_KEY",
    "STORAGE_WRITE_SECRET_KEY",
    "STORAGE_LAKEHOUSE_CATALOG_URL",
)

KNOWN = {
    "ops/check_credentials.py": "tests other keys: it opens the storage with the read and write keys it checks",
    "warehouse/models/gold_stage/poc_src_dbw.py": "runs inside dbt and takes its address from the settings",
    "warehouse/models/gold_stage/poc_src_dbw_dictionary.py": "runs inside dbt and takes its address from the settings",
    "warehouse/models/gold_stage/poc_src_eurostat.py": "runs inside dbt and takes its address from the settings",
}

EXCLUDED_FOLDERS = (".assembly", ".venv")

# Written in two parts, so that this file does not find its own address.
ADDRESS = "cloudflarestorage" + ".com"

STORE_PARTS = ("ingestion/common/r2.py", "ingestion/common/r2_parts/files.py", "ingestion/common/r2_parts/tables.py")


def opens(call: ast.Call) -> bool:
    """True when a call opens the storage or the catalogue: boto3.client, boto3.resource, load_catalog, RestCatalog."""
    func = call.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    owner = func.value.id if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) else ""
    return (owner == "boto3" and name in ("client", "resource")) or name in ("load_catalog", "RestCatalog")


def opens_store(path: Path) -> bool:
    """True when the code of a Python file (not its comments or texts) opens the storage or the catalogue."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return any(isinstance(node, ast.Call) and opens(node) for node in ast.walk(tree))


def skipped(parts: tuple[str, ...]) -> bool:
    """True for a path inside the proofs or inside a folder that is not the product."""
    return parts[:2] == ("ops", "proof") or any(part in EXCLUDED_FOLDERS for part in parts)


def repository() -> Path:
    """The root of the repository this file belongs to."""
    return Path(__file__).resolve().parents[2]


def knowers(root: Path | None = None) -> list[str]:
    """The Python files that open the storage or the catalogue themselves, as paths from root, sorted."""
    base = repository() if root is None else root
    found = []
    for path in base.rglob("*.py"):
        parts = path.relative_to(base).parts
        if not skipped(parts) and opens_store(path):
            found.append(path.relative_to(base).as_posix())
    return sorted(found)


def addresses(root: Path | None = None) -> list[str]:
    """The Python files outside the proofs and the store parts whose text names the storage address, sorted."""
    base = repository() if root is None else root
    found = []
    for path in base.rglob("*.py"):
        relative = path.relative_to(base)
        name = relative.as_posix()
        if skipped(relative.parts) or name in STORE_PARTS:
            continue
        if ADDRESS in path.read_text(encoding="utf-8"):
            found.append(name)
    return sorted(found)


@contextmanager
def other_settings() -> Iterator[None]:
    """The settings of the other provider while the block runs; the old ones are back afterwards, also after an
    error."""
    other = {name: os.environ[f"OTHER_{name}"] for name in SETTINGS}
    before = {name: os.environ.get(name) for name in SETTINGS}
    os.environ.update(other)
    try:
        yield
    finally:
        for name, value in before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def row_key(row: dict[str, Any]) -> str:
    """A text that is the same for two equal rows."""
    return json.dumps(row, sort_keys=True, default=str)


def same_rows(first: list[dict[str, Any]], second: list[dict[str, Any]]) -> int:
    """How many rows of the first list are found, equal, in the second list."""
    return sum((Counter(map(row_key, first)) & Counter(map(row_key, second))).values())


def copy_table(table: str) -> dict[str, int]:
    """Copies one table to copy_<group> on the other provider and counts the rows read back equal."""
    group, name = table.split(".", 1)
    target = f"copy_{group}.{name}"
    original = r2.catalog().load_table(table).scan().to_arrow()
    with other_settings():
        catalog = r2.catalog()
        catalog.create_namespace_if_not_exists(f"copy_{group}")
        if catalog.table_exists(target):
            catalog.drop_table(target)
        catalog.create_table(target, schema=original.schema).append(original)
        placed = catalog.load_table(target).scan().to_arrow().to_pylist()
    return {"rows": original.num_rows, "equal": same_rows(original.to_pylist(), placed)}


def copy(source: str) -> dict[str, int]:
    """Copies every silver table of a source to the other provider and gives the rows and the equal rows."""
    totals = {"rows": 0, "equal": 0}
    for table in r2.sources()[source]["silver"]:
        part = copy_table(table)
        totals["rows"] += part["rows"]
        totals["equal"] += part["equal"]
    return totals


def missing_settings() -> list[str]:
    """The OTHER_ settings that are not given, by name."""
    return [f"OTHER_{name}" for name in SETTINGS if not os.environ.get(f"OTHER_{name}")]


def main(argv: list[str] | None = None) -> int:
    """Copies one source to the other provider and prints its rows; 1 when a row differs."""
    parser = argparse.ArgumentParser(description="Copy the silver tables of a source to another provider.")
    parser.add_argument("source")
    source = parser.parse_args(argv).source
    absent = missing_settings()
    if absent:
        raise SystemExit("missing: " + ", ".join(absent))
    found = copy(source)
    print(f"{source}: {found['rows']} rows, {found['equal']} equal")
    return 0 if found["equal"] == found["rows"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
