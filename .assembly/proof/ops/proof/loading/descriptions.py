"""Scenario check of LOAD-006: every table says what one row is.

Written by the architect before the code. It reads the descriptions of this repository and runs the rule on small
repositories with a branch. What it relies on:

    ingestion/common/descriptions.py   check_pull_request(root) gives one text for each missing fact of a new table
                                       (OPER-037) and prints "<n> tables, <m> missing", with a line for each table that
                                       has no description at all
    a table      an entry under "tables" of warehouse/models/bronze/*.yml; its name is "<schema>.<name>"
    new          its name stands in no such file at the point where the branch left origin/main, or
                 origin/<GITHUB_BASE_REF> when that name is set
    three facts  the description has the words "One row per" (any case) and "Identified by"; the source it belongs to
                 has "landing" under meta, or the description says "From <place>" at the beginning of a sentence
    the texts    "bronze.x_items: what is one row?", "bronze.x_items: where does it come from?",
                 "bronze.x_items: which columns identify it?"
    The descriptions of the tables that the loaders write are part of this change. After "Identified by" they name at
    least the columns in KEYS below.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
from typing import Any

import yaml

from ops.proof.branch import Branch
from ops.proof.cases import Cases

PROVES = ["warehouse/models/bronze/sources.yml", "ingestion/common/descriptions.py"]
ROOT = Path(__file__).resolve().parents[3]
FOLDER = "warehouse/models/bronze"
KEYS = {
    "dbw_observations": ["entity_id", "indicator_id", "section_id", "period_id", "presentation_id", "year"],
    "biala_lista_taxpayer_hashes": ["taxpayer_status", "list_position"],
    "biala_lista_masks": ["list_position"],
    "opendata_organizations": ["entity", "record_id"],
    "opendata_people": ["entity", "record_id"],
    "opendata_locations": ["entity", "record_id"],
    "gleif_relationships": ["child_lei", "parent_lei", "relationship_type"],
    "gleif_reporting_exceptions": ["lei", "exception_category"],
    "eurostat_observations": ["dataset_id", "freq_code", "unit_code", "geo_code", "time_period", "breakdown_codes"],
    "coverage": ["source", "block_id"],
}
FULL = "One row per item of the list. Identified by item_id."
ALL = [
    "bronze.x_items: what is one row?",
    "bronze.x_items: where does it come from?",
    "bronze.x_items: which columns identify it?",
]


def tables(name: str, description: str | None, *, landing: bool = True) -> str:
    """The file of one source with one table."""
    table = {"name": name} | ({"description": description} if description is not None else {})
    source: dict[str, Any] = {"name": "x", "schema": "bronze", "tables": [table]}
    if landing:
        source["meta"] = {"landing": "01_landing/x/"}
    return yaml.safe_dump({"version": 2, "sources": [source]}, sort_keys=False)


def run(changes: dict[str, str]) -> tuple[list[str], list[str]]:
    """The refusals and the printed lines for a branch with these files; the main branch has one old table."""
    rule = importlib.import_module("ingestion.common.descriptions").check_pull_request
    printed = io.StringIO()
    with Branch({f"{FOLDER}/old.yml": tables("old_items", None)}) as branch:
        for name, text in changes.items():
            branch.write(f"{FOLDER}/{name}", text)
        with contextlib.redirect_stdout(printed):
            faults = rule(branch.root)
    return faults, [line.strip() for line in printed.getvalue().splitlines()]


def new(description: str | None, *, landing: bool = True) -> list[str]:
    """What is refused in a new table with this description."""
    return run({"x.yml": tables("x_items", description, landing=landing)})[0]


def texts() -> dict[str, str]:
    """The descriptions of the tables that the loaders write."""
    sources = yaml.safe_load((ROOT / FOLDER / "sources.yml").read_text(encoding="utf-8"))["sources"]
    return {t["name"]: " ".join(str(t.get("description", "")).split()) for s in sources for t in s["tables"]}


def says(name: str, sentence: str) -> str:
    """The sentence when the description of the table holds it, else the description."""
    return f'"{sentence}"' if sentence in texts()[name] else texts()[name]


def ten() -> str:
    """The ten tables and what they lack."""
    lacking = []
    for name, keys in KEYS.items():
        text = texts()[name]
        columns = text.partition("Identified by ")[2].partition(".")[0].replace("`", "").replace(",", " ").split()
        if "One row per " not in text or not set(keys) <= set(columns):
            lacking.append(name)
    return f"{len(KEYS) - len(lacking)} of {len(KEYS)}" + (f", not {', '.join(lacking)}" if lacking else "")


def count() -> str:
    """What the script counts in this repository."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        importlib.import_module("ingestion.common.descriptions").check_pull_request(ROOT)
    total = sum(
        len(source["tables"])
        for file in (ROOT / FOLDER).glob("*.yml")
        for source in yaml.safe_load(file.read_text(encoding="utf-8")).get("sources", [])
    )
    number, _, missing = printed.getvalue().splitlines()[0].partition(" tables, ")
    return missing if number == str(total) else f"{number} of {total} tables counted"


def old_ones() -> str:
    """An old table without a description is counted and named, but not refused."""
    faults, lines = run({"other.yml": tables("y_items", FULL)})
    named = [line for line in lines if "old_items" in line]
    return f"{lines[0]}, {len(named)} named, {len(faults)} refused"


def main() -> int:
    """All scenarios of LOAD-006."""
    cases = Cases()
    cases.same(
        "S-LOAD-006-1",
        'bronze.x_items without "one row"',
        found=lambda: f"refused: {'; '.join(new('Items of the list. Identified by item_id.'))}",
        expected="refused: bronze.x_items: what is one row?",
    )
    for words, description, landing, expected in (
        ("without its columns", "One row per item of the list.", True, ALL[2:]),
        ("without its place", FULL, False, ALL[1:2]),
        ("with its place in the text", f"{FULL} From the page of x.", False, []),
        ("without a description", None, False, ALL),
        ("with the three facts", FULL, True, []),
    ):
        cases.same(
            "S-LOAD-006-1",
            f"a new table {words}",
            found=lambda description=description, landing=landing: new(description, landing=landing),
            expected=expected,
        )
    moved = {"old.yml": "version: 2\nsources: []\n", "moved.yml": tables("old_items", None)}
    cases.same("S-LOAD-006-1", "an old table in another file", found=lambda: run(moved)[0], expected=[])
    cases.same(
        "S-LOAD-006-2",
        "dbw_observations",
        found=lambda: says("dbw_observations", "One row per indicator, section, area and period"),
        expected='"One row per indicator, section, area and period"',
    )
    cases.same("S-LOAD-006-2", "the ten tables", found=ten, expected="10 of 10")
    cases.same("S-LOAD-006-3", "all", found=count, expected="0 missing")
    cases.same("S-LOAD-006-3", "an old one", found=old_ones, expected="2 tables, 1 missing, 1 named, 0 refused")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
