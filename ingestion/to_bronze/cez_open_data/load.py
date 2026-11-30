#!/usr/bin/env python3
"""Centrum e-Zdrowia open data bronze.load: newest Landing copy of each entity → bronze.cez_open_data_rows.

Each Landing file is one CSV resource of dane.gov.pl (ingestion/to_landing/cez_open_data/). Its column names must be
exactly the entity's layout in LAYOUTS (compared after trimming white space; the order is part of the layout), then
every data row must have that many fields. One Bronze row per data row: the fields as published text in col_1 ...
col_7 in the layout's order (Silver names them by entity), plus the row's position. Encoding UTF-8 (with or without
BOM), else Windows-1250 (the staff-type and ATC files); the delimiter is the one that splits the column-name line
into the layout. The ATC file opens with a title line and an empty line before its column names (PREAMBLE: the title
must start as given). Rejected (bronze.cez_open_data_rejected_files): another layout, a row of another width, or no
data rows. Nothing is interpreted here: ``<5`` (a count below five, suppressed by the publisher) stays text.

Layouts seen in Dev probe 46511551188 (30 Nov 2026), newest resource of each entity.
"""

from __future__ import annotations

import csv
import io
from typing import Any

import pyarrow as pa

from ingestion.common import bulk_bronze

SOURCE = "cez_open_data"
TABLE = "cez_open_data_rows"
REJECTED = "cez_open_data_rejected_files"
WIDTH = 7
LAYOUTS: dict[str, list[str]] = {
    "covid_powiat_daily": ["data_szczepienia", "wojewodztwo", "powiat", "powiat_id", "l_szczep_p_covid"],
    "flu_voivodeship_daily": ["szczep_data", "wojewodztwo", "l_szczep_p_grypie"],
    "vaccination_staff_annual": [
        "rok",
        "typ_pracownika_med",
        "uslugodawca_typ",
        "l_szczepien_p_covid",
        "l_szczepien_p_grypie",
        "l_pracowników_szczep_p_covid",
        "l_pracowników_szczep_p_grypie",
    ],
    "rx_voivodeship_monthly": ["rok", "mc", "wojewodztwo", "status_realizacji", "liczba_recept"],
    "rx_atc_monthly": ["ATC", "Rok", "Miesiąc", "Liczba_recept"],
}
# entity → the start of its title line; the line after it must be empty (only delimiters).
PREAMBLE = {"rx_atc_monthly": "Liczba wystawionych recept farmaceutycznych w aptekach"}
COLUMNS = [
    ("entity", "VARCHAR"),
    *[(f"col_{n}", "VARCHAR") for n in range(1, WIDTH + 1)],
    *bulk_bronze.PROVENANCE,
    ("source_row_number", "BIGINT"),  # data row number in the file, from 1 (after the column names)
]
ARROW = bulk_bronze.arrow_schema(COLUMNS)


def text_of(body: bytes) -> str:
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        return body.decode("cp1250")


def rows_of(entity: str, body: bytes) -> list[list[str]]:
    """The data rows of one file, each as the layout's fields; ValueError for anything else."""
    if entity not in LAYOUTS:
        raise ValueError(f"unknown entity {entity!r}")
    layout = LAYOUTS[entity]
    lines = text_of(body).splitlines()
    skip = 0
    if entity in PREAMBLE:
        if len(lines) < 3 or not lines[0].startswith(PREAMBLE[entity]) or lines[1].strip(";, ") != "":
            raise ValueError(f"no title line {PREAMBLE[entity]!r} and empty line: {lines[:2]!r}")
        skip = 2
    header_line = lines[skip] if len(lines) > skip else ""
    for delimiter in (",", ";"):
        header = next(csv.reader([header_line], delimiter=delimiter))
        if [h.strip() for h in header] == layout:
            break
    else:
        raise ValueError(f"column names {header_line[:200]!r} are not the layout of {entity}: {layout}")
    rows = list(csv.reader(io.StringIO("\n".join(lines[skip + 1 :])), delimiter=delimiter))
    while rows and not any(f.strip() for f in rows[-1]):
        rows.pop()  # trailing empty lines
    if not rows:
        raise ValueError("no data rows")
    for n, row in enumerate(rows, start=1):
        if len(row) != len(layout):
            raise ValueError(f"data row {n} has {len(row)} fields, the layout {len(layout)}: {row[:8]!r}")
    return rows


def decode(body: bytes, receipt: dict[str, Any]) -> pa.Table:
    rows = rows_of(receipt["entity"], body)
    columns: dict[str, list[Any]] = {name: [] for name, _ in COLUMNS}
    for n, row in enumerate(rows, start=1):
        padded = row + [None] * (WIDTH - len(row))
        for i in range(WIDTH):
            columns[f"col_{i + 1}"].append(padded[i])
        columns["source_row_number"].append(n)
    for name, value in bulk_bronze.provenance(receipt).items():
        columns[name] = [value] * len(rows)
    return pa.Table.from_pydict(columns, schema=ARROW)


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: five files of at most about 10 MB."""
    del budget_minutes
    from ingestion.to_landing import cez_open_data as landing

    return bulk_bronze.load(
        SOURCE,
        (namespace, TABLE),
        (namespace, REJECTED),
        COLUMNS,
        decode,
        "rows",
        landing_root=landing_root,
        lake_root="02_bronze" if namespace == "bronze" else namespace,
        specs=[{"entity": e} for e in sorted(landing.held(landing_root))],
    )
