"""Scenario check of DIM-029: an area whose status or name changes gets a new version with the date of the register.

Written by the architect before the code.

gold.dim_geography (poc_dim_geography.sql) keeps its rows and columns and gets the last column

    valid_from  date  the official start of the area of today: valid_from of silver.prg_units (its codes are the TERYT
                      codes; unit_level kraj, wojewodztwo, powiat, gmina) for Poland and its units, 2027-01-01 for a
                      region with nuts_relation from_2027, else empty

gold.dim_geography_version (warehouse/models/gold/dimensions/dim_geography_version.sql) has one row per area and
version, made from gold.dim_geography and from its own rows of before:

    geography_version_sk   poc_sk('geography_version', [geography_version_key])
    geography_version_key  <area_key>|<valid_from as 2026-01-01>
    area_key               stays the same when the status changes: 'TERC:' and the first six digits for a commune with
                           the type 1, 2 or 3, else the geography_key
    geography_key, name, level_name, teryt_unit_type   as gold.dim_geography has them in this version
    valid_from             first day
    valid_to               last day; empty for the open version
    start_basis            'official' or 'not official'
    is_current             true for the open version
    is_special, is_inferred   the special members _T, _Z, _X and _U have one row each: the key is their name, the dates
                           and start_basis are empty, is_current is true

The rules of a build, for each area that is not a special member:
- An area seen for the first time starts at valid_from of gold.dim_geography with 'official', and where that is empty
  at 1995-01-01, the first period we have, with 'not official'.
- When geography_key, name, level_name or teryt_unit_type differ from the open version, the open version ends the day
  before the new one starts. The new one is 'official' and starts at valid_from of gold.dim_geography when that is later
  than the start of the open version, else at teryt_state_date when that is later; when neither is, the open
  version takes the new values and keeps its dates.
- An area with a TERYT code (area_key begins with TERC:) that gold.dim_geography no longer has ends the day before the
  newest teryt_state_date. Every other version stays exactly as it is, so a second build changes nothing.

The materialization "table" empties the table before it writes the new rows. The rows of before have to be copied into
a table in memory first (a pre_hook), or the versions are lost.

The macro before_replace__area_version(relation, copy) in warehouse/macros/rules/dimensions/area_version.sql answers
only for gold.dim_geography_version: a row with the column reason, '<area_key> overlaps', per area that has two versions
with a common day, in the order of area_key (an open version has no end). OPER-030 asks it before every exchange.

The description file has table_type conformed_dimension and rows_at_most.
"""

from __future__ import annotations

from datetime import date, timedelta

from ops.proof.cases import Cases
from ops.proof.product import Product
from ops.proof.store import Store
from ops.proof.worlds.dimensions_area_version import AREA, BEFORE, CHANGE, LATER, TABLE, Versions

PROVES = [
    "warehouse/models/gold/poc_dim_geography.sql",
    "warehouse/models/gold/dimensions/dim_geography_version.sql",
    "warehouse/models/gold/dimensions/_dim_geography_version.yml",
    "warehouse/macros/rules/dimensions/area_version.sql",
]


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        table = Versions(store, product)

        town = {"geography_key": "TERC:0201021", "teryt_unit_type": "gmina miejska", "valid_from": CHANGE}
        village = ("TERC:0201022", "gmina wiejska", BEFORE, CHANGE - timedelta(days=1), "official", False)
        both = [village, ("TERC:0201021", "gmina miejska", CHANGE, None, "official", True)]
        cases.same(
            "S-DIM-029-1",
            "village commune until 2025-12-31, town from 2026-01-01",
            found=lambda: table.first() or table.build(**town) or table.shape(AREA),
            expected="2 rows, no gap, no overlap",
        )
        cases.same("S-DIM-029-1", "the two versions", found=lambda: table.dates(AREA), expected=both)
        cases.same("S-DIM-029-2", "2025", found=lambda: table.at(date(2025, 7, 1)), expected="village commune")
        cases.same(
            "S-DIM-029-2", "the last day", found=lambda: table.at(date(2025, 12, 31)), expected="village commune"
        )
        cases.same("S-DIM-029-2", "2026", found=lambda: table.at(CHANGE), expected="town")
        renamed = {**town, "name": "Bolesławiec Nowy", "teryt_state_date": LATER}
        cases.same(
            "S-DIM-029-1",
            "a new name with the date of the list only, and a county that is gone",
            found=lambda: (
                table.build(without="TERC:2402", **renamed) or (table.dates(AREA)[1:], table.dates("TERC:2402"))
            ),
            expected=(
                [
                    ("TERC:0201021", "gmina miejska", CHANGE, LATER - timedelta(days=1), "official", False),
                    ("TERC:0201021", "gmina miejska", LATER, None, "official", True),
                ],
                [("TERC:2402", "powiat", date(1995, 1, 1), LATER - timedelta(days=1), "not official", False)],
            ),
        )
        before = store.rows(TABLE) if store.exists(TABLE) else []
        cases.same(
            "S-DIM-029-1",
            "the same build again",
            found=lambda: table.build(without="TERC:2402", **renamed) or (len(before) > 0, store.rows(TABLE) == before),
            expected=(True, True),
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
