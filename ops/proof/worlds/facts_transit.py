"""What the checks of FACTS-022 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from hashlib import md5
from typing import Any

from ops.proof.filled import fill
from ops.proof.present import present
from ops.proof.store import Store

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
        self.store.build(*(present("dim_transit_stop", "dim_transit_route") or ["dim_transit_stop"]))
        self.stops = self.store.rows("gold.dim_transit_stop") if present("dim_transit_stop") else []
        self.routes = self.store.rows("gold.dim_transit_route") if present("dim_transit_route") else []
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
