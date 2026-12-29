"""The permissions still to be asked for, as one list (SRC-007). It only reads: nothing is sent from here."""

from __future__ import annotations

import csv
from datetime import date
import os
from pathlib import Path
from typing import Any

import yaml

from ingestion.common import register

ROOT = Path(__file__).resolve().parents[2]
PERMISSIONS = Path("ingestion") / "common" / "permissions.yaml"  # relative to the repository root
SOURCES = Path("warehouse") / "seed_rows" / "source"
HEAD = "| source | publisher | use | question | page | asked | answer |"
RULE = "|---|---|---|---|---|---|---|"


def _raw(root: Path) -> list[dict[str, Any]]:
    """The entries of permissions.yaml as they are written."""
    return yaml.safe_load((root / PERMISSIONS).read_text(encoding="utf-8")) or []


def _register(root: Path, ident: str) -> dict[str, Any] | None:
    """The register entry with id ident, or None when there is no such file."""
    file = register.path(ident, root)
    if not file.is_file():
        return None
    return yaml.safe_load(file.read_text(encoding="utf-8"))


def _source(root: Path, ident: str) -> str:
    """The source_system of the register entry ident, else the id itself."""
    entry = _register(root, ident)
    if entry is not None and "source_system" in entry:
        return str(entry["source_system"])
    return ident


def _publishers(root: Path, ids: list[str]) -> str:
    """The providers of the register entries, each once, joined by ", "."""
    names = []
    for ident in ids:
        entry = _register(root, ident)
        if entry is not None and "provider" in entry:
            names.append(str(entry["provider"]))
    return ", ".join(dict.fromkeys(names))


def _day(value: Any) -> str:
    """The day the question was sent as 2027-01-05, or "not asked yet"."""
    if value is None:
        return "not asked yet"
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _line(root: Path, entry: dict[str, Any]) -> dict[str, Any]:
    """One entry of the list as its row: sources, publisher, the fields, asked and answer as words."""
    ids = [str(ident) for ident in entry["register"]]
    answer = entry["answer"]
    return {
        "sources": [_source(root, ident) for ident in ids],
        "publisher": _publishers(root, ids),
        "use": entry["use"],
        "question": entry["question"],
        "page": entry["page"],
        "asked": _day(entry["asked"]),
        "answer": "" if answer is None else str(answer),
    }


def lines(root: Path) -> list[dict[str, Any]]:
    """Every entry of the list in its order, with sources, publisher, use, question, page, asked and answer."""
    return [_line(root, entry) for entry in _raw(root)]


def _rows(file: Path) -> list[dict[str, str]]:
    """The rows of a CSV file as dicts keyed by its header."""
    with file.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _terms_written(root: Path, ids: list[str]) -> bool:
    """True when a row of the list of sources for one of ids has its licence written."""
    rows = [row for file in sorted((root / SOURCES).glob("*.csv")) for row in _rows(file) if row["register_id"] in ids]
    return any(row["licence_key"] != "unresolved" for row in rows)


def _waiting_faults(root: Path, raw: list[dict[str, Any]]) -> list[str]:
    """The sources that wait for a permission and have no entry on the list."""
    listed = {str(ident) for entry in raw for ident in entry["register"]}
    faults = []
    for file in register.files(root):
        entry = yaml.safe_load(file.read_text(encoding="utf-8"))
        if "waits_for" in entry and entry["waits_for"] == "permission" and str(entry["id"]) not in listed:
            name = str(entry["source_system"]) if "source_system" in entry else str(entry["id"])
            faults.append(f"{name} waits for a permission and is not on the list")
    return faults


def _entry_faults(root: Path, entry: dict[str, Any]) -> list[str]:
    """The faults of one entry of the list, each as "<source>: <text>"; an unknown id as "<id>: not in the register"."""
    line = _line(root, entry)
    ids = [str(ident) for ident in entry["register"]]
    missing = [f"{ident}: not in the register" for ident in ids if _register(root, ident) is None]
    name = ", ".join(line["sources"])
    page = str(line["page"] or "")
    answer = line["answer"]
    texts = []
    if not line["question"]:
        texts.append("no question")
    if not line["use"]:
        texts.append("no use")
    if not page.startswith("https://"):
        texts.append("no page")
    if answer and line["asked"] == "not asked yet":
        texts.append("an answer without the day it was asked")
    if answer and not answer.startswith(("no", "No")) and not _terms_written(root, ids):
        texts.append("write the answer into the list of terms")
    return missing + [f"{name}: {text}" for text in texts]


def check_pull_request(root: Path) -> list[str]:
    """One text per fault of the list and the register; "<source>: <text>" as in lines()."""
    raw = _raw(root)
    faults = _waiting_faults(root, raw)
    for entry in raw:
        faults.extend(_entry_faults(root, entry))
    return faults


def _row(line: dict[str, Any]) -> str:
    """One line of the table: the fields of the entry between pipes."""
    cells = [
        ", ".join(line["sources"]),
        line["publisher"],
        line["use"],
        line["question"],
        line["page"],
        line["asked"],
        line["answer"],
    ]
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


def main() -> int:
    """Prints the list as a table and adds it to the summary of the run."""
    table = [HEAD, RULE, *(_row(line) for line in lines(ROOT))]
    print("\n".join(table))
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write("\n".join(table) + "\n")
    return 0
