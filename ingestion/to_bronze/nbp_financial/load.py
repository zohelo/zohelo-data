#!/usr/bin/env python3
"""NBP financial accounts and investment funds bronze.load: newest Landing copy of each workbook →
bronze.nbp_financial_cells.

One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared
ingestion/common/xlsx_cells.py. Silver finds the header rows by their text, so merged areas are not needed here.

A workbook is rejected (bronze.nbp_financial_rejected_files) when its sheets are not exactly the declared ones, so a
new, renamed or missing sheet is never loaded or dropped silently. The pivot sheet 'Tabela - Table' of the three
financial accounts files is checked for presence and then not kept: it is Excel's pivot view of the long table
'Dane - Data' of the same file (fewer periods), about 28,000 cells that no model reads. Loader:
ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

from typing import Any
import zipfile

from ingestion.common import bulk_bronze, xlsx_cells

SOURCE = "nbp_financial"
TABLE = "nbp_financial_cells"
REJECTED = "nbp_financial_rejected_files"
PIVOT = "Tabela - Table"
# The sheets of each workbook, as published (layout probe 46557689077, files of 21 Oct 2026 and 16 Nov 2026).
SERIES = {"Info", "Dane - Data", PIVOT}
SHEETS = {
    "krf_series": SERIES,
    "krf_wtw_series": SERIES,
    "rrf_series": SERIES,
    "investment_funds": {"List of tables", "Tab.1", "Tab.2", "Tab.3", "Tab.4", "Tab.5", "Tab.6"},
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
    rows = [{**base, **c, "source_row_number": i} for i, c in enumerate(cells, 1) if c["sheet_name"] != PIVOT]
    return bulk_bronze.pa.Table.from_pylist(rows, schema=bulk_bronze.arrow_schema(xlsx_cells.COLUMNS))


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: four workbooks of together 4.8 MB (738,980 cells kept, Dev trial 46559835685)."""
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
