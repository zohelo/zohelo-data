"""Descriptions of the Bronze tables: a new table says what one row is, where it comes from and what identifies it.

The rule of LOAD-006, started by ops/runs/find_rules.py at every check of a pull request. A table is new when its name
stands in no bronze file at the point where the branch left the base branch.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
from typing import Any

import yaml

FOLDER = "warehouse/models/bronze"
WHAT = "what is one row?"
WHERE = "where does it come from?"
WHICH = "which columns identify it?"


def _git(root: Path, *args: str) -> str:
    """The standard output of git with these arguments in the folder root; a git that stops stops the check."""
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, encoding="utf-8", check=True)
    return done.stdout


def _text(entry: dict[str, Any]) -> str:
    """The description of the table with its whitespace joined to single spaces; empty when there is none."""
    description = entry["description"]
    return " ".join(description.split()) if isinstance(description, str) else ""


def _source_tables(source: dict[str, Any]) -> list[dict[str, Any]]:
    """The tables of one source, each named "<schema>.<name>", with its description and whether its meta has landing."""
    meta = source.get("meta")
    landing = isinstance(meta, dict) and bool(meta.get("landing"))
    tables = source.get("tables") or []
    return [
        {"name": f"{source['schema']}.{table['name']}", "description": table.get("description"), "landing": landing}
        for table in tables
    ]


def _entries(text: str) -> list[dict[str, Any]]:
    """The tables of one bronze file; a file without sources has none."""
    document = yaml.safe_load(text)
    sources = document.get("sources") if isinstance(document, dict) else None
    return [entry for source in sources or [] for entry in _source_tables(source)]


def _current(root: Path) -> list[dict[str, Any]]:
    """The tables of the bronze files of the branch, in the order of their file names."""
    files = sorted((root / FOLDER).glob("*.yml"))
    return [entry for file in files for entry in _entries(file.read_text(encoding="utf-8"))]


def _base_names(root: Path) -> set[str]:
    """The names of the tables in the bronze files where the branch left the base branch."""
    base = os.environ.get("GITHUB_BASE_REF")
    fork = _git(root, "merge-base", "HEAD", f"origin/{base or 'main'}").strip()
    paths = _git(root, "ls-tree", "-r", "--name-only", fork, "--", FOLDER).splitlines()
    names: set[str] = set()
    for path in paths:
        if path.endswith(".yml"):
            names.update(entry["name"] for entry in _entries(_git(root, "show", f"{fork}:{path}")))
    return names


def _missing(entry: dict[str, Any]) -> list[str]:
    """The texts of the facts that a new table lacks, as "<table>: <question>"."""
    text = _text(entry)
    facts: list[str] = []
    if not re.search(r"one row per", text, re.IGNORECASE):
        facts.append(WHAT)
    if not entry["landing"] and not re.search(r"(^|[.!?] )From ", text):
        facts.append(WHERE)
    if not re.search(r"identified by", text, re.IGNORECASE):
        facts.append(WHICH)
    return [f"{entry['name']}: {fact}" for fact in facts]


def check_pull_request(root: Path) -> list[str]:
    """Every missing fact of every new table as "<table>: <question>"; the count and the tables without text are
    printed."""
    entries = _current(root)
    silent = [entry["name"] for entry in entries if not _text(entry)]
    print(f"{len(entries)} tables, {len(silent)} missing")
    for name in silent:
        print(f"{name}: no description")
    known = _base_names(root)
    return [fault for entry in entries if entry["name"] not in known for fault in _missing(entry)]
