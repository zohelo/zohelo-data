"""Scenario check of CAT-019: every measure leads to its dataset.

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

from ops.proof.cases import Cases
from ops.proof.step_line import step_line
from ops.proof.worlds.catalogue_measure_dataset import FILES, step

PROVES = [
    "warehouse/models/gold/dim_dataset.sql",
    "warehouse/catalogue/measure_dataset.py",
    "warehouse/catalogue/steps.yaml",
]
FILES |= {"warehouse/models/gold/poc_dim_measure.sql": "gold.dim_measure"}


def main() -> int:
    """All scenarios of CAT-019."""
    cases = Cases()
    good = ["x:block_1", "x:block_9", "x:block_9"]
    cases.same(
        "S-CAT-019-3",
        "all rows of dim_measure",
        found=lambda: step(good, ["x:block_9", "x:block_1", "z:unused"]),
        expected=(0, "measures without a dataset: 0"),
    )
    later = {"warehouse/models/gold/dim_dataset.sql": "meta.dataset"}
    later |= {"warehouse/models/gold/poc_dim_measure.sql": "gold_stage.dim_measure"}
    cases.same(
        "S-CAT-019-3",
        "when both tables have moved",
        found=lambda: step(good, ["x:block_1", "x:block_9"], later),
        expected=(0, "measures without a dataset: 0"),
    )

    def one_without() -> str:
        code, said = step([*good, "y:block_1"], ["x:block_9", "x:block_1"])
        return f'code {code}, "{said.removeprefix("::error::")}"'

    cases.same(
        "S-CAT-019-4",
        "dataset_key y:block_1 without a row",
        found=one_without,
        expected='code 1, "1 measure without a dataset: y:block_1"',
    )
    cases.same(
        "S-CAT-019-4",
        "three measures of two datasets",
        found=lambda: step(["z:b", "y:a", "z:b"], ["x:block_9"]),
        expected=(1, "::error::3 measures without a dataset: y:a, z:b"),
    )
    cases.same(
        "S-CAT-019-4",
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
