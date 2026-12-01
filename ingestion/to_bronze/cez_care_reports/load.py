#!/usr/bin/env python3
"""Centrum e-Zdrowia MZ-06 and MZ-11 statements bronze.load: newest Landing copy of each table file →
bronze.cez_care_reports_cells (register PLS-040).

The files are report tables, not record lists: a title, notes, the source line ("Źródło: sprawozdania MZ-11 2023",
"... MZ-06 za rok szkolny 2023/2024"), one row of column headings, then one row per area (POLSKA and the
voivodeships, or POLSKA and the powiats by TERYT code), sometimes notes after the last area. Their layouts differ
between tables and between years (column headings re-spelt, a heading row above the headings, CSV in some years and
XLSX in others). So Bronze keeps every non-empty cell as source text with its row and column, the same columns for
both formats (ingestion/common/xlsx_cells.py COLUMNS), and Silver finds the heading row and the area rows by text.

- XLSX (2020, 2021): decoded by xlsx_cells; a workbook must have exactly one sheet.
- CSV (2019, 2022, 2025): UTF-8 with or without BOM, else Windows-1250 (one 2025 file, probe 46620761972); the
  delimiter must be ';' (the probe saw it in all 39 CSV files). sheet_index 0, sheet_name '' (a CSV has no sheet),
  cell_ref as a spreadsheet would name the cell, cell_type 'csv', number_format NULL.

Values are kept as published text (no trimming); an empty field is no cell, as in a workbook. Rejected
(bronze.cez_care_reports_rejected_files): an entity whose table is not declared, a workbook with another number of
sheets, a CSV that is not ';'-delimited, or a file without cells. Loader: ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

import csv
import io
from typing import Any
import zipfile

from ingestion.common import bulk_bronze, xlsx_cells

SOURCE = "cez_care_reports"
TABLE = "cez_care_reports_cells"
REJECTED = "cez_care_reports_rejected_files"


def letters(n: int) -> str:
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def csv_cells(body: bytes) -> list[dict[str, Any]]:
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = body.decode("cp1250")
    first = next((line for line in text.splitlines() if line.strip()), "")
    if ";" not in first:
        raise ValueError("CSV without ';' delimiter in its first line")
    out = []
    for r, row in enumerate(csv.reader(io.StringIO(text, newline=""), delimiter=";"), 1):
        for c, value in enumerate(row, 1):
            if value == "":
                continue
            out.append(
                {
                    "sheet_index": 0,
                    "sheet_name": "",
                    "row_number": r,
                    "column_number": c,
                    "cell_ref": f"{letters(c)}{r}",
                    "cell_type": "csv",
                    "value_text": value,
                    "number_format": None,
                }
            )
    return out


def decode(body: bytes, receipt: dict[str, Any]):
    """Cells of one table file (CSV or single-sheet XLSX)."""
    from ingestion.to_landing.cez_care_reports import TABLES

    table = receipt["entity"].rsplit("_d", 1)[0]
    if table not in TABLES:
        raise ValueError(f"undeclared table {table!r}")
    if body[:2] == b"PK":
        try:
            cells = list(xlsx_cells.cells(body))
        except (zipfile.BadZipFile, KeyError) as exc:
            raise ValueError(f"not an XLSX workbook: {exc}") from exc
        sheets = sorted({c["sheet_name"] for c in cells})
        if len(sheets) != 1:
            raise ValueError(f"expected one sheet, found {sheets}")
    else:
        cells = csv_cells(body)
    if not cells:
        raise ValueError("no cells")
    base = bulk_bronze.provenance(receipt)
    rows = [{**base, **c, "source_row_number": i} for i, c in enumerate(cells, 1)]
    return bulk_bronze.pa.Table.from_pylist(rows, schema=bulk_bronze.arrow_schema(xlsx_cells.COLUMNS))


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: 65 files of together 3.25 MB (722,315 cells, Dev trial 46625028081)."""
    del budget_minutes
    from ingestion.to_landing import cez_care_reports as landing

    return bulk_bronze.load(
        SOURCE,
        (namespace, TABLE),
        (namespace, REJECTED),
        xlsx_cells.COLUMNS,
        decode,
        "cells",
        landing_root=landing_root,
        lake_root="02_bronze" if namespace == "bronze" else namespace,
        specs=[{"entity": e} for e in sorted(landing.held(landing_root))],
    )
