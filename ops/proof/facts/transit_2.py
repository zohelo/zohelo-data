"""Scenario check of FACTS-060: the stops of all cities are one list, their routes another.

Written by the architect before the code. It fills the clean tables of the four cities in the temporary store, builds
gold.dim_transit_stop and gold.dim_transit_route with dbt and reads them. The models read the clean
tables of gtfs_gdansk, gtfs_krakow, gtfs_poznan and gtfs_wroclaw. These are models, so ref('gtfs_gdansk_stops') and
ref('gtfs_gdansk_routes'), never source(). A test such as unique stands once for a column.

Each of the two .sql files begins with the settings: one list with a line per city, its source and its TERC code
(gtfs_gdansk 2261011, gtfs_krakow 1261011, gtfs_poznan 3064011, gtfs_wroclaw 0264011). A loop over that list joins the
macros poc_gtfs_stop_entities and poc_gtfs_route_entities (warehouse/macros/sources/gtfs_gdansk.sql) with "union all".
So the columns are those of the eight old tables, with one more:

    dim_transit_stop    transit_stop_sk = poc_sk('transit_stop', ['stop_key'])
    dim_transit_route   transit_route_sk = poc_sk('transit_route', ['route_key'])

A city whose newest file is broken keeps its last good rows in its clean tables (LOAD-001); the lists take what stands
there, with its source_version, and lose nothing. The properties file gives both `meta: {table_type:
conformed_dimension}` and tests that stop_key and route_key are unique.

Limits of rows (`rows_at_most` in the same file, read by warehouse/declared.py): 26,000 stops and
1,600 routes.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.worlds.facts_transit import Lists, key

PROVES = [
    "warehouse/models/gold/registers/dim_transit_stop.sql",
    "warehouse/models/gold/registers/dim_transit_route.sql",
    "warehouse/models/gold/registers/_transit.yml",
]


def main() -> int:
    """All scenarios of FACTS-060."""
    cases = Cases()
    one = "S-FACTS-060-1"
    three = "S-FACTS-060-3"
    with Store() as store:
        lists = Lists(store)
        whole = lists.build()
        cases.same(one, "four cities", found=whole, expected="sum of the 8 old tables")
    said_of_route = ("route_key", "route_id", "route_long_name", "route_type", "city_geography_key", "transit_route_sk")
    cases.same(
        one,
        "a route with its city and the number of the publisher",
        found=lambda: [
            ", ".join(str(row[column]) for column in said_of_route)
            for row in lists.routes
            if (row["route_id"], row["source_system"]) == ("1", "gtfs_wroclaw")
        ],
        expected=[
            f"gtfs_wroclaw:all:1, 1, wroclaw line, 0, TERC:0264011, {key('transit_route', 'gtfs_wroclaw:all:1')}"
        ],
    )
    cases.same(three, "routes", found=lambda: lists.ages(lists.routes), expected="3 new, 1 kept")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
