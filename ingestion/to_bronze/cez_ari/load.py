#!/usr/bin/env python3
"""Centrum e-Zdrowia ARI report bronze.load: newest Landing copy → bronze.cez_ari_rows.

The Landing file is the newest CSV resource of dane.gov.pl dataset 3413 (ingestion/to_landing/cez_ari/). Its column
names must be exactly LAYOUT (compared after trimming white space; the order is part of the layout), delimiter ';',
then every data row must have that many fields. One Bronze row per data row: the fields as published text, under the
file's own column names, plus the row's position. Encoding UTF-8 (with or without BOM; the 2023 resource), else
Windows-1250 (the resource of 16 Sep 2024). The rows are parsed by Arrow's CSV reader, every column as text (no
per-cell Python). Rejected (bronze.cez_ari_rejected_files): another layout, a row of another width, or no data rows.
Nothing is interpreted here: powiat codes without their leading zero ('201') and the age groups a spreadsheet turned
into dates ('05.wrz', 'paź.14') stay as published; Silver reads them.

Layout seen in Dev probe 46566716265 (1 Dec 2026), both CSV resources.
"""

from __future__ import annotations

import io
from typing import Any

import pyarrow as pa
import pyarrow.csv as pacsv

from ingestion.common import bulk_bronze

SOURCE = "cez_ari"
TABLE = "cez_ari_rows"
REJECTED = "cez_ari_rejected_files"
LAYOUT = [
    "sezon",
    "tydzien_sezonu",
    "rok_tydzien",
    "grupa_wiekowa",
    "teryt_pow",
    "lb_zdarzen_med_ari",
    "lb_zdarzen_med",
]
DELIMITER = ";"
COLUMNS = [
    ("entity", "VARCHAR"),
    *[(name, "VARCHAR") for name in LAYOUT],
    *bulk_bronze.PROVENANCE,
    ("source_row_number", "BIGINT"),  # data row number in the file, from 1 (after the column names)
]
ARROW = bulk_bronze.arrow_schema(COLUMNS)


def text_of(body: bytes) -> str:
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        return body.decode("cp1250")


def rows_of(body: bytes) -> pa.Table:
    """The data rows of one file as text columns named by LAYOUT; ValueError for anything else."""
    text = text_of(body)
    header_line, _, rest = text.partition("\n")
    header = [h.strip() for h in header_line.rstrip("\r").split(DELIMITER)]
    if header != LAYOUT:
        raise ValueError(f"column names {header_line[:200]!r} are not the layout {LAYOUT}")
    try:
        table = pacsv.read_csv(
            io.BytesIO(rest.encode("utf-8")),
            read_options=pacsv.ReadOptions(column_names=LAYOUT, block_size=1 << 24),
            parse_options=pacsv.ParseOptions(delimiter=DELIMITER, ignore_empty_lines=True),
            convert_options=pacsv.ConvertOptions(column_types={name: pa.string() for name in LAYOUT}),
        )
    except pa.ArrowInvalid as exc:  # a row of another width, an unclosed quote
        raise ValueError(f"rows do not fit the layout ({len(LAYOUT)} fields): {str(exc)[:300]}") from exc
    if table.num_rows == 0:
        raise ValueError("no data rows")
    return table


def decode(body: bytes, receipt: dict[str, Any]) -> pa.Table:
    if receipt["entity"] != "ari_powiat_weekly":
        raise ValueError(f"unknown entity {receipt['entity']!r}")
    rows = rows_of(body)
    n = rows.num_rows
    columns: dict[str, Any] = {name: rows.column(name) for name in LAYOUT}
    for name, value in bulk_bronze.provenance(receipt).items():
        columns[name] = pa.array([value] * n, ARROW.field(name).type)
    columns["source_row_number"] = pa.array(range(1, n + 1), pa.int64())
    return pa.table({name: columns[name] for name, _ in COLUMNS}, schema=ARROW)


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: one file of about 25 MB."""
    del budget_minutes
    from ingestion.to_landing import cez_ari as landing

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
