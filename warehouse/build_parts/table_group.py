"""The group in which a table stands: the settings of the dbt model or list that builds it (OPER-034).

A trial names its groups in the environment variable WAREHOUSE_VARIABLES, the JSON of the dbt variables it builds
with, for example {"gold_schema": "zz_dev_x"}. Reads files only: no store, no dbt.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
from typing import Any

import yaml

PROJECT = Path(__file__).resolve().parents[1]
PROJECT_NAME = "zohelo"
VARIABLES = "WAREHOUSE_VARIABLES"
SCHEMA = "+schema"
SCHEMA_IN_CONFIG = re.compile(r"\bschema\s*=\s*['\"]([^'\"]+)['\"]")
ALIAS_IN_CONFIG = re.compile(r"\balias\s*=\s*['\"](\w+)['\"]")
VARIABLE = re.compile(r"\{\{\s*var\('(\w+)',\s*'([^']*)'\)\s*\}\}")


class UnknownTable(LookupError):
    """The text is "no table <name>"."""


def table(name: str, project: Path | None = None) -> str:
    """The full name, "<group>.<name>"."""
    return f"{group(name, project)}.{name}"


def group(name: str, project: Path | None = None) -> str:
    """The group ("gold", "gold_stage", "meta", "silver" or a trial's group) of the table `name`."""
    root = PROJECT if project is None else project
    path = builder(name, root)
    if path is None:
        raise UnknownTable(f"no table {name}")
    settings = yaml.safe_load((root / "dbt_project.yml").read_text(encoding="utf-8"))
    value = config_schema(path) or description_schema(path, name) or folder_schema(path, root, settings)
    return resolve(value)


def builder(name: str, root: Path) -> Path | None:
    """The model or seed file that builds the table `name`, None when nothing builds it."""
    candidates = (
        sorted(root.glob("models/**/*.sql")) + sorted(root.glob("models/**/*.py")) + sorted(root.glob("seeds/*.csv"))
    )
    for path in candidates:
        if table_name(path) == name:
            return path
    return None


def table_name(path: Path) -> str:
    """The name dbt gives the file: its alias in config(), else its file name without the suffix."""
    if path.suffix == ".csv":
        return path.stem
    alias = ALIAS_IN_CONFIG.search(path.read_text(encoding="utf-8"))
    return alias.group(1) if alias else path.stem


def config_schema(path: Path) -> str:
    """The "schema" set in config() of the model file, "" when it sets none."""
    if path.suffix == ".csv":
        return ""
    found = SCHEMA_IN_CONFIG.search(path.read_text(encoding="utf-8"))
    return found.group(1) if found else ""


def description_schema(path: Path, name: str) -> str:
    """The "schema" that a description file beside the model gives it, "" when none does."""
    for note in sorted(path.parent.glob("*.yml")):
        for model in (yaml.safe_load(note.read_text(encoding="utf-8")) or {}).get("models", []):
            if model.get("name") == name:
                return str(model.get("config", {}).get("schema", ""))
    return ""


def folder_schema(path: Path, root: Path, settings: dict[str, Any]) -> str:
    """The deepest "+schema" on the way from the project's section down to the folder of the file."""
    parts = path.relative_to(root).parts
    node = settings[parts[0]][PROJECT_NAME]
    found = str(node.get(SCHEMA, ""))
    for part in parts[1:-1]:
        node = node.get(part, {})
        found = str(node.get(SCHEMA, found))
    return found


def resolve(value: str) -> str:
    """The group for a setting: the value itself, or the dbt variable it names, as a trial sets it."""
    found = VARIABLE.fullmatch(value)
    if not found:
        return value
    variable, default = found.groups()
    variables: dict[str, Any] = json.loads(os.environ.get(VARIABLES) or "{}")
    return str(variables.get(variable, default))
