"""Scenario check of FACTS-038: a new column of the facts needs no new full load.

Written by the architect before the code. The recipe of a block holds FACT_COLUMNS, so a new column there would write
every block again at once. What it relies on:

    LATER_COLUMNS = [("loaded_at", "DATE")]   a new list in warehouse/observations_parts/settings.py, beside
                    FACT_COLUMNS, which stays as it is. FACTS-005 fills the column, FACTS-006 adds a second one
    warehouse/observations_parts/blocks.py    makes and evolves the tables of values (ensure_fact, and ensure_table for
                    "observations") with their columns and LATER_COLUMNS behind them
    until FACTS-005 the column is empty: a file of a block without it can be added to a table that has it

The table gets the column when the next block is written into it. Its old rows stay as they are, without a day.
"""

from __future__ import annotations

from ops.proof.blocks import Value, forget, in_gold, later, load, put_places
from ops.proof.cases import Cases
from ops.proof.store import Store

PROVES = ["warehouse/observations_parts/settings.py", "warehouse/observations_parts/blocks.py"]
PLACES = {"POWIAT 001": "TERC:1001", "POWIAT 002": "TERC:1002"}
FIRST = [Value(name, 2024, "7") for name in PLACES]


def held(store: Store) -> str:
    """The values in Gold and the days of loading."""
    found = in_gold(store, "value", "loaded_at")
    days = sum(row["loaded_at"] is None for row in found)
    return f"{len(found)} values, {days} without a day"


def main() -> int:
    """All scenarios of FACTS-038."""
    cases = Cases()
    one, two = "S-FACTS-038-1", "S-FACTS-038-2"
    cases.same(one, "loaded_at", found=lambda: later("loaded_at"), expected="DATE")
    with Store() as store:
        put_places(store, PLACES)
        load(store, FIRST)
        cases.same(one, "a new table", found=lambda: held(store), expected="2 values, 2 without a day")

        def old_table() -> str:
            if forget(store) != ["loaded_at"]:
                return "the table did not have the column"
            done = load(store, [*FIRST, Value("POWIAT 001", 2023, "6")], version=2)
            return f"{held(store)}, failed: {done['failed']}"

        cases.same(two, "a table from before", found=old_table, expected="3 values, 3 without a day, failed: 0")
        cases.same(
            two,
            "the numbers",
            found=lambda: (forget(store), sorted(row["value"] for row in in_gold(store, "value")))[1],
            expected=[6.0, 7.0, 7.0],
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
