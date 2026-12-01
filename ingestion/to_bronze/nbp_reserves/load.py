#!/usr/bin/env python3
"""NBP official reserve assets and reserves template bronze.load: newest Landing copy of each workbook →
bronze.nbp_reserves_cells.

One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared
ingestion/common/xlsx_cells.py. Silver finds the header rows by their text, so merged areas are not needed here.

A workbook is rejected (bronze.nbp_reserves_rejected_files) when its sheets are not exactly the declared ones, so a new,
renamed or missing sheet is never loaded or dropped silently. Loader: ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

from typing import Any
import zipfile

from ingestion.common import bulk_bronze, xlsx_cells

SOURCE = "nbp_reserves"
TABLE = "nbp_reserves_cells"
REJECTED = "nbp_reserves_rejected_files"
# The sheets of each workbook, as published (layout probe 46549148928, files of 19 Nov 2026, 7 Jan 2026, 20 Nov 2026).
SHEETS = {
    "reserve_assets_monthly": {"PLN", "EUR", "USD"},
    "reserve_assets_annual": {"PLN", "EUR", "USD"},
    "reserves_liquidity": {"PLN", "EUR", "USD", "Objaśnienia_Footnotes", "Uwagi metodyczne_Methodological"},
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
    """budget_minutes is unused: three workbooks of together about 660 kB (about 100,000 cells)."""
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
