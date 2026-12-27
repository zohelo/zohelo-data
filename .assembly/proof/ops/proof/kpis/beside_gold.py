"""Scenario check of KPI-016: tables that describe measures leave Gold.

Written by the architect before the code. The three models poc_measure_catalog, poc_measure_dimensions and
kpi_dimension get
schema=var('meta_schema', 'meta') in their config line (kpi_dimension gets a config line of its own); a trial sets
meta_schema, as it sets gold_schema today. Their names, their aliases, their columns and their files stay. No program
has to
change: publishing asks warehouse/build_parts/table_group.py for the group of a table.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path
import re
from typing import Any

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.tables import tables

PROVES = [
    "warehouse/models/gold/poc_measure_catalog.sql",
    "warehouse/models/gold/poc_measure_dimensions.sql",
    "warehouse/models/gold/kpi_dimension.sql",
]
ROOT = Path(__file__).resolve().parents[3]
MODELS = ROOT / "warehouse" / "models" / "gold"
NAMES = {"measure_catalog": "poc_measure_catalog", "measure_dimensions": "poc_measure_dimensions"}
NAMES |= {"kpi_dimension": "kpi_dimension"}
KEY, SOURCE = "gus_dbw:1_1_1_1:95", "gus_dbw"
OLD = re.compile(rf"\bgold(?:\.|['\"],\s*['\"])({'|'.join(NAMES)})\b")

CATALOG = [(KEY, "pct", "activated", "Unemployment rate", "Stopa bezrobocia", False)]
DIMENSIONS = [
    ("geography", ["country", "wojewodztwo"], 2, False),
    ("sex", ["F", "_T"], 2, False),
    ("time", ["M"], 1, False),
]
KPIS = [
    ("unemployment_rate", dimension, count, "2026-11-01")
    for dimension, count in (("geography", 2), ("sex", 2), ("time", 1))
]


def fill(store: Store) -> None:
    """The tables the three models read, with one measure of one KPI for Poland and one area without a name."""
    measure: dict[str, Any] = dict.fromkeys(("dataset_key", "block_id", "block_name", "measure_codes"), "x")
    measure |= {"measure_key": KEY, "source_system": SOURCE, "measure_name": "Stopa", "unit_key": "pct"}
    measure |= {"frequencies": ["M"], "first_date": "2024-01-01", "last_date": "2026-11-01", "status": "activated"}
    store.put(
        "gold.dim_measure", [measure | {"series": 2, "points": 9, "areas": 2, "activated": True, "silver_rows": 9}]
    )
    kpi = {"kpi_key": "unemployment_rate"}
    names = {"measure_key": KEY, "name_pl": "Stopa bezrobocia", "name_en": "Unemployment rate", "unclear": False}
    alias = {"source_system": SOURCE, "source_dimension": "PLEC", "dimension_key": "sex"}
    for group in ("gold", "meta"):  # lists move from gold to meta by another issue
        store.put(f"{group}.kpi", [kpi])
        store.put(f"{group}.measure_name", [names])
        store.put(f"{group}.dimension_alias", [alias])
    store.put("gold.bridge_kpi_measure", [kpi | {"measure_key": KEY, "source_system": SOURCE}])
    series = {"measure_key": KEY, "source_system": SOURCE, "breakdown_sk": 1}
    store.put(
        "gold.dim_series",
        [series | {"geography_key": area, "sex_key": sex} for area, sex in (("PL", "_T"), ("TERC:02", "F"))],
    )
    store.put(
        "gold.dim_geography",
        [{"geography_key": "PL", "level_name": "country"}, {"geography_key": "TERC:02", "level_name": "wojewodztwo"}],
    )
    slots = {f"slot_{n}_code": "K" for n in range(1, 9)}
    store.put("gold.dim_breakdown", [{"breakdown_sk": 1, "dataset_key": "x", "gold_block": "b"} | slots])
    store.put("gold.dim_breakdown_slot", [{"dataset_key": "x", "gold_block": "b", "slot": 1, "dimension_id": "PLEC"}])


def built(store: Store) -> str:
    """Builds the three models; where they stand afterwards."""
    fill(store)
    store.build(" ".join(NAMES.values()))
    from ingestion.common.r2 import catalog

    held = catalog()
    return ", ".join(
        f"{group}.{name}" for name in NAMES for group in ("gold", "meta") if held.table_exists((group, name))
    )


def rows(store: Store, name: str) -> list[Any]:
    """The rows of one of the tables, as they were in Gold."""
    columns = {
        "measure_catalog": ("measure_key", "unit_key", "status", "name_en", "name_pl", "name_unclear"),
        "measure_dimensions": ("dimension", "members", "member_count", "has_unmatched"),
        "kpi_dimension": ("kpi_key", "dimension_key", "member_count", "last_date"),
    }[name]
    return sorted((tuple(row[column] for column in columns) for row in store.rows(f"meta.{name}")), key=str)


def same(found: list[Any], expected: list[Any]) -> str:
    """Are these the rows?"""
    return "same rows" if found == expected else str(found)


def code(path: Path) -> str:
    """The text of a program without its explanations."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".sql":
        return re.sub(r"\{#.*?#\}|/\*.*?\*/|--[^\n]*", "", text, flags=re.S)
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            node.value.value = ""
    return ast.unparse(tree)


def old_addresses() -> str:
    """Programs that name an old address, and models that still write to one."""
    found = []
    for folder in ("ingestion", "ops", "warehouse"):
        for path in sorted([*(ROOT / folder).rglob("*.py"), *(ROOT / folder).rglob("*.sql")]):
            name = path.relative_to(ROOT).as_posix()
            if not name.startswith("ops/proof/") and "target/" not in name and OLD.search(code(path)):
                found.append(name)
    found += [name for name, model in NAMES.items() if not re.search(r"schema\s*=", code(MODELS / f"{model}.sql"))]
    return f"{len(found)} matches" + "".join(f", {name}" for name in found)


def published(name: str) -> str:
    """The rows publishing reads for the file of kpi_dimension, when only the new table exists."""
    module = importlib.import_module("warehouse.publish_parts.tables_v1")
    row = {"kpi_key": "unemployment_rate", "dimension_key": "sex", "member_count": 2}
    with tables({f"meta.{name}": [row, row | {"member_count": 3}]}) as catalog:
        reads = module.support_reads("gold", production=False)
        wanted = [key for key in reads if key[1] == name]
        held, missing, _ = module.read_tables(catalog, wanted, set(wanted), waits=())
    changed = sum(found["member_count"] == 3 for table in held.values() for found in table.to_pylist())
    return f"{changed} changed row in the file, {len(missing)} tables missed"


def main() -> int:
    """All scenarios of KPI-016."""
    cases = Cases()
    with Store() as store:
        cases.same(
            "S-KPI-016-1",
            "where the three tables stand",
            found=lambda: built(store),
            expected="meta.measure_catalog, meta.measure_dimensions, meta.kpi_dimension",
        )
        cases.same(
            "S-KPI-016-1",
            "measure_catalog",
            found=lambda: "meta.measure_catalog, " + same(rows(store, "measure_catalog"), CATALOG),
            expected="meta.measure_catalog, same rows",
        )
        cases.same(
            "S-KPI-016-1",
            "the rows of the two others",
            found=lambda: (rows(store, "measure_dimensions"), rows(store, "kpi_dimension")),
            expected=(DIMENSIONS, KPIS),
        )
    cases.same("S-KPI-016-2", "gold.measure_catalog", found=old_addresses, expected="0 matches")
    cases.same(
        "S-KPI-016-3",
        "1 changed row",
        found=lambda: published("kpi_dimension"),
        expected="1 changed row in the file, 0 tables missed",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
