"""Scenario check of CAT-011: every measure leads to its dataset.

Written by the architect before the code. It builds dim_dataset in the temporary store and runs the step on made-up
tables. What the coder also has to know:

    warehouse/models/gold/dim_dataset.sql
        The number of a DBW file loses the year by the two regexp_replace of warehouse/entity/gold_gus_dbw_build.sql,
        the one for a year inside first. A dataset_key of {{ ref('poc_dim_measure') }} without a row gets one:
        source_key = source_system, code = block_id, name = any block_name (an empty name becomes
        "<source name_en> · <code>" as for all rows), status 'not in coverage', files 0,
        every other column null. The columns and their types stay.
    warehouse/catalogue/measure_dataset.py
        main() -> int    Reads the column dataset_key of both tables with r2.catalog() (from ingestion.common import
        r2). Where they stand it asks links.models(ROOT) (from warehouse.catalogue import links, agreed in
        .assembly/agreed/warehouse/catalogue/links.py) for the files warehouse/models/gold/dim_dataset.sql and
        warehouse/models/gold/poc_dim_measure.sql, because both tables change their group later; no table is named in
        the program. It prints "measures without a dataset: 0" and answers 0, or
        "::error::1 measure without a dataset: y:block_1" ("2 measures without a dataset: y:block_1, z:block_2": the
        number of measures, every key once in the order of the alphabet) and answers 1.
    warehouse/catalogue/steps.yaml
        catalogue.measure_dataset: {run: "warehouse.catalogue.measure_dataset:main", after: gold.publish}
        catalogue.entries has "after: catalogue.measure_dataset" from now on. A step starts what comes after it only
        when it ended well, so the last good list stays.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from typing import Any

from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in
from ops.proof.step_line import step_line
from ops.proof.store import Store
from ops.proof.tables import tables

PROVES = [
    "warehouse/models/gold/dim_dataset.sql",
    "warehouse/catalogue/measure_dataset.py",
    "warehouse/catalogue/steps.yaml",
]
FILES = {"warehouse/models/gold/dim_dataset.sql": "gold.dim_dataset"}
FILES |= {"warehouse/models/gold/poc_dim_measure.sql": "gold.dim_measure"}
LANDED = "20261101T000000Z__20261102T000000Z.xml"  # what coverage holds as a name for most single files


def covered(source: str, block: str, name: str, rows: int = 5) -> dict[str, Any]:
    """One row of gold.coverage."""
    row = {"source": source, "block_id": block, "block_name": name, "published_version": "1", "landed_version": "1"}
    row |= {"in_bronze": True, "in_silver": True, "silver_rows": rows, "status": "loaded", "reason": ""}
    return row | {"checked_at": "2026-12-24 00:00:00"}


def measure(key: str, dataset: str, name: str | None) -> dict[str, Any]:
    """One row of dim_measure."""
    source, block = dataset.split(":")
    row = {"measure_key": key, "dataset_key": dataset, "source_system": source, "block_id": block, "block_name": name}
    return row | {"measure_name": key, "measure_codes": "x", "unit_key": "pct", "status": "activated"}


def built(store: Store) -> list[dict[str, Any]]:
    """The table dim_dataset, wherever it stands."""
    store.put(
        "gold.coverage",
        [
            covered("gus_dbw", "1_2_3_2023_45_pl", "Prices (2023)"),
            covered("gus_dbw", "1_2_3_2024_45_pl", "Prices (2024)", 7),
            covered("gus_dbw", "7_8_9_4_2022_pl", "Wages (2022)"),
            covered("gus_dbw", "7_8_9_5_pl", "Rents"),
            covered("eurostat", "une_rt_m", ""),
            covered("x", "block_1", LANDED),
        ],
    )
    store.put("silver.eurostat_dataflows", [{"dataset_id": "UNE_RT_M", "name_en": "Unemployment", "name_pl": "B"}])
    for group in ("gold", "meta"):  # the list moves from gold to meta by another issue
        store.put(
            f"{group}.source", [{"source_key": key, "name_en": f"The {key}", "name_pl": key} for key in ("x", "y")]
        )
    names = [("gus_dbw:1_2_3_45", "Prices"), ("gus_dbw:7_8_9_4", "Wages"), ("x:block_1", "B"), ("x:block_9", "Nine")]
    keys = [measure(f"{dataset}:{n}", dataset, name) for dataset, name in names for n in (1, 2)]
    for group in ("gold", "gold_stage"):  # as this one does
        store.put(f"{group}.dim_measure", [*keys, measure("y:block_2:1", "y:block_2", None)])
    store.build("dim_dataset")
    from ingestion.common.r2 import catalog

    place = "meta.dataset" if catalog().table_exists("meta.dataset") else "gold.dim_dataset"
    return sorted(store.rows(place), key=lambda row: str(row["dataset_key"]))


def step(measures: list[str], datasets: list[str], names: dict[str, str] | None = None) -> tuple[int, str]:
    """The answer of the step and what it prints."""
    places = names or FILES
    out = io.StringIO()
    held = {
        places["warehouse/models/gold/poc_dim_measure.sql"]: [
            {"measure_key": f"{key}:{n}", "dataset_key": key} for n, key in enumerate(measures)
        ],
        places["warehouse/models/gold/dim_dataset.sql"]: [{"dataset_key": key, "name": "x"} for key in datasets],
    }
    with (
        stand_in("warehouse.catalogue.links", models=lambda _root: places),
        tables(held),
        contextlib.redirect_stdout(out),
    ):
        code = importlib.import_module("warehouse.catalogue.measure_dataset").main()
    return code, out.getvalue().strip()


def main() -> int:
    """All scenarios of CAT-011."""
    cases = Cases()
    with Store() as store:
        held: list[dict[str, Any]] = []

        def one_row() -> str:
            held.extend(built(store))
            found = [row["dataset_key"] for row in held if str(row["dataset_key"]).startswith("gus_dbw:1_")]
            return f"{'one row' if len(found) == 1 else len(found)} {', '.join(found)}"

        cases.same(
            "S-CAT-011-1",
            "files 1_2_3_2023_45_pl and 1_2_3_2024_45_pl",
            found=one_row,
            expected="one row gus_dbw:1_2_3_45",
        )
        cases.same(
            "S-CAT-011-1",
            "both files count in it",
            found=lambda: [
                (row["name"], row["files"], row["silver_rows"]) for row in held if row["code"] == "1_2_3_45"
            ],
            expected=[("Prices", 2, 12)],
        )

        def missing() -> str:
            row = next(row for row in held if row["source_key"] == "x" and row["code"] == "block_9")
            return f'row {row["dataset_key"]}, status "{row["status"]}"'

        cases.same(
            "S-CAT-011-2",
            "measure with dataset_key x:block_9, no coverage of block_9",
            found=missing,
            expected='row x:block_9, status "not in coverage"',
        )
        cases.same(
            "S-CAT-011-2",
            "every dataset once, with its name and state",
            found=lambda: [(row["dataset_key"], row["name"], row["status"], row["files"]) for row in held],
            expected=[
                ("eurostat:UNE_RT_M", "Unemployment", "loaded", 1),
                ("gus_dbw:1_2_3_45", "Prices", "loaded", 2),
                ("gus_dbw:7_8_9_4", "Wages", "loaded", 1),
                ("gus_dbw:7_8_9_5", "Rents", "loaded", 1),
                ("x:block_1", "The x · block_1", "loaded", 1),
                ("x:block_9", "Nine", "not in coverage", 0),
                ("y:block_2", "The y · block_2", "not in coverage", 0),
            ],
        )
    good = ["x:block_1", "x:block_9", "x:block_9"]
    cases.same(
        "S-CAT-011-3",
        "all rows of dim_measure",
        found=lambda: step(good, ["x:block_9", "x:block_1", "z:unused"]),
        expected=(0, "measures without a dataset: 0"),
    )
    later = {"warehouse/models/gold/dim_dataset.sql": "meta.dataset"}
    later |= {"warehouse/models/gold/poc_dim_measure.sql": "gold_stage.dim_measure"}
    cases.same(
        "S-CAT-011-3",
        "when both tables have moved",
        found=lambda: step(good, ["x:block_1", "x:block_9"], later),
        expected=(0, "measures without a dataset: 0"),
    )

    def one_without() -> str:
        code, said = step([*good, "y:block_1"], ["x:block_9", "x:block_1"])
        return f'code {code}, "{said.removeprefix("::error::")}"'

    cases.same(
        "S-CAT-011-4",
        "dataset_key y:block_1 without a row",
        found=one_without,
        expected='code 1, "1 measure without a dataset: y:block_1"',
    )
    cases.same(
        "S-CAT-011-4",
        "three measures of two datasets",
        found=lambda: step(["z:b", "y:a", "z:b"], ["x:block_9"]),
        expected=(1, "::error::3 measures without a dataset: y:a, z:b"),
    )
    cases.same(
        "S-CAT-011-4",
        "the list of everything waits for this step",
        found=lambda: [
            step_line("warehouse/catalogue/steps.yaml", name)
            for name in ("catalogue.measure_dataset", "catalogue.entries")
        ],
        expected=[
            "warehouse.catalogue.measure_dataset:main, after: gold.publish",
            "warehouse.catalogue.entries:main, after: catalogue.measure_dataset",
        ],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
