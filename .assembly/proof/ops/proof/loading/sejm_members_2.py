"""Scenario check of LOAD-023: names and terms of the members of the Sejm are loaded.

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
from ops.proof.worlds.loading_sejm_members import day, described, members

PROVES = [
    "ingestion/to_bronze/sejm/load.py",
    "ingestion/to_bronze/sejm/__init__.py",
    "warehouse/models/bronze/sejm.yml",
]


def main() -> int:
    """All scenarios of LOAD-023."""
    cases = Cases()
    one = "S-LOAD-023-1"
    with Store() as store:
        store.land("sejm", "term9_members", members(1, 2), **day(1))
        store.land("sejm", "term10_members", members(2, 3), **day(1))
        old = [{key: value for key, value in one.items() if "Name" not in key} for one in json.loads(members(2, 3))]
        store.land(
            "sejm", "term10_mps", json.dumps([{**one, "districtName": "Chełm"} for one in old]).encode(), **day(1)
        )
        store.step("sejm", "bronze.load")
        cases.same(one, "the description", found=described, expected="described")

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
