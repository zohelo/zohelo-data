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

from typing import Any

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.worlds.catalogue_measure_dataset import FILES, built

PROVES = ["warehouse/models/gold/dim_dataset.sql", "warehouse/catalogue/steps.yaml"]
FILES |= {"warehouse/models/gold/poc_dim_measure.sql": "gold.dim_measure"}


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

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
