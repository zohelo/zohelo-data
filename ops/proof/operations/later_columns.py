"""Scenario check of OPER-044: tables of facts may have two columns that come later.

Written by the architect before the code. A table of facts is not made by dbt: the materialization gold_external
(warehouse/macros/materializations/gold_external.sql) only compares its columns with its description file and refuses
every difference. Two columns come into the tables one after the other, with the next block of each table: loaded_at
(DATE, FACTS-005) and common_value (DOUBLE, FACTS-006). The materialization accepts them, whether a table has them or
not, when they have these types; the description file does not name them. Every other difference is refused as today.
"""

from __future__ import annotations

from pyiceberg.types import DateType, DoubleType, StringType

from ops.proof.blocks import FACT, Value, load, put_places
from ops.proof.cases import Cases
from ops.proof.product import tables
from ops.proof.store import Store

PROVES = ["warehouse/macros/materializations/gold_external.sql"]
MODEL = "fact_population_annual"
KINDS = {"date": DateType(), "number": DoubleType(), "text": StringType()}


def shaped(store: Store, **columns: str) -> str:
    """What dbt says about the table with these columns behind its own ones."""
    from ingestion.common.r2 import catalog

    table = catalog().load_table(FACT)
    given = {field.name for field in table.schema().fields}
    for name in given & {"loaded_at", "common_value", "colour"}:
        with table.update_schema(allow_incompatible_changes=True) as update:
            update.delete_column(name)
    for name, kind in columns.items():
        with table.update_schema() as update:
            update.add_column(name, KINDS[kind])
    try:
        printed = tables(store, MODEL)
    except Exception as fault:
        printed = str(fault)
    if "PASS=1" in printed:
        return "accepted"
    return f"refused: {', '.join(name for name in columns if name in printed)}"


def main() -> int:
    """All scenarios of OPER-044."""
    cases = Cases()
    one, two = "S-OPER-044-1", "S-OPER-044-2"
    with Store() as store:
        put_places(store, {"POWIAT 001": "TERC:1001"})
        load(store, [Value("POWIAT 001", 2024, "7")])
        for scenario, words, columns, expected in [
            (one, "loaded_at", {"loaded_at": "date"}, "accepted"),
            (two, "loaded_at and common_value", {"loaded_at": "date", "common_value": "number"}, "accepted"),
            (two, "none of the two", {}, "accepted"),
            (two, "loaded_at as text beside a good common_value", {"loaded_at": "text", "common_value": "number"},
             "refused: loaded_at"),
            (two, "a column that nobody agreed", {"loaded_at": "date", "colour": "text"}, "refused: colour"),
        ]:  # fmt: skip
            cases.same(scenario, words, found=lambda c=columns: shaped(store, **c), expected=expected)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
