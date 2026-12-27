"""The terms of one dataset and area (ACCESS-006): ops/access/terms_exceptions.csv before the terms of the source.

Columns of the list: source_system, dataset, areas, commercial, owner. An empty dataset means every dataset. areas is
empty (every area) or beginnings of codes divided by spaces; with "not " in front the row is about all other areas.
A row about areas counts only when an area is asked for. commercial is "true" or "false"."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from ops.access import terms as terms_module


def _matches(row: dict[str, str], source: str, dataset: str, area: str) -> bool:
    """Check if the exception row matches the query."""
    if row["source_system"].lower() != source.lower():
        return False
    if row["dataset"] and row["dataset"].lower() != dataset.lower():
        return False
    row_areas = row["areas"]
    if not row_areas:
        return True
    if not area:
        return False
    is_not = row_areas.startswith("not ")
    codes = row_areas[4:].split() if is_not else row_areas.split()
    matched = any(area.startswith(code) for code in codes)
    return not matched if is_not else matched


def terms_for(source: str, dataset: str = "", area: str = "", root: Path | None = None) -> dict[str, Any] | None:
    """The terms as ops/access/terms.py gives them, with "commercial" (True or False) and "owner" (the owner of the
    data when it is not the source, else ""). None when the terms of the source are not settled. area is the code of
    the publisher, for example "PL" or "TR"."""
    source_terms = terms_module.of_source(source, root=root)
    if source_terms is None:
        return None
    root_path = root or Path(".")
    path = root_path / "ops/access/terms_exceptions.csv"
    if not path.exists():
        return {**source_terms, "commercial": source_terms["commercial_ok"] == "true", "owner": ""}

    exceptions: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            if _matches(row, source, dataset, area):
                exceptions.append(row)

    commercial = source_terms["commercial_ok"] == "true"
    owner = ""
    for exc in exceptions:
        if exc["commercial"] == "false":
            commercial = False
        if not owner and exc["owner"]:
            owner = exc["owner"]

    return {**source_terms, "commercial": commercial, "owner": owner}


def _strictness(terms: dict[str, Any]) -> int:
    """Return an integer where lower is stricter."""
    if not terms["commercial"]:
        return 0
    if terms.get("share_alike") == "true":
        return 1
    return 2


def strictest(sources: list[str], root: Path | None = None) -> dict[str, Any] | None:
    """The terms of a value made from these sources: the strictest of theirs, as terms_for() gives them. None when the
    terms of one of them are not settled, or without any source."""
    if not sources:
        return None
    all_terms: list[dict[str, Any]] = []
    for source in sources:
        t = terms_for(source, root=root)
        if t is None:
            return None
        all_terms.append(t)
    return min(all_terms, key=_strictness)
