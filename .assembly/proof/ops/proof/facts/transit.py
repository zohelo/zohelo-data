"""Scenario check of FACTS-022: the stops of all cities are one list, their routes another.

Written by the architect before the code. It fills the clean tables of the four cities in the temporary store, builds
gold.dim_transit_stop and gold.dim_transit_route with dbt and reads them. The models read silver.<city>_stops and
silver.<city>_routes of gtfs_gdansk, gtfs_krakow, gtfs_poznan and gtfs_wroclaw.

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

from hashlib import md5
from typing import Any

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.tables import fill

PROVES = [
    "warehouse/models/gold/registers/dim_transit_stop.sql",
    "warehouse/models/gold/registers/dim_transit_route.sql",
    "warehouse/models/gold/registers/_transit.yml",
]
STOPS = """feed, stop_id, stop_code, stop_name, stop_lat number, stop_lon number, location_type int, parent_station,
    snapshot_entity, ingested_at"""
ROUTES = "feed, route_id, agency_id, route_short_name, route_long_name, route_type int, snapshot_entity, ingested_at"
CITIES = {"gdansk": "2261011", "krakow": "1261011", "poznan": "3064011", "wroclaw": "0264011"}
OLD, NEW = "20261201T000000Z", "20261227T000000Z"
BROKEN = "poznan"  # its file of 27 December was refused, so its clean tables hold the one of 1 December


def stops(city: str, version: str) -> list[dict[str, Any]]:
    """A few stops of a city; number 101 is in every city, and Kraków has a second feed that uses it too."""
    feeds = ["bus", "tram"] if city == "krakow" else ["all"]
    numbers = {"gdansk": 4, "krakow": 2, "poznan": 3, "wroclaw": 1}[city]
    return [
        {"feed": feed, "stop_id": str(101 + n), "stop_code": f"c{n}", "stop_name": f"{city} {n}", "stop_lat": 50.0 + n,
         "stop_lon": 19.5, "location_type": 0, "source_version": version}
        for feed in feeds
        for n in range(numbers)
    ]  # fmt: skip


def routes(city: str, version: str) -> list[dict[str, Any]]:
    """Two routes of a city: a tram and a bus."""
    return [
        {"feed": "all", "route_id": str(number), "agency_id": "1", "route_short_name": str(number),
         "route_long_name": f"{city} line", "route_type": kind, "source_version": version}
        for number, kind in ((1, 0), (101, 3))
    ]  # fmt: skip


def key(*parts: str) -> int:
    """The surrogate key as the macro poc_sk makes it (warehouse/macros/poc_keys.sql)."""
    number = int(md5("|".join(parts).encode(), usedforsecurity=False).hexdigest()[:16], 16)
    return number - 2**64 if number >= 2**63 else number


class Lists:
    """The two lists, built once from the clean tables of the four cities."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.stops: list[dict[str, Any]] = []
        self.routes: list[dict[str, Any]] = []
        self.old = 0

    def build(self) -> str:
        """Fills the clean tables, builds the lists and compares their length with that of the eight old tables."""
        for city in CITIES:
            version = OLD if city == BROKEN else NEW
            of_stops, of_routes = stops(city, version), routes(city, version)
            fill(self.store, f"silver.gtfs_{city}_stops", STOPS, of_stops)
            fill(self.store, f"silver.gtfs_{city}_routes", ROUTES, of_routes)
            self.old += len(of_stops) + len(of_routes)
        self.store.build("dim_transit_stop", "dim_transit_route")
        self.stops = self.store.rows("gold.dim_transit_stop")
        self.routes = self.store.rows("gold.dim_transit_route")
        found = len(self.stops) + len(self.routes)
        return "sum of the 8 old tables" if found == self.old else f"{found} rows, the old tables have {self.old}"

    def counts(self, rows: list[dict[str, Any]]) -> dict[str, int]:
        """Rows by city."""
        cities = [row["city_geography_key"] for row in rows]
        return {city: cities.count(city) for city in sorted(set(cities))}

    def number(self, stop: str, *sources: str) -> str:
        """How many rows the number of one stop has in these cities."""
        found = [row for row in self.stops if row["stop_id"] == stop and row["source_system"] in sources]
        return f"{len({row['transit_stop_sk'] for row in found})} rows"

    def ages(self, rows: list[dict[str, Any]]) -> str:
        """How many cities show their new file and how many the one before."""
        cities = {
            version: {r["source_system"] for r in rows if r["source_version"] == version} for version in (OLD, NEW)
        }
        return f"{len(cities[NEW])} new, {len(cities[OLD])} kept"


def main() -> int:
    """All scenarios of FACTS-022."""
    cases = Cases()
    one, two, three = (f"S-FACTS-022-{number}" for number in (1, 2, 3))
    with Store() as store:
        lists = Lists(store)
        cases.same(one, "four cities", found=lists.build, expected="sum of the 8 old tables")
    cases.same(
        one,
        "stops and routes of each city",
        found=lambda: [lists.counts(lists.stops), lists.counts(lists.routes)],
        expected=[
            {"TERC:0264011": 1, "TERC:1261011": 4, "TERC:2261011": 4, "TERC:3064011": 3},
            {"TERC:0264011": 2, "TERC:1261011": 2, "TERC:2261011": 2, "TERC:3064011": 2},
        ],
    )
    said = ("stop_key", "source_system", "feed", "stop_id", "stop_code", "stop_name", "stop_lat", "city_geography_key")
    cases.same(
        one,
        "a stop with its city and the number of the publisher",
        found=lambda: [
            ", ".join(str(row[column]) for column in said) for row in lists.stops if row["stop_name"] == "gdansk 1"
        ],
        expected=["gtfs_gdansk:all:102, gtfs_gdansk, all, 102, c1, gdansk 1, 51.0, TERC:2261011"],
    )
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
    cases.same(
        two,
        "stop 101 in two cities",
        found=lambda: lists.number("101", "gtfs_gdansk", "gtfs_wroclaw"),
        expected="2 rows",
    )
    cases.same(
        two,
        "stop 101 in two feeds of one city",
        found=lambda: lists.number("101", "gtfs_krakow"),
        expected="2 rows",
    )
    cases.same(
        two,
        "every stop has a key of its own, made of its number, feed and city",
        found=lambda: (
            sorted(row["transit_stop_sk"] for row in lists.stops)
            == sorted(key("transit_stop", row["stop_key"]) for row in lists.stops)
            != []
        ),
        expected=True,
    )
    cases.same(
        three,
        "stops when the file of one city is broken",
        found=lambda: lists.ages(lists.stops),
        expected="3 new, 1 kept",
    )
    cases.same(three, "routes", found=lambda: lists.ages(lists.routes), expected="3 new, 1 kept")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
