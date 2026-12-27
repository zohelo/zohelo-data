"""Scenario check of DIM-026: the number of a DBW dataset loses the year in the list of measures too.

Written by the architect before the code. In warehouse/models/gold/poc_dim_measure.sql, in the part "coverage", the
block_id of gus_dbw is made by the two regexp_replace of warehouse/entity/gold_gus_dbw_build.sql, the one for a year
inside first. Nothing else changes: no column, no other source, no other block.
"""

from __future__ import annotations

from typing import Any

from ops.proof.cases import Cases
from ops.proof.measures import put_lists
from ops.proof.observations import observation, put_observations
from ops.proof.product import tables
from ops.proof.store import Store

PROVES = ["warehouse/models/gold/poc_dim_measure.sql"]
SEEN = [observation("gus_dbw", block_id="5_6_7_8", measure="rents", unit_code="pct", value=1.0)]
COVERAGE = [
    ("gus_dbw", "1_2_3_2023_45_pl", "Prices (2023)", "loaded", 5),
    ("gus_dbw", "1_2_3_2024_45_pl", "Prices (2024)", "loaded", 7),
    ("gus_dbw", "5_6_7_2023_8_pl", "Rents (2023)", "loaded", 3),
    ("gus_dbw", "17_2_1_2024_pl", "Wages (2024)", "missing", 0),
    ("gus_dbw", "17_2_2_pl", "Hours", "missing", 0),
    ("eurostat", "une_rt_m", "Unemployment", "loaded", 12),
]


def main() -> int:
    """All scenarios of DIM-026."""
    cases = Cases()
    held: list[dict[str, Any]] = []

    def one_row(beginning: str) -> str:
        found = [row for row in held if str(row["dataset_key"]).startswith(beginning)]
        return f"{'one row' if len(found) == 1 else len(found)} " + ", ".join(str(r["dataset_key"]) for r in found)

    def block(beginning: str) -> str:
        found = [row for row in held if str(row["dataset_key"]).startswith(beginning)]
        return f"{len(found)} row, " + ", ".join("activated" if row["activated"] else "not activated" for row in found)

    with Store() as store:
        put_lists(store)
        names = ("source", "block_id", "block_name", "status", "silver_rows")
        store.put("gold.coverage", [dict(zip(names, row, strict=True)) for row in COVERAGE])
        waiting = put_observations(store, SEEN)
        tables(store, "poc_dim_measure", waiting_blocks=waiting)
        place = "gold_stage.dim_measure" if store.exists("gold_stage.dim_measure") else "gold.dim_measure"
        held.extend(store.rows(place))
    cases.same(
        "S-DIM-026-1",
        "files 1_2_3_2023_45_pl and 1_2_3_2024_45_pl",
        found=lambda: one_row("gus_dbw:1_2_3_"),
        expected="one row gus_dbw:1_2_3_45",
    )
    cases.same(
        "S-DIM-026-1",
        "every block that is not activated, with its name and rows",
        found=lambda: sorted(
            (row["dataset_key"], row["block_name"], row["silver_rows"]) for row in held if not row["activated"]
        ),
        expected=[
            ("eurostat:UNE_RT_M", "Unemployment", 12),
            ("gus_dbw:17_2_1", "Wages", 0),
            ("gus_dbw:17_2_2", "Hours", 0),
            ("gus_dbw:1_2_3_45", "Prices", 12),
        ],
    )
    cases.same(
        "S-DIM-026-2",
        "measures of 5_6_7_8 and file 5_6_7_2023_8_pl",
        found=lambda: block("gus_dbw:5_6_7_"),
        expected="1 row, activated",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
