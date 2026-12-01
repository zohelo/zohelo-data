#!/usr/bin/env python3
"""NBP Treasury auction yields bronze.load: every Landing copy of rynki.xlsx → bronze.nbp_markets_cells.

rynki.xlsx is a current table (yield at the last primary auction of each Treasury bill and bond line, with the
auction date) that NBP overwrites after each auction, so every changed copy is a snapshot holding auctions the next
copy may no longer show: the source accumulates (``all_versions=True``, no ``bronze_latest_only``), and Silver keeps
every line × auction date seen in any copy. One row per non-empty cell (sheet, row, column, source text, number
format), decoded by the shared ingestion/common/xlsx_cells.py. The workbook must hold exactly the sheets 'PL' and
'ENG' (layout probe 46611572012, 1 Dec 2026); any other sheet set rejects the file (bronze.nbp_markets_rejected_files),
so a renamed or added sheet is never loaded silently. Silver reads the PL sheet.
Loader: ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

from typing import Any

from ingestion.common import bulk_bronze, xlsx_cells

SOURCE = "nbp_markets"
TABLE = "nbp_markets_cells"
REJECTED = "nbp_markets_rejected_files"
SHEETS = {"auction_yields": {"PL", "ENG"}}


def decode(body: bytes, receipt: dict[str, Any]):
    """xlsx_cells.decode, then the workbook's sheets must be exactly the declared ones."""
    expected = SHEETS.get(receipt["entity"])
    if expected is None:
        raise ValueError(f"undeclared entity {receipt['entity']!r}")
    table = xlsx_cells.decode(body, receipt)
    found = set(table.column("sheet_name").to_pylist())
    if found != expected:
        raise ValueError(f"sheets {sorted(found)}, expected {sorted(expected)}")
    return table


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: one workbook of about 24 kB a copy."""
    return bulk_bronze.load(
        SOURCE,
        (namespace, TABLE),
        (namespace, REJECTED),
        xlsx_cells.COLUMNS,
        decode,
        "cells",
        landing_root=landing_root,
        lake_root="02_bronze" if namespace == "bronze" else namespace,
        all_versions=True,
    )
