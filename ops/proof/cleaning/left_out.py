"""Scenario check of CLEAN-002: rows left out are counted by reason.

Written by the architect before the code. The form of the description and the words are agreed in
.assembly/agreed/warehouse/clean_rules/left_out.py and .assembly/agreed/warehouse/macros/rules/cleaning/left_out.sql.
What it relies on:

    OPER-030   the build of a table by dbt asks every macro before_replace__<name> and ends with the reasons
    LOAD-013   a "no" of the function before_replace refuses the part of one file and the old part stays; that is
               proven there, here the function gives the answer
"""

from __future__ import annotations

from collections.abc import Callable
import importlib
from pathlib import Path
import tempfile
from typing import Any
from unittest import mock

import duckdb
import yaml

from ops.proof.cases import Cases
from ops.proof.models import Models, once
from ops.proof.store import Store

PROVES = ["warehouse/clean_rules/left_out.py", "warehouse/macros/rules/cleaning/left_out.sql"]
OLD = "select 'old' as area, 1 as period"
NO_PERIOD = {"no period": "period is null"}
TOTALS = {"left_out_limit": 5, "reason": "totals of the publisher"}
TWO = {"no period": "period is null", "a total": "area in ('T', 'A0')", "a note": "area = 'N'"}

# name of the table: the rows of its input without a period, those of the area T, and its description
TABLES: dict[str, tuple[int, int, dict[str, Any]]] = {
    "sixty": (60, 0, {"reasons": NO_PERIOD}),
    "hundred": (100, 0, {"reasons": NO_PERIOD}),
    "hundred_one": (101, 0, {"reasons": NO_PERIOD}),
    "own_limit": (0, 300, {"reasons": {"a total": "area = 'T'"}, **TOTALS}),
    "own_limit_broken": (0, 501, {"reasons": {"a total": "area = 'T'"}, **TOTALS}),
    "no_words": (0, 10, {"reasons": {"a total": "area = 'T'"}, "left_out_limit": 5}),
    "two": (30, 20, {"reasons": TWO}),
    "none": (0, 0, {"reasons": NO_PERIOD}),
}


def rows(empty: int, totals: int) -> str:
    """10,000 rows, of which so many have no period and so many others are totals."""
    return (
        f"select case when i >= {10_000 - totals} then 'T' else 'A' || i end as area,"
        f" case when i < {empty} then null else 2024 end as period from range(10000) t(i)"
    )


def kept(description: dict[str, Any]) -> str:
    """The condition of a model that leaves these rows out."""
    return " and ".join(f"not coalesce({text}, false)" for text in description["reasons"].values())


def build(store: Store) -> Callable[[str], str]:
    """Builds the tables twice: the old row, then the new rows with the rule. Gives how each ended."""
    for name, (empty, totals, _) in TABLES.items():
        store.put(f"bronze.{name}", duckdb.sql(rows(empty, totals)).to_arrow_table().to_pylist())
    with Models({f"silver/{name}.sql": OLD for name in TABLES}, rules=["cleaning/left_out.sql"]) as project:
        project.build()
        described = []
        for name, (_, _, more) in TABLES.items():
            project.write(f"models/silver/{name}.sql", f"select area, period from r2.bronze.{name} where {kept(more)}")
            described.append({"name": name, "config": {"meta": {"left_out": {"input": f"bronze.{name}", **more}}}})
        project.write("models/silver/_x.yml", yaml.safe_dump({"version": 2, "models": described}, sort_keys=False))
        printed = project.build(fails=True)

    def end(name: str) -> str:
        count = len(store.rows(f"silver.{name}", "area"))
        table = "old content kept" if count == 1 else f"{count:,} rows"
        if (reason := Models.why(printed, name)) is not None:
            return f"{table}, failed: {reason}"
        notes = [line.partition(f"silver.{name}: ")[2] for line in printed.splitlines() if f"silver.{name}: " in line]
        return ", ".join([table, *(f'"{note}"' for note in notes)])

    return end


def limit(end: str) -> str:
    """The end of the build of a table that leaves too much out, in short."""
    share, _, reason = end.removeprefix("old content kept, failed: left out ").partition(": ")
    return f"failed: {share}" if reason == "no period 101" and end.startswith("old content") else end


def own_limit(end: str) -> str:
    """The end of the build of a table with a limit of its own, in short."""
    note = '"left out 3 percent: a total 300 (the limit is 5: totals of the publisher)"'
    return "built, reason shown" if end == f"9,700 rows, {note}" else end


def part(name: str, *, table: str = "silver.dbw_observations", files: int = 1, described: bool = True) -> str:
    """The answer about the part of one file, when dbw_observations has the description of this table."""
    module = importlib.import_module("warehouse.clean_rules.left_out")
    empty, totals, more = TABLES[name]
    entry: dict[str, Any] = {"name": "dbw_observations", "description": "Values."}
    if described:
        entry["meta"] = {"left_out": {"input": "bronze.dbw_observations", **more}}
    with tempfile.TemporaryDirectory() as home:
        folder = Path(home) / "warehouse/models/bronze"
        folder.mkdir(parents=True)
        source = {"name": "silver_entities", "schema": "silver", "tables": [entry]}
        (folder / "sources.yml").write_text(
            yaml.safe_dump({"version": 2, "sources": [source]}, sort_keys=False), encoding="utf-8"
        )
        new, originals = Path(home) / "new.parquet", [Path(home) / f"original{n}.parquet" for n in range(files)]
        duckdb.sql(f"from ({rows(empty, totals)}) where {kept(more)}").write_parquet(str(new))
        for n, original in enumerate(originals):
            duckdb.sql(
                f"from ({rows(empty, totals)}) t limit {10_000 // files} offset {n * 10_000 // files}"
            ).write_parquet(str(original))
        with mock.patch.object(module, "ROOT", Path(home)):
            return module.before_replace(table, new, originals)


def one_file() -> str:
    """The part of a file with 101 of 10,000 rows left out."""
    answer = part("hundred_one")
    good = answer == "no: left out 1.01 percent, the limit is 1: no period 101"
    return "refused, old part kept" if good else answer


def main() -> int:
    """All scenarios of CLEAN-002."""
    cases = Cases()
    with Store() as store:
        built = once(lambda: build(store))
        for scenario, name, words, expected in (
            ("S-CLEAN-002-1", "sixty", "60 of 10,000", '9,940 rows, "left out 0.6 percent: no period 60"'),
            ("S-CLEAN-002-1", "two", "two reasons", '9,950 rows, "left out 0.5 percent: no period 30, a total 20"'),
            ("S-CLEAN-002-1", "none", "nothing is left out", "10,000 rows"),
            ("S-CLEAN-002-2", "hundred", "100 of 10,000", '9,900 rows, "left out 1 percent: no period 100"'),
            (
                "S-CLEAN-002-3",
                "own_limit_broken",
                "more than the own limit",
                "old content kept, failed: left out 5.01 percent, the limit is 5: a total 501",
            ),
            (
                "S-CLEAN-002-3",
                "no_words",
                "an own limit without a reason",
                "old content kept, failed: left_out_limit without a reason",
            ),
        ):
            cases.same(scenario, words, found=lambda name=name: built()(name), expected=expected)
        cases.same(
            "S-CLEAN-002-2",
            "101 of 10,000",
            found=lambda: limit(built()("hundred_one")),
            expected="failed: 1.01 percent, the limit is 1",
        )
        cases.same(
            "S-CLEAN-002-3", "3 percent", found=lambda: own_limit(built()("own_limit")), expected="built, reason shown"
        )
    file = "S-CLEAN-002-4"
    cases.same(file, "1 file of gus_dbw", found=one_file, expected="refused, old part kept")
    for words, found, expected in (
        ("60 rows left out", lambda: part("sixty"), "yes: left out 0.6 percent: no period 60"),
        (
            "a part made from two files",
            lambda: part("two", files=2),
            "yes: left out 0.5 percent: no period 30, a total 20",
        ),
        ("exactly 1 percent", lambda: part("hundred"), "yes: left out 1 percent: no period 100"),
        (
            "an own limit",
            lambda: part("own_limit"),
            "yes: left out 3 percent: a total 300 (the limit is 5: totals of the publisher)",
        ),
        ("an own limit without a reason", lambda: part("no_words"), "no: left_out_limit without a reason"),
        ("nothing is left out", lambda: part("none"), "yes"),
        ("a table of gold", lambda: part("hundred_one", table="gold.dbw_observations"), "yes"),
        ("another table", lambda: part("hundred_one", table="silver.bdl_observations"), "yes"),
        ("no reasons in the description", lambda: part("hundred_one", described=False), "yes"),
    ):
        cases.same(file, words, found=found, expected=expected)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
