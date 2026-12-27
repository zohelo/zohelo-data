"""Scenario check of CAT-008: catalogue tables leave Gold.

Written by the architect before the code. Only the config line of the three models changes; their files keep their
names, their columns and their rows:

    dim_dataset            alias='dataset', schema=var('meta_schema', 'meta')            is meta.dataset
    dim_dimension          alias='dimension_usage', schema=var('meta_schema', 'meta')    is meta.dimension_usage
                           (meta.dimension is the place of the list "dimension" itself, OPER-033)
    open_data_datasets_pl  alias='dim_dane_gov_pl_dataset'                    is gold.dim_dane_gov_pl_dataset

A trial sets meta_schema, as it sets gold_schema today. No program names one of the old tables.
"""

from __future__ import annotations

import ast
from datetime import date, datetime
from pathlib import Path
import re
from typing import Any

from ops.proof.cases import Cases
from ops.proof.store import Store

FOLDER = "warehouse/models/gold"
PROVES = [f"{FOLDER}/dim_dataset.sql", f"{FOLDER}/dim_dimension.sql", f"{FOLDER}/open_data_datasets_pl.sql"]
ROOT = Path(__file__).resolve().parents[3]
NAMES = {"dim_dataset": "dataset", "dim_dimension": "dimension_usage"}
NAMES |= {"open_data_datasets_pl": "dim_dane_gov_pl_dataset"}
OLD = re.compile(rf"\bgold(?:\.|['\"],\s*['\"])({'|'.join(NAMES)})\b")
DAY = date(2026, 12, 1)
TIME = datetime(2026, 12, 1, 10)
SOURCE = {"dataset_number": 7, "modified_on": DAY, "dataset_id": "d7", "identifier_url": "https://x.pl/7"}
SOURCE |= {"landing_page": "https://x.pl", "title_pl": "Zbiór", "publisher_number": 3, "publisher_name": "Urząd"}
SOURCE |= {"publisher_type": "x", "periodicity_code": "MONTHLY", "is_high_value": True, "category_count": 1}
SOURCE |= {"distribution_count": 2, "issued_at": TIME, "modified_at": TIME, "harvest_issued_at": TIME}
SOURCE |= {
    "harvest_modified_at": datetime(2026, 12, 1, 13, 30),
    "harvest_records": 1,
    "source_version": "1",
    "raw_sha256": "a",
}


def fill(store: Store) -> None:
    """The tables that the three models read."""
    covered = {"source": "x", "block_id": "b1", "block_name": "One", "published_version": "1", "landed_version": "1"}
    covered |= {"in_bronze": True, "in_silver": True, "silver_rows": 5, "status": "loaded", "reason": ""}
    store.put("gold.coverage", [covered | {"checked_at": TIME}])
    store.put("silver.eurostat_dataflows", [{"dataset_id": "A", "name_en": "A", "name_pl": "A"}])
    store.put("silver.dane_gov_pl_datasets", [SOURCE, SOURCE | {"dataset_number": 8, "modified_on": date(2026, 12, 2)}])
    measure = {"measure_key": "x:b1:1", "dataset_key": "x:b1", "source_system": "x", "block_id": "b1"}
    sex = {"dimension_key": "sex", "name_en": "Sex", "name_pl": "Płeć", "kind": "conformed", "standard": "SDMX"}
    for group in ("gold", "meta", "gold_stage"):  # other issues move these from gold to one of the two others
        store.put(f"{group}.source", [{"source_key": "x", "name_en": "The x", "name_pl": "X"}])
        store.put(f"{group}.dim_measure", [measure | {"block_name": "One"}])
        store.put(f"{group}.dimension", [sex])
        store.put(
            f"{group}.measure_dimensions",
            [{"measure_key": key, "dimension": name} for key, name in (("a", "sex"), ("b", "sex"), ("a", "WIEK"))],
        )


def built(store: Store) -> str:
    """Builds the three models; the tables that are new afterwards, under their old and new names."""
    fill(store)
    store.build(" ".join(NAMES))
    from ingestion.common.r2 import catalog

    held = catalog()
    names = [f"{group}.{name}" for pair in NAMES.items() for name in pair for group in ("gold", "meta")]
    return ", ".join(name for name in names if held.table_exists(name))


def rows(store: Store, table: str, columns: tuple[str, ...]) -> list[tuple[Any, ...]]:
    """These columns of all rows."""
    return sorted(tuple(row[column] for column in columns) for row in store.rows(table))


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


def old_names() -> str:
    """Programs that name an old table, and models that still write one."""
    found = []
    for folder in ("ingestion", "ops", "warehouse"):
        for path in sorted([*(ROOT / folder).rglob("*.py"), *(ROOT / folder).rglob("*.sql")]):
            name = path.relative_to(ROOT).as_posix()
            if not name.startswith("ops/proof/") and "target/" not in name and OLD.search(code(path)):
                found.append(name)
    for model, alias in NAMES.items():
        if not re.search(rf"alias\s*=\s*['\"]{alias}['\"]", code(ROOT / FOLDER / f"{model}.sql")):
            found.append(model)
    return f"{len(found)} of the old names" + "".join(f", {name}" for name in found)


def main() -> int:
    """All scenarios of CAT-008."""
    cases = Cases()
    with Store() as store:
        cases.same(
            "S-CAT-008-1",
            "where the three tables stand",
            found=lambda: built(store),
            expected="meta.dataset, meta.dimension_usage, gold.dim_dane_gov_pl_dataset",
        )
        cases.same(
            "S-CAT-008-1",
            "the rows of the two tables",
            found=lambda: (
                rows(store, "meta.dataset", ("dataset_key", "source_key", "code", "name", "status", "files")),
                rows(store, "meta.dimension_usage", ("dimension_key", "name_pl", "kind", "measure_count")),
            ),
            expected=(
                [("x:b1", "x", "b1", "One", "loaded", 1)],
                [("WIEK", "WIEK", "source_specific", 1), ("sex", "Płeć", "conformed", 2)],
            ),
        )

        def same() -> str:
            columns = ("dataset_number", "date_key", "title_pl", "publisher_name", "harvest_lag_hours", "source_system")
            found = [tuple(map(str, row)) for row in rows(store, "gold.dim_dane_gov_pl_dataset", columns)]
            wanted = [
                (number, day, "Zbiór", "Urząd", "3.5", "dane_gov_pl")
                for number, day in (("7", "2026-12-01"), ("8", "2026-12-02"))
            ]
            return f"dim_dane_gov_pl_dataset, {'same rows' if found == wanted else found}"

        cases.same("S-CAT-008-3", "open_data_datasets_pl", found=same, expected="dim_dane_gov_pl_dataset, same rows")
    cases.same("S-CAT-008-2", "readers", found=old_names, expected="0 of the old names")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
