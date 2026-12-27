"""Scenario check of DIM-017: the facts about an area stand in gold.dim_geography, its neighbours in a bridge beside it.

Written by the architect before the code.

gold.dim_geography (poc_dim_geography.sql) keeps its rows and columns and gets these last columns, worked out as
geo_unit.sql and geo_unit_wikidata.sql do it today, but from the clean tables themselves:

    from silver.prg_units (levels kraj, wojewodztwo, powiat, gmina; kraj is the area PL)
        area_km2, area_includes_sea, centroid_lon, centroid_lat
    from silver.wikidata_terc_attributes (by the TERYT code)
        wikidata_qid, population, population_date, website, wikipedia_pl, wikipedia_en

They are empty for an area that the table in question does not have. The number of neighbours is not taken over: it is a
count of the bridge. The model needs the setting pre_hook of geo_unit.sql for the functions on borders.

geo_neighbour.sql keeps the name of its file; its table is called bridge_geography_neighbour. The models geo_unit and
geo_unit_wikidata are removed. The published borders (geo/<level>.geojson, warehouse/publish.py) are written from
silver.prg_units and gold.dim_geography as before.
"""

from __future__ import annotations

from datetime import date
from hashlib import sha256
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.geography import put_borders, put_parents, put_wikidata, square
from ops.proof.product import tables
from ops.proof.store import ROOT, Store

PROVES = ["warehouse/models/gold/poc_dim_geography.sql", "warehouse/models/gold/geo_neighbour.sql"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
MODELS = ROOT / "warehouse" / "models" / "gold"
OLD_MODELS = ("geo_unit", "geo_unit_wikidata")
SIDE = 1 / 32  # degrees; squares of this size meet exactly
ROWS, COLUMNS = 10, 220  # a field of communes with as many neighbours as Poland has: 16,224 rows
QID = "Q270"
FACTS = [
    "area_km2", "area_includes_sea", "centroid_lon", "centroid_lat", "wikidata_qid", "population", "population_date",
    "website", "wikipedia_pl", "wikipedia_en",
]  # fmt: skip
WIKIDATA = [
    {"property": "qid", "value_text": QID},
    {"property": "label_pl", "value_text": "Warszawa"},
    {"property": "population", "value_text": "1860281", "value_number": 1860281.0, "point_in_time": date(2024, 6, 30)},
    {"property": "website", "value_text": "https://um.warszawa.pl/"},
    {"property": "wikipedia_pl", "value_text": "https://pl.wikipedia.org/wiki/Warszawa"},
    {"property": "wikipedia_en", "value_text": "https://en.wikipedia.org/wiki/Warsaw"},
]


def field() -> list[tuple[str, str, str, float, bytes]]:
    """Communes side by side in a field."""
    return [
        ("gmina", f"{row:02}{column:04}2", "Field", 1.0, square(15 + column * SIDE, 50 + row * SIDE, SIDE))
        for row in range(ROWS)
        for column in range(COLUMNS)
    ]


def neighbours(store: Store) -> str:
    """The table with its rows; a side in common is a rook, a corner in common a queen."""
    put_borders(store, field())
    tables(store, "geo_neighbour")
    name = "bridge_geography_neighbour"
    rows = store.rows(f"gold.{name}")
    lines = 2 * ((ROWS - 1) * COLUMNS + ROWS * (COLUMNS - 1))
    kinds = [row["contiguity"] for row in rows]
    right = kinds.count("rook") == lines and kinds.count("queen") == len(rows) - lines
    corner = sorted(row["neighbour_key"] for row in rows if row["geography_key"] == "TERC:0000002")
    beside = corner == ["TERC:0000012", "TERC:0100002", "TERC:0100012"]
    return f"{name}, {len(rows):,} rows" + ("" if right and beside else ", but other ones than before")


def described(area: dict[str, Any]) -> str:
    """The middle of the square of Warszawa is at 21.05, 52.25."""
    near = abs(area["centroid_lon"] - 21.05) < 0.001 and abs(area["centroid_lat"] - 52.25) < 0.001
    return f"{'middle point' if near else 'a wrong point'}, {area['area_km2']:.0f} km2"


def borders(geography: list[dict[str, Any]]) -> str:
    """The published files for a made-up country, written by the product, against those of before."""
    import pyarrow as pa

    from warehouse import publish

    counts = (("kraj", 1), ("wojewodztwo", 16), ("powiat", 380), ("gmina", 2479))
    units, names = [], []
    for level, count in counts:
        for number in range(count):
            code = "0" if level == "kraj" else f"{number:0{ {'wojewodztwo': 2, 'powiat': 4}.get(level, 7) }}"
            place = square(14 + number % 90 / 8, 49 + number // 90 / 8, 1 / 8)
            units.append({"unit_level": level, "teryt_code": code, "geometry_wkb": place})
            area = "PL" if level == "kraj" else f"TERC:{code}"
            names.append({"geography_key": area, "name_pl": f"Name {code}", "name_en": None, "parent_key": "PL"})
    columns = list(geography[0])
    given = pa.Table.from_pylist([{**dict.fromkeys(columns), **name} for name in names])
    written: dict[str, bytes] = {}
    with mock.patch.object(publish, "put", lambda _client, name, body, *_: written.update({name: body}) or len(body)):
        publish.geo(None, "v2/", pa.Table.from_pylist(units), given)
    digest = sha256(b"".join(name.encode() + written[name] for name in sorted(written))).hexdigest()[:16]
    left = [name for name in OLD_MODELS if (MODELS / f"{name}.sql").exists()]
    return f"{0 if digest == BEFORE else len(written)} differences" + (f", {' and '.join(left)} left" if left else "")


BEFORE = "a31a2ad41f513714"


def main() -> int:
    cases = Cases()
    with Store() as store:
        cases.same(
            "S-DIM-017-1",
            "geo_neighbour",
            found=lambda: neighbours(store),
            expected="bridge_geography_neighbour, 16,224 rows",
        )
        put_parents(store)
        put_borders(
            store,
            [
                ("kraj", "0", "Polska", 31270500.0, square(19, 51, 1)),
                ("gmina", "1465011", "Warszawa", 51724.0, square(21, 52.2)),
                ("obreb_ewidencyjny", "1465011", "Warszawa", 1.0, square(21, 52.2)),
            ],
        )
        put_wikidata(store, [{"terc_code": "1465011", "unit_level": "gmina", "qid": QID, **row} for row in WIKIDATA])
        tables(store, "poc_dim_geography")
        rows = store.rows("gold.dim_geography")
        areas = {row["geography_key"]: row for row in rows}
        cases.same(
            "S-DIM-017-2",
            "TERC:1465011",
            found=lambda: described(areas["TERC:1465011"]),
            expected="middle point, 517 km2",
        )
        cases.same(
            "S-DIM-017-2",
            "the facts of Wikidata",
            found=lambda: [areas["TERC:1465011"][name] for name in ["area_includes_sea", *FACTS[4:]]],
            expected=[
                False, QID, 1860281.0, date(2024, 6, 30), "https://um.warszawa.pl/",
                "https://pl.wikipedia.org/wiki/Warszawa", "https://en.wikipedia.org/wiki/Warsaw",
            ],
        )  # fmt: skip
        cases.same(
            "S-DIM-017-2",
            "the country",
            found=lambda: (areas["PL"]["area_km2"], areas["PL"]["area_includes_sea"], areas["PL"]["wikidata_qid"]),
            expected=(312705.0, True, None),
        )
        cases.same(
            "S-DIM-017-2",
            "an area without facts, and one row per area",
            found=lambda: ([areas["DE"][name] for name in FACTS], len(rows), len(areas), list(rows[0])[-len(FACTS) :]),
            expected=([None] * len(FACTS), 212, 212, FACTS),
        )
        cases.same("S-DIM-017-3", "border files", found=lambda: borders(rows), expected="0 differences")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
