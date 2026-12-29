"""Scenario check of DIM-002: an area whose status or name changes gets a new version with the date of the register.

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

Here only the macro is asked. `relation` is a relation of dbt (relation.schema, relation.identifier); `copy` is the name
of a table with the new rows, so the query reads `from {{ copy }}`.
"""

from __future__ import annotations

from datetime import date

from ops.proof.cases import Cases
from ops.proof.product import Product
from ops.proof.store import Store
from ops.proof.worlds.dimensions_area_version import CHANGE, LATER, TABLE, Versions

PROVES = ["warehouse/models/gold/poc_dim_geography.sql", "warehouse/macros/rules/dimensions/area_version.sql"]


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        table = Versions(store, product)

        store.rows(TABLE) if store.exists(TABLE) else []
        old, new = (date(2020, 1, 1), date(2026, 1, 30)), (CHANGE, None)
        cases.same(
            "S-DIM-002-4",
            "overlap of 30 days",
            found=lambda: table.refused([("TERC:0201", *old), ("TERC:0201", *new), ("TERC:14", *old)]),
            expected="stopped: TERC:0201 overlaps",
        )
        cases.same(
            "S-DIM-002-4",
            "one common day, two open versions and a version after another",
            found=lambda: table.refused(
                [
                    ("B", *old),
                    ("B", old[1], None),
                    ("A", *new),
                    ("A", LATER, None),
                    ("C", *old),
                    ("C", date(2026, 1, 31), None),
                ]
            ),
            expected="stopped: A overlaps; B overlaps",
        )
        cases.same(
            "S-DIM-002-4",
            "another table is not asked",
            found=lambda: table.refused([("TERC:0201", *old), ("TERC:0201", *new)], "gold.dim_other"),
            expected="not stopped",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
