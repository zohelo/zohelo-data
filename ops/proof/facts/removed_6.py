"""Scenario check of FACTS-039: old tables are removed, stops and routes of single cities.

Written by the architect before the change. The .sql files are removed by script. In the description files the entries
of the removed models go with their columns and tests; the entries of all other models stay as they are. The rows are in
gold.dim_transit_stop and gold.dim_transit_route (FACTS-022).

Not part of this issue: `gold:` and `size_guard` in ingestion/sources, the lists in ops/gold_shape.yaml (a name that no
program builds any more has no effect there), comments in programs, and the stored tables, which the weekly step for
unused tables lists.
"""

from __future__ import annotations

from ops.proof.removed import Removal, prove

CITIES = ("gdansk", "krakow", "poznan", "wroclaw")
PROVES = [
    "warehouse/models/gold/_gtfs_gdansk.yml",
    "warehouse/models/gold/_gtfs_krakow.yml",
    "warehouse/models/gold/_gtfs_poznan.yml",
    "warehouse/models/gold/_gtfs_wroclaw.yml",
    "warehouse/models/gold/transit_stops_gtfs_gdansk.sql",
    "warehouse/models/gold/transit_stops_gtfs_krakow.sql",
    "warehouse/models/gold/transit_stops_gtfs_poznan.sql",
    "warehouse/models/gold/transit_stops_gtfs_wroclaw.sql",
    "warehouse/models/gold/transit_routes_gtfs_gdansk.sql",
    "warehouse/models/gold/transit_routes_gtfs_krakow.sql",
    "warehouse/models/gold/transit_routes_gtfs_poznan.sql",
    "warehouse/models/gold/transit_routes_gtfs_wroclaw.sql",
]
REMOVAL = Removal(
    models=[f"transit_{kind}_gtfs_{city}" for city in CITIES for kind in ("stops", "routes")],
    stays={f"poc_build_gtfs_{city}": 8 for city in CITIES},
    new=["dim_transit_stop", "dim_transit_route"],
)


def main() -> int:
    """The three scenarios of FACTS-039."""
    return prove(
        "FACTS-039",
        REMOVAL,
        matches="0 matches",
        clean="0 errors, 0 warnings on missing models",
        unchanged="0 differences",
    )


if __name__ == "__main__":
    raise SystemExit(main())
