"""Scenario check of KPI-023: the programs of KPIs find their tables by name.

Written by the architect before the code. warehouse/kpi.py and ops/measure_names.py ask warehouse/build_parts/
table_group.py (agreed in .assembly/agreed/warehouse/build_parts/table_group.py): "from warehouse.build_parts import
table_group", then table_group.group(name) or table_group.table(name). What the coder also has to know:

    kpi.read(cat, namespace, concepts, waits) keeps its arguments and its answer. Only the subject facts (fact_...) are
    read from namespace, because some of them have no program file; the bridge and every dim_ table are read from their
    own group. A table is named "<group>.<name>" in "lost".
    ops/measure_names.py reads "r2.<group>.dim_measure", and names that table in its error.
    Texts that only explain (docstrings and comments) may still say gold.
"""

from __future__ import annotations

import ast
import contextlib
import importlib
from pathlib import Path
import re
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in
from ops.proof.tables import kpi_values, one_kpi, tables

PROVES = ["warehouse/kpi.py", "ops/measure_names.py"]
ROOT = Path(__file__).resolve().parents[3]
KPI = "unemployment_rate"
TODAY = [("{}", "2024", 5.0), ("{}", "2025", 5.1), ("{}", "2026", 5.2), ('{"sex":"F"}', "2026", 4.5)]


@contextlib.contextmanager
def groups(**moved: str) -> Any:
    """The program that knows the group of a table: gold, except for the tables that moved. Gives what it was asked."""
    asked: set[str] = set()

    def group(name: str, _project: Any = None) -> str:
        asked.add(name)
        return moved.get(name, "gold")

    def table(name: str, project: Any = None) -> str:
        return f"{group(name, project)}.{name}"

    with stand_in("warehouse.build_parts.table_group", group=group, table=table):
        yield asked


def series(**moved: str) -> tuple[list[Any], set[str]]:
    """The values of the KPI when some tables stand in another group, and the tables whose group was asked for."""
    held = {
        f"{moved.get(name.split('.')[1], 'gold')}.{name.split('.')[1]}": rows for name, rows in one_kpi(KPI).items()
    }
    with groups(**moved) as asked, tables(held) as catalog:
        kpi = importlib.reload(importlib.import_module("warehouse.kpi"))
        found = kpi.read(catalog, "gold", {KPI}, waits=())
        if found["inputs"] is None:
            return found["lost"], asked
        return kpi_values(kpi.rows(found["inputs"], {KPI})[KPI]), asked


def differences(**moved: str) -> str:
    """The values against those of today."""
    found = series(**moved)[0]
    return f"{len(set(found) ^ set(TODAY))} differences"


def lost() -> list[str]:
    """What is said about a table that is missing in its group."""
    held = {name: rows for name, rows in one_kpi(KPI).items() if name != "gold.dim_measure"}
    with groups(dim_measure="gold_stage"), tables(held) as catalog:
        kpi = importlib.reload(importlib.import_module("warehouse.kpi"))
        return list(kpi.read(catalog, "gold", {KPI}, waits=())["lost"])


class Database:
    """Answers the questions of ops/measure_names.py about dim_measure, wherever it is told to stand."""

    def __init__(self, address: str, columns: tuple[str, ...]) -> None:
        self.address, self.columns, self.answer = address, columns, list[tuple[Any, ...]]()

    def execute(self, question: str, *_: Any) -> Database:
        """One question."""
        words = question.lower()
        if "dim_measure" in words:
            if self.address not in words:
                raise LookupError(f"no such table in: {question}")
            row = tuple(f"{column} 1" for column in self.columns)
            self.answer = [(column,) for column in self.columns] if words.startswith("describe") else [row]
        return self

    def fetchall(self) -> list[tuple[Any, ...]]:
        """Its rows."""
        return self.answer


def measures(group: str, columns: tuple[str, ...] = ("measure_key", "source_system", "status")) -> Any:
    """What ops/measure_names.py reads when dim_measure stands in this group."""
    from ingestion.common import catalog_budget, r2

    parts = {name: mock.DEFAULT for name in ("enable_http_logging", "duckdb_requests", "annotate_counts")}
    with (
        groups(dim_measure=group),
        mock.patch.multiple(catalog_budget, **parts),
        mock.patch.multiple(r2, req=lambda name: name, add_catalog_calls=mock.DEFAULT),
        mock.patch("duckdb.connect", return_value=Database(f"r2.{group}.dim_measure", columns)),
    ):
        names = importlib.reload(importlib.import_module("ops.measure_names"))
        return names.read_measures()


def named(path: str) -> list[str]:
    """Names of groups in the texts of a program that are more than an explanation."""
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    explained = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    texts = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in explained
    ]
    pairs = [ast.unparse(node) for node in ast.walk(tree) if isinstance(node, ast.Tuple)]
    return [text for text in texts if re.search(r"\b(gold|gold_stage|meta)\.\w", text)] + [
        pair for pair in pairs if re.match(r"\('(gold|gold_stage|meta)',", pair)
    ]


def main() -> int:
    """All scenarios of KPI-023."""
    cases = Cases()
    cases.same(
        "S-KPI-023-1",
        "all KPIs, each table found by its name",
        found=lambda: (
            differences(),
            sorted(n for n in series()[1] if not n.startswith("fact_")),
        ),
        expected=(
            "0 differences",
            [
                "bridge_kpi_measure",
                "dim_breakdown",
                "dim_breakdown_slot",
                "dim_calendar",
                "dim_geography",
                "dim_indicator",
                "dim_measure",
                "dim_series",
            ],
        ),
    )
    cases.same(
        "S-KPI-023-1",
        "no name of a group in the two programs",
        found=lambda: named("warehouse/kpi.py") + named("ops/measure_names.py"),
        expected=[],
    )
    cases.same("S-KPI-023-2", KPI, found=lambda: differences(dim_measure="gold_stage"), expected="0 differences")
    cases.same(
        "S-KPI-023-2",
        "every other table in another group",
        found=lambda: differences(
            bridge_kpi_measure="meta",
            dim_indicator="meta",
            dim_series="gold_stage",
            dim_breakdown="gold_stage",
            dim_breakdown_slot="meta",
            dim_geography="meta",
            dim_calendar="silver",
        ),
        expected="0 differences",
    )
    cases.same("S-KPI-023-2", "a missing table", found=lost, expected=["gold_stage.dim_measure"])
    row = {"measure_key": "measure_key 1", "source_system": "source_system 1", "status": "status 1"}
    cases.same("S-KPI-023-2", "the names of measures", found=lambda: measures("gold_stage"), expected=[row])
    cases.same(
        "S-KPI-023-2",
        "a column that is missing there",
        found=lambda: measures("gold_stage", ("measure_key", "status")),
        expected="RuntimeError in read_measures: gold_stage.dim_measure has no column ['source_system']",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
