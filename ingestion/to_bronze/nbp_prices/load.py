#!/usr/bin/env python3
"""NBP core inflation and expectations bronze.load: newest Landing copy of each workbook → bronze.nbp_prices_cells.

One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared
ingestion/common/xlsx_cells.py. Silver reads the headings from fixed header rows by text, so the merged areas are not
needed here (unlike nbp_monetary).

A workbook is rejected (bronze.nbp_prices_rejected_files) when its sheets are not exactly the declared ones, so a new,
renamed or missing table is never loaded or dropped silently. Loader: ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

from typing import Any
import zipfile

from ingestion.common import bulk_bronze, xlsx_cells

SOURCE = "nbp_prices"
TABLE = "nbp_prices_cells"
REJECTED = "nbp_prices_rejected_files"
# The sheets of each workbook, as published (layout probes 46538497566 and 46538939416, files of 14 and 27 Oct 2026).
SHEETS = {
    "core_inflation": {"monthly_data", "quarterly_data", "annual_data"},
    "inflation_expectations": {"Data"},
}


def decode(body: bytes, receipt: dict[str, Any]):
    """Cells of the workbook; its sheets must be exactly the declared sheets of the entity."""
    expected = SHEETS.get(receipt["entity"])
    if expected is None:
        raise ValueError(f"undeclared entity {receipt['entity']!r}")
    try:
        cells = list(xlsx_cells.cells(body))
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError(f"not an XLSX workbook: {exc}") from exc
    found = {c["sheet_name"] for c in cells}
    if found != expected:
        raise ValueError(f"sheets: missing {sorted(expected - found)}, not declared {sorted(found - expected)}")
    base = bulk_bronze.provenance(receipt)
    rows = [{**base, **c, "source_row_number": i} for i, c in enumerate(cells, 1)]
    return bulk_bronze.pa.Table.from_pylist(rows, schema=bulk_bronze.arrow_schema(xlsx_cells.COLUMNS))


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: two workbooks of together about 80 kB (about 5,000 cells)."""
    return bulk_bronze.load(
        SOURCE,
        (namespace, TABLE),
        (namespace, REJECTED),
        xlsx_cells.COLUMNS,
        decode,
        "cells",
        landing_root=landing_root,
        lake_root="02_bronze" if namespace == "bronze" else namespace,
    )
