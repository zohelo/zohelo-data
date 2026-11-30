#!/usr/bin/env python3
"""OpenStreetMap Poland bronze.load: the newest landed counts of every voivodeship → bronze.osm_poland_tag_counts.

A Landing file is one voivodeship extract of the owner's release ``osm-poland-YYYY-MM`` reduced before Landing to the
number of OSM objects per kind (node, way, relation), tag key of the closed list and value as tagged
(ingestion/to_landing/osm_poland/extract.py). One Bronze row per kind x key x value, values as text, with the
voivodeship, its TERC code, the release, the extract date and the objects read per kind. A document of another shape
(source, voivodeship vs entity, key list, fields, a key outside the list, a kind other than node/way/relation, a
count that is not a positive integer, a row twice) is rejected into bronze.osm_poland_rejected_files.
Every landed copy is loaded (``all_versions``): each release is a snapshot of its own, so Bronze keeps the counts of
every extract date. Shared loader: ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

import json
from typing import Any

import pyarrow as pa

from ingestion.common import bulk_bronze
from ingestion.to_landing.osm_poland import extract

SOURCE = extract.SOURCE
TABLE = "osm_poland_tag_counts"
KINDS = {"node", "way", "relation"}
COLUMNS = [
    ("entity", "VARCHAR"),
    ("voivodeship", "VARCHAR"),
    ("terc", "VARCHAR"),
    ("release_tag", "VARCHAR"),
    ("extract_date", "VARCHAR"),
    ("kind", "VARCHAR"),
    ("tag_key", "VARCHAR"),
    ("tag_value", "VARCHAR"),
    ("objects", "VARCHAR"),
    ("objects_read_kind", "VARCHAR"),
    *bulk_bronze.PROVENANCE,
    ("source_row_number", "BIGINT"),
]


def decode(body: bytes, receipt: dict[str, Any]) -> pa.Table:
    doc = json.loads(body)
    if doc.get("source") != SOURCE or doc.get("fields") != ["kind", "key", "value", "objects"]:
        raise ValueError(f"not a {SOURCE} counts document")
    name = str(doc.get("voivodeship", ""))
    if name not in extract.VOIVODESHIPS or extract.entity(name) != receipt["entity"]:
        raise ValueError(f"voivodeship {name!r} is not the entity {receipt['entity']}")
    if doc.get("terc") != extract.VOIVODESHIPS[name] or doc.get("keys") != extract.KEYS:
        raise ValueError("TERC code or key list differs from the code's")
    totals = doc.get("objects_read") or {}
    if set(totals) - KINDS or not doc.get("rows"):
        raise ValueError(f"objects read {sorted(totals)}, or no rows")
    base = bulk_bronze.provenance(receipt)
    seen, rows = set(), []
    for n, row in enumerate(doc["rows"], start=1):
        kind, key, value, objects = row
        if kind not in KINDS or key not in extract.KEYS or not value:
            raise ValueError(f"row {n}: kind or key outside the closed lists, or an empty value")
        if not isinstance(objects, int) or objects < 1:
            raise ValueError(f"row {n}: count is not a positive integer")
        if (kind, key, value) in seen:
            raise ValueError(f"row {n}: kind x key x value twice")
        seen.add((kind, key, value))
        rows.append(
            {
                **base,
                "voivodeship": name,
                "terc": doc["terc"],
                "release_tag": doc.get("release"),
                "extract_date": doc.get("extract_date"),
                "kind": kind,
                "tag_key": key,
                "tag_value": value,
                "objects": str(objects),
                "objects_read_kind": str(totals.get(kind)),
                "source_row_number": n,
            }
        )
    return pa.Table.from_pylist(rows, schema=bulk_bronze.arrow_schema(COLUMNS))


def load(landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    return bulk_bronze.load(
        SOURCE,
        (namespace, TABLE),
        (namespace, f"{SOURCE}_rejected_files"),
        COLUMNS,
        decode,
        "tag_counts",
        landing_root=landing_root,
        lake_root="02_bronze" if namespace == "bronze" else namespace,
        all_versions=True,  # every release is a snapshot of its own (counts over time); each copy is kept
        specs=extract.specs(),
    )
