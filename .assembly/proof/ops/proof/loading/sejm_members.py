"""Scenario check of LOAD-008: names and terms of the members of the Sejm are loaded.

Written by the architect before the code. It lands lists in the temporary store and runs bronze.load of sejm. What it
relies on:

    the files        term9_members and term10_members (FETCH-022): the eight fields of each member
    the table        bronze.sejm_members, beside bronze.sejm_mps, which keeps its rows and goes on as today until
                     CLEAN-009 reads the new one. Columns: entity, term, mp_id, first_name, last_name, is_active, club,
                     district_num, district_name, voivodeship and those that every table of this source has. All are
                     text as published
    its description  in warehouse/models/bronze/sejm.yml, with the three facts of LOAD-006 ("One row per",
                     "Identified by"); ingestion/sources/sejm.yaml names the table since SRC-011
    a refused file   is noted in bronze.sejm_rejected_files as today; the reason names the field
"""

from __future__ import annotations

import json

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.worlds.loading_sejm_members import both, day, members, refused, rows

PROVES = [
    "ingestion/to_bronze/sejm/load.py",
    "ingestion/to_bronze/sejm/__init__.py",
    "warehouse/models/bronze/sejm.yml",
]


def main() -> int:
    """All scenarios of LOAD-008."""
    cases = Cases()
    one = "S-LOAD-008-1"
    two = "S-LOAD-008-2"
    three = "S-LOAD-008-3"
    with Store() as store:
        store.land("sejm", "term9_members", members(1, 2), **day(1))
        store.land("sejm", "term10_members", members(2, 3), **day(1))
        old = [{key: value for key, value in one.items() if "Name" not in key} for one in json.loads(members(2, 3))]
        store.land(
            "sejm", "term10_mps", json.dumps([{**one, "districtName": "Chełm"} for one in old]).encode(), **day(1)
        )
        store.step("sejm", "bronze.load")
        cases.same(one, "2 lists", found=lambda: both(store), expected="1 row per member and term")
        cases.same(
            one,
            "the old list beside them",
            found=lambda: f"{len(store.rows('bronze.sejm_mps'))} and {len(rows(store))} rows",
            expected="2 and 4 rows",
        )

        def again() -> str:
            before = rows(store)
            store.step("sejm", "bronze.load")
            return f"{len(rows(store)) - len(before)} rows" if before else "no table"

        cases.same(two, "second time", found=again, expected="0 rows")
        cases.same(three, 'field "email"', found=lambda: refused(store), expected="refused: email")

        def newer() -> str:
            store.land("sejm", "term10_members", members(2, 5), **day(6))
            store.step("sejm", "bronze.load")
            return str(sorted({row[1] for row in rows(store) if row[0] == "10"}))

        cases.same(two, "a newer list", found=newer, expected="['2', '3', '4', '5']")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
