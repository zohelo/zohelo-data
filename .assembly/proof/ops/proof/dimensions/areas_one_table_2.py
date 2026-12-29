"""Scenario check of DIM-041: the facts about an area stand in gold.dim_geography, its neighbours in a bridge beside it.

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
geo_unit_wikidata are removed. The published borders (geo/<level>.geojson, geo() of
warehouse/publish_parts/files_v1.py) are written from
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
QID = "Q270"
WIKIDATA = [
    {"property": "qid", "value_text": QID},
    {"property": "label_pl", "value_text": "Warszawa"},
    {"property": "population", "value_text": "1860281", "value_number": 1860281.0, "point_in_time": date(2024, 6, 30)},
    {"property": "website", "value_text": "https://um.warszawa.pl/"},
    {"property": "wikipedia_pl", "value_text": "https://pl.wikipedia.org/wiki/Warszawa"},
    {"property": "wikipedia_en", "value_text": "https://en.wikipedia.org/wiki/Warsaw"},
]


def borders(geography: list[dict[str, Any]]) -> str:
    """The published files for a made-up country, written by the product, against those of before."""
    import pyarrow as pa

    from warehouse.publish_parts import files_v1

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
    with mock.patch.object(files_v1, "put", lambda _client, name, body, *_: written.update({name: body}) or len(body)):
        files_v1.geo(None, "v2/", pa.Table.from_pylist(units), given)
    digest = sha256(b"".join(name.encode() + written[name] for name in sorted(written))).hexdigest()[:16]
    left = [name for name in OLD_MODELS if (MODELS / f"{name}.sql").exists()]
    return f"{0 if digest == BEFORE else len(written)} differences" + (f", {' and '.join(left)} left" if left else "")


BEFORE = "a31a2ad41f513714"


def main() -> int:
    cases = Cases()
    with Store() as store:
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
        cases.same("S-DIM-041-3", "border files", found=lambda: borders(rows), expected="0 differences")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
