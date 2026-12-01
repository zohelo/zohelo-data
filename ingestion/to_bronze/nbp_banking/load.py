#!/usr/bin/env python3
"""NBP banking sector data, capital adequacy and senior loan officer survey bronze.load: newest Landing copy of each
workbook → bronze.nbp_banking_cells.

One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared
ingestion/common/xlsx_cells.py. The banking-sector workbooks (PLG-037) nest their column headings in merged areas
whose text stands in the top-left cell only, so for them each merged range of a sheet (its <mergeCell> element) is one
more row: cell_type 'merge', value_text and cell_ref the range as stored ('C2:L2'), row and column its top-left cell,
numbered after the cells. Silver reads the headings through these ranges. The other workbooks are unchanged.

A workbook is rejected (bronze.nbp_banking_rejected_files) when its sheets are not exactly the declared ones, so a new,
renamed or missing table is never loaded or dropped silently. Loader: ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

import io
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

from ingestion.common import bulk_bronze, xlsx_cells

SOURCE = "nbp_banking"
TABLE = "nbp_banking_cells"
REJECTED = "nbp_banking_rejected_files"
# The sheets of each workbook, as published (layout probe 46553206750: files of 7 Sep and 26 Oct 2026). The survey's
# questions sheet is named with a trailing space; the net-percentage file alone has a 'Metadata' sheet.
SHEETS = {
    "capital_adequacy": {"Capital_Ratio", "Own_Funds"},
    "credit_survey_net": {"Time series", "Metadata", "Questions and definitions "},
    "credit_survey_dif": {"Time series", "Questions and definitions "},
    # PLG-037 (header dump 46585355090: files of 3 Nov 2026 and of 13 Aug 2018)
    "banking_sector": {
        "Assets",
        "Loan",
        "Loans, impairment",
        "Impairment, Stage 1,2",
        "Impairment, Stage 3",
        "Loans Large Corp, SME",
        "Impairment, loans to corporates",
        "Loans, Households",
        "Impairment Households,Stage 1,2",
        "Impairment Households,Stage 3",
        "Car loans",
        "Mortgages",
        "Impairment, mortgages",
        "Debt instruments",
        "Liabilities & equity",
        "Liabilities",
        "Deposits",
        "Income statement",
    },
    "otc_derivatives": {"Interest_rate_derivatives", "Foreign_exchange_derivatives"},
    "loans_1995": {"Scheme-1", "Scheme-2", "About", *(f"Loans-{n}" for n in range(1, 26))},
    "liabilities_1995": {"Scheme-1", "Scheme-2", "About", *(f"Liab-{n}" for n in range(1, 9))},
    "income_1995": {"Scheme-1", *(f"IS-{n}" for n in range(1, 8))},
    "derivatives_1995": {"Interest_rate_derivatives", "Foreign_exchange_derivatives"},
}
# Entities whose merged ranges are loaded as rows (cell_type 'merge').
MERGES = {"banking_sector", "otc_derivatives", "loans_1995", "liabilities_1995", "income_1995", "derivatives_1995"}


def merges(body: bytes) -> list[dict[str, Any]]:
    """One row per <mergeCell> of every worksheet, in sheet order and document order, shaped like a cell."""
    out = []
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        for index, (name, part) in enumerate(xlsx_cells.sheets(z), start=1):
            if part not in z.namelist():
                continue
            for m in ET.parse(z.open(part)).getroot().iter(xlsx_cells.MAIN + "mergeCell"):
                ref = m.attrib.get("ref", "")
                first = xlsx_cells.REF.match(ref.split(":")[0])
                if ":" not in ref or not first or not all(xlsx_cells.REF.match(p) for p in ref.split(":")):
                    raise ValueError(f"merged range {ref!r} on sheet {name!r} is not a cell range")
                out.append(
                    {
                        "sheet_index": index,
                        "sheet_name": name,
                        "row_number": int(first.group(2)),
                        "column_number": xlsx_cells.column_number(first.group(1)),
                        "cell_ref": ref,
                        "cell_type": "merge",
                        "value_text": ref,
                        "number_format": None,
                    }
                )
    return out


def decode(body: bytes, receipt: dict[str, Any]):
    """Cells of the workbook; its sheets must be exactly the declared sheets of the entity."""
    expected = SHEETS.get(receipt["entity"])
    if expected is None:
        raise ValueError(f"undeclared entity {receipt['entity']!r}")
    try:
        cells = list(xlsx_cells.cells(body))
        if receipt["entity"] in MERGES:
            cells += merges(body)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError(f"not an XLSX workbook: {exc}") from exc
    found = {c["sheet_name"] for c in cells}
    if found != expected:
        raise ValueError(f"sheets: missing {sorted(expected - found)}, not declared {sorted(found - expected)}")
    base = bulk_bronze.provenance(receipt)
    rows = [{**base, **c, "source_row_number": i} for i, c in enumerate(cells, 1)]
    return bulk_bronze.pa.Table.from_pylist(rows, schema=bulk_bronze.arrow_schema(xlsx_cells.COLUMNS))


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: nine workbooks of together about 5.9 MB (about 80,000 cells)."""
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
