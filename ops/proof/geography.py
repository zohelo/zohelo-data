"""A small set of clean tables from which gold.dim_geography is built in the temporary store.

    with Store() as store:
        put_parents(store)
        tables(store, "poc_dim_geography")

The areas are real ones. Only Jasienica in the county of Wołomin is made up: the proof of the names needs two communes
with one name.
"""

from __future__ import annotations

import csv
from datetime import date
import struct
from typing import Any

from ops.proof.store import ROOT, Store

STATE = date(2026, 1, 1)
# TERYT: code, type, name
UNITS = [
    ("02", "województwo", "DOLNOŚLĄSKIE"),
    ("0201", "powiat", "bolesławiecki"),
    ("0201011", "gmina miejska", "Bolesławiec"),
    ("0201022", "gmina wiejska", "Bolesławiec"),
    ("04", "województwo", "KUJAWSKO-POMORSKIE"),
    ("0461", "miasto na prawach powiatu", "Bydgoszcz"),
    ("0461011", "gmina miejska", "Bydgoszcz"),
    ("14", "województwo", "MAZOWIECKIE"),
    ("1434", "powiat", "wołomiński"),
    ("1434152", "gmina wiejska", "Jasienica"),
    ("1465", "miasto stołeczne, na prawach powiatu", "Warszawa"),
    ("1465011", "gmina miejska, miasto stołeczne", "Warszawa"),
    ("24", "województwo", "ŚLĄSKIE"),
    ("2402", "powiat", "bielski"),
    ("2402052", "gmina wiejska", "Jasienica"),
]
GEO = {
    "PL": "Poland", "DE": "Germany", "EL": "Greece", "UK": "United Kingdom", "PL6": "Makroregion północny",
    "PL61": "Kujawsko-pomorskie", "DE1": "Baden-Württemberg", "DE11": "Stuttgart", "DE111": "Stuttgart, Stadtkreis",
    "EU": "European Union", "EU27_2020": "European Union - 27 countries (from 2020)",
    "EA20": "Euro area - 20 countries",
}  # fmt: skip
ECONOMIES = [
    ("PL", "Poland", "POL", "Europe & Central Asia", "High income"),
    ("DE", "Germany", "DEU", "Europe & Central Asia", "High income"),
    ("GR", "Greece", "GRC", "Europe & Central Asia", "High income"),
    ("1W", "World", "WLD", None, None),
]


def teryt(units: list[tuple[str, str, str]] | None = None) -> list[dict[str, Any]]:
    """The rows of silver.teryt_terc for these units."""
    levels = {2: "wojewodztwo", 4: "powiat", 7: "gmina"}
    return [
        {
            "terc_code": code,
            "unit_level": levels[len(code)],
            "woj_code": code[:2],
            "pow_code": code[2:4] or None,
            "gmi_code": code[4:6] or None,
            "gmina_type_code": code[6:] or None,
            "name_pl": name,
            "unit_type_pl": kind,
            "state_date": STATE,
            "catalogue_date": STATE,
            "raw_sha256": "0" * 64,
        }
        for code, kind, name in units or UNITS
    ]


def nuts(added: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The rows of the list nuts_pl of today, with the column valid_from, and some more."""
    with open(ROOT / "warehouse/seeds/nuts_pl.csv", encoding="utf-8", newline="") as file:
        rows = [{name: value or None for name, value in row.items()} for row in csv.DictReader(file)]
    rows = [row for row in rows if row["relation"] != "from_2027"] + (added or [])
    return [
        {**row, "nuts_level": int(row["nuts_level"] or 0), "valid_from": _day(row.get("valid_from"))} for row in rows
    ]


def _day(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def nuts_2027(code: str, name: str, related: str) -> dict[str, Any]:
    """A row of nuts_pl for a code that is new in 2027."""
    return {
        "nuts_code": code, "nuts_level": len(code) - 2, "name_en": name, "last_version": "NUTS 2027",
        "geography_key": f"NUTS:{code}", "relation": "from_2027", "related_keys": related, "evidence": "sample",
        "valid_from": "2027-01-01",
    }  # fmt: skip


def square(west: float, south: float, side: float = 0.1) -> bytes:
    """The border of a square area in degrees, as the bytes that silver.prg_units holds."""
    east, north = west + side, south + side
    points = [(west, south), (east, south), (east, north), (west, north), (west, south)]
    return (
        struct.pack("<BII", 1, 3, 1) + struct.pack("<I", len(points)) + b"".join(struct.pack("<dd", *p) for p in points)
    )


def put_borders(store: Store, areas: list[tuple[str, str, str, float, bytes]]) -> None:
    """silver.prg_units: level, code, name, size in hectares and border of each area."""
    names = ("unit_level", "teryt_code", "name_pl", "area_ha", "geometry_wkb")
    more = {"valid_from": date(2012, 9, 26), "source_version": "20260101T000000Z"}
    store.put("silver.prg_units", [{**dict(zip(names, area, strict=True)), **more} for area in areas])


def put_wikidata(store: Store, values: list[dict[str, Any]]) -> None:
    """silver.wikidata_terc_attributes: one row per unit and property."""
    import pyarrow as pa

    texts = ("terc_code", "unit_level", "qid", "property", "value_text", "unit_qid", "source_version", "raw_sha256")
    numbers = ("value_number", "lon", "lat")
    whole = ("candidates", "tied")
    types = [(texts, pa.string()), (numbers, pa.float64()), (whole, pa.int64()), (("point_in_time",), pa.date32())]
    schema = pa.schema([(name, kind) for names, kind in types for name in names])
    basis = {"candidates": 1, "tied": 1, "source_version": "20260101T000000Z"}
    store.put("silver.wikidata_terc_attributes", [{**basis, **value} for value in values], schema)


def put_parents(
    store: Store,
    added: list[dict[str, Any]] | None = None,
    *,
    units: list[tuple[str, str, int]] | None = None,
    teryt_units: list[tuple[str, str, str]] | None = None,
) -> None:
    """The tables which the list of areas reads, also those that DIM-002 and DIM-017 add; put_borders and put_wikidata
    replace the last two. `units`: more units of BDL, as unit id, name and level."""
    import pyarrow as pa

    codes = nuts(added)
    texts = [(name, pa.string()) for name in codes[0] if name not in ("nuts_level", "valid_from")]
    schema = pa.schema([texts[0], ("nuts_level", pa.int32()), *texts[1:], ("valid_from", pa.date32())])
    for group in ("gold", "meta"):  # dbt loads this list; OPER-033 moves it from gold to meta
        store.put(f"{group}.nuts_pl", codes, schema)
    store.put("silver.teryt_terc", teryt(teryt_units))
    store.put(
        "silver.eurostat_codes", [{"codelist_id": "GEO", "code": code, "name_en": name} for code, name in GEO.items()]
    )
    names = ("iso2_code", "short_name", "economy_code", "region", "income_group")
    store.put("silver.wdi_countries", [dict(zip(names, row, strict=True)) for row in ECONOMIES])
    regions = {row["geography_key"]: row["name_en"] for row in codes if row["relation"] == "current"}
    regional = [(key[4:], name, 4) for key, name in regions.items() if key.startswith("BDL:")]
    store.put(
        "silver.bdl_units",
        [
            {"unit_id": unit, "name": name, "level": level}
            for unit, name, level in [("000000000000", "POLSKA", 0), *regional, *(units or [])]
        ],
    )
    put_borders(store, [("kraj", "0", "Polska", 31270500.0, square(19, 52))])
    region = {"terc_code": "02", "unit_level": "wojewodztwo", "qid": "Q54150"}
    put_wikidata(store, [{**region, "property": "qid", "value_text": "Q54150"}])  # DuckDB cannot read an empty table
