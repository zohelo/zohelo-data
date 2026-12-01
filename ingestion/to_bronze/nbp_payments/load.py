#!/usr/bin/env python3
"""NBP cash circulation and payment cards bronze.load: newest Landing copy of each workbook →
bronze.nbp_payments_cells.

One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared
ingestion/common/xlsx_cells.py. Silver reads the headings and item texts by text, so the merged areas are not needed
here.

A workbook is rejected (bronze.nbp_payments_rejected_files) when its sheets are not exactly the declared ones, so a new,
renamed or missing table is never loaded or dropped silently. Loader: ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

from typing import Any
import zipfile

from ingestion.common import bulk_bronze, xlsx_cells

SOURCE = "nbp_payments"
TABLE = "nbp_payments_cells"
REJECTED = "nbp_payments_rejected_files"
# The sheets of each workbook, as published (layout probe 46562110939: files of 17 Sep to 4 Nov 2026). The sheet names
# differ in case between the workbooks ('Quarterly from 1998', 'quarterly').
SHEETS = {
    "cash_structure": {"1-structure"},
    "cash_flows": {"2-lodgements, withdrawals"},
    "cash_return_rate": {"3-FRoR"},
    "cards": {"Quarterly from 1998"},
    "card_transactions_number": {"Quarterly from 1999", "Annually from 1998"},
    "card_transactions_value": {"Quarterly from 1999", "Annually from 1998"},
    "atms": {"quarterly", "annually"},
    "acquiring": {"quarterly from 2015", "annually from 2016"},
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
    """budget_minutes is unused: eight workbooks of together about 610 kB (about 33,000 cells)."""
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
