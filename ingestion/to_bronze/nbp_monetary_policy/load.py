#!/usr/bin/env python3
"""NBP central bank interest rates (yearly files) bronze.load: newest Landing copy of each year's workbook →
bronze.nbp_monetary_policy_cells.

One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared
ingestion/common/xlsx_cells.py. Each workbook holds one table, "Central bank interest rates", in one sheet: 'Arkusz1'
in every file read (header dump 46585355090 and layout probe 46580959728: 2022 to 2026); the register's first probe
saw the 2023-2026 table in 'Arkusz2' with an empty 'Arkusz1', so either name is accepted, but a workbook must hold
cells in exactly one of them. Any other sheet with cells, or none, rejects the file
(bronze.nbp_monetary_policy_rejected_files). Silver reads the cells by text, not by sheet. Loader:
ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

from typing import Any
import zipfile

from ingestion.common import bulk_bronze, xlsx_cells

SOURCE = "nbp_monetary_policy"
TABLE = "nbp_monetary_policy_cells"
REJECTED = "nbp_monetary_policy_rejected_files"
SHEETS = {"Arkusz1", "Arkusz2"}


def decode(body: bytes, receipt: dict[str, Any]):
    """Cells of the workbook; exactly one of the declared sheets holds cells."""
    if not receipt["entity"].startswith("rates_"):
        raise ValueError(f"undeclared entity {receipt['entity']!r}")
    try:
        cells = list(xlsx_cells.cells(body))
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError(f"not an XLSX workbook: {exc}") from exc
    found = {c["sheet_name"] for c in cells}
    if len(found) != 1 or not found <= SHEETS:
        raise ValueError(f"sheets with cells: {sorted(found)}; expected one of {sorted(SHEETS)}")
    base = bulk_bronze.provenance(receipt)
    rows = [{**base, **c, "source_row_number": i} for i, c in enumerate(cells, 1)]
    return bulk_bronze.pa.Table.from_pylist(rows, schema=bulk_bronze.arrow_schema(xlsx_cells.COLUMNS))


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: five workbooks of together about 64 kB (about 650 cells)."""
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
