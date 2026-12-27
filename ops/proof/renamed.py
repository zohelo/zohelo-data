"""Proves that a table of Gold gets another name and stays the same: for the issues that rename lists and events.

    from ops.proof.renamed import Renamed, prove

    raise SystemExit(prove("FACTS-019", RENAMED, READS, results=RESULTS))

The clean tables of `reads` are filled with three made-up rows each, the models are built in the temporary store under
their new names, and the rows are compared with the made-up ones. Beside them the tables stand under their old names,
and the weekly step that lists unused tables (ops/retire_tables.py) has to name them and to delete none.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import json
import re
from typing import Any

from ops.proof.cases import Cases
from ops.proof.filled import fill
from ops.proof.store import ROOT, Store

ROWS = 3
PROGRAMS = {".py", ".sql", ".ts", ".tsx", ".mjs", ".json", ".csv"}
FOLDERS = ("ingestion", "ops", "portal", "warehouse")
PASSED_OVER = {"node_modules", "target", "dist", "proof"}
COMMENT = re.compile(r"\{#.*?#\}|--[^\n]*", re.S)
AREAS = "source_system, source_code, geography_key, matched flag"


@dataclass(frozen=True)
class Renamed:
    """One model: the name of its file (and of its table until now), the new name, its columns as they are today."""

    old: str
    new: str
    columns: str
    meta: Mapping[str, Any]


def made_up(words: str, given: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Three rows for these columns, all different. `given` names the value of a column, or a list with one per row."""
    rows: list[dict[str, Any]] = []
    for number in range(1, ROWS + 1):
        row: dict[str, Any] = {}
        for part in words.split(","):
            name, _, word = part.strip().partition(" ")
            value = given[name] if name in given else _value(word, name, number)
            row[name] = value[number - 1] if isinstance(value, list) and name in given else value
        rows.append(row)
    return rows


def _value(word: str, name: str, number: int) -> Any:
    day = date(2026, 1, 1) + timedelta(days=number)
    values = {
        "int": number,
        "long": number,
        "number": number + 0.5,
        "date": day,
        "time": datetime(day.year, day.month, day.day, 12),
        "flag": number == 1,
        "texts": [f"{name} {number}"],
        "bytes": None,
    }
    return values.get(word, f"{name} {number}")


def readers(tables: list[Renamed]) -> list[str]:
    """Program files that read one of the tables under its old name; comments do not count."""
    names = "|".join(table.old for table in tables)
    read = re.compile(rf"\bgold[\"']?\.[\"']?(?:{names})\b")
    found = []
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.suffix not in PROGRAMS or PASSED_OVER & set(path.parts) or not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if read.search(COMMENT.sub("", text) if path.suffix == ".sql" else text):
                found.append(str(path.relative_to(ROOT)))
    return found


class Group:
    """The renamed tables of one issue in the temporary store."""

    def __init__(self, store: Store, tables: list[Renamed], reads: Mapping[str, tuple[str, Mapping[str, Any]]]) -> None:
        self.store, self.tables = store, tables
        self.made = {name: made_up(words, given) for name, (words, given) in reads.items()}
        self.words = {name: words for name, (words, _) in reads.items()}
        self.models: dict[str, dict[str, Any]] = {}

    def build(self) -> str:
        """Fills what the models read, builds them, and names the tables that dbt made."""
        for name, rows in self.made.items():
            fill(self.store, f"silver.{name}", self.words[name], rows)
        fill(self.store, "gold_stage.map_geography", AREAS)
        for table in self.tables:
            fill(self.store, f"gold.{table.old}", "old", [{"old": "row"}])
        self.store.build(*(table.old for table in self.tables))
        nodes = json.loads((ROOT / "warehouse" / "target" / "manifest.json").read_text(encoding="utf-8"))["nodes"]
        self.models = {node["name"]: node for node in nodes.values() if node["resource_type"] == "model"}
        return f"{len(self.tables)} tables"

    def name(self, table: Renamed) -> str:
        """The name of the table in the store."""
        return str(self.models[table.old]["alias"])

    def same(self, table: Renamed) -> str:
        """The name of the table, and whether columns and rows are those of before."""
        name = self.name(table)
        rows = self.store.rows(f"gold.{name}")
        columns = ", ".join(rows[0]) if rows else "none"
        if columns != table.columns:
            return f"{name}, other columns: {columns}"
        read = [self.made[parent] for parent in self.made if self._reads(table, parent)]
        source = max(read, key=lambda part: len(set(part[0]) & set(rows[0])))
        both = [column for column in rows[0] if column in source[0]]
        before, after = (sorted(str([row[column] for column in both]) for row in part) for part in (source, rows))
        return f"{name}, same rows" if before == after else f"{name}, other rows: {after}"

    def _reads(self, table: Renamed, parent: str) -> bool:
        return any(node.endswith(f".{parent}") for node in self.models[table.old]["depends_on"]["nodes"])

    def meta(self, table: Renamed) -> dict[str, Any]:
        """What the model says about its table, for the names that are expected."""
        said = self.models[table.old]["config"]["meta"]
        return {name: said.get(name) for name in table.meta}

    def unread(self) -> str:
        """How many programs read an old name; as long as a table still has it, the question is too early."""
        early = [table.old for table in self.tables if self.name(table) != table.new]
        return f"still called so: {early}" if early else f"{len(readers(self.tables))} readers"

    def unused(self) -> str:
        """Whether the weekly step lists the old tables, and how many of them are gone after it."""
        printed = self.store.program(["python", "-m", "ops.retire_tables"])
        old = [f"gold.{table.old}" for table in self.tables]
        listed = [name for name in old if f'"{name}"' in printed]
        wrong = [f"gold.{table.new}" for table in self.tables if f'"gold.{table.new}"' in printed]
        gone = sum(not self.store.exists(name) for name in old)
        if wrong or listed != old:
            return f"listed: {listed + wrong}, {gone} deleted"
        return f"listed, {gone} deleted"


def prove(
    issue: str, tables: list[Renamed], reads: Mapping[str, tuple[str, Mapping[str, Any]]], results: list[str]
) -> int:
    """All cases of one issue. `results`: the results of the examples, one per table, then readers, then unused."""
    cases = Cases()
    one, two, three = (f"S-{issue}-{number}" for number in (1, 2, 3))
    *names, no_reader, unused = results
    with Store() as store:
        group = Group(store, tables, reads)
        cases.same(one, "the models are built", found=group.build, expected=f"{len(tables)} tables")
        for table, result in zip(tables, names, strict=True):
            cases.same(one, table.old, found=lambda table=table: group.same(table), expected=result)
            cases.same(
                one, f"what {table.old} says", found=lambda table=table: group.meta(table), expected=dict(table.meta)
            )
        cases.same(two, "programs that read an old name", found=group.unread, expected=no_reader)
        cases.same(three, "the weekly step for unused tables", found=group.unused, expected=unused)
    return cases.end()
