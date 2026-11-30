#!/usr/bin/env python3
"""NBP monetary and banking statistics bronze.load: newest Landing copy of each workbook → bronze.nbp_monetary_cells.

One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared
ingestion/common/xlsx_cells.py, plus one row per merged area of a sheet (cell_type 'merge', value_text the area
as written in the workbook, e.g. 'B5:K5', placed at its top-left cell): the column headings of these workbooks are
merged areas over several columns and rows, and xlsx_cells keeps the text only in the top-left cell, so Silver
needs the areas to know which columns a heading covers. The two archives (nalez_zobow_mif, nalez_zobow_banki) are
zip files of exactly one .xlsx workbook; Landing keeps the zip as published.

A workbook is rejected (bronze.nbp_monetary_rejected_files) when its sheets are not exactly the declared ones, so a
new, renamed or missing table is never loaded or dropped silently. Loader: ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

import io
import re
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

from ingestion.common import bulk_bronze, xlsx_cells

SOURCE = "nbp_monetary"
TABLE = "nbp_monetary_cells"
REJECTED = "nbp_monetary_rejected_files"
NAV = "Navigation diagram"
# The sheets of each workbook, as published (Dev probe 46404969750, files of 18-23 Nov 2026).
_NALEZ = [
    "Z_MIF1",
    "Z_IRSC",
    "Z_SK",
    "Z_SK2",
    "Z_P",
    "Z_GD",
    "Z_OP",
    "Z_PI",
    "Z_RI",
    "Z_INIEK",
    "Z_NIF",
    "Z_IS_FUS",
    "Z_REPO",
    "P_Z",
    "N_MIF1",
    "N_IRSC",
    "N_SK",
    "N_P",
    "N_GD",
    "N_OP",
    "N_PI",
    "N_RI",
    "N_INIEK",
    "K_P",
    "K_GD",
    "K_OP",
    "K_PI",
    "K_RI",
    "K_INIEK",
    "N_NIF",
    "N_IS_FUS",
    "N_SK2",
    "N2_P",
    "N2_GD",
    "N2_OP",
    "N2_PI",
    "N2_RI",
    "N2_INIEK",
    "N2_NIF",
    "N2_IS_FUS",
    "A_Z",
    "PAP_W",
    "DP_1",
    "DP_2",
    "PW_AU",
    "Z_EMISJA1",
]
SHEETS = {
    "podaz_bilansowa": {NAV, "AM", "CK", "AM_1M", "CK_1M", "AM_12MP", "CK_12MP"},
    "miary_pieniadza": {"Arkusz1"},
    "pieniadz_rezerwowy": {"Navigation diagram", "PR_CK"},
    "bilans_nbp": {NAV, "NBP_A", "NBP_P"},
    "bilans_pozostalych_mif": {NAV, "PMIF_A", "PMIF_P"},
    "bilans_skonsolidowany_mif": {NAV, "MIF_A", "MIF_P"},
    "nalez_zobow_mif": {NAV, *(f"MIF_{s}" for s in _NALEZ)},
    "nalez_zobow_banki": {NAV, *(f"B_{s}" for s in _NALEZ)},
}
ZIPPED = {"nalez_zobow_mif", "nalez_zobow_banki"}
MERGE = re.compile(r"^([A-Z]{1,3})([0-9]+):([A-Z]{1,3})([0-9]+)$")


def workbook(body: bytes, entity: str) -> bytes:
    """The .xlsx bytes: the file itself, or the one workbook of a declared zip archive."""
    if entity not in ZIPPED:
        return body
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            members = [m for m in z.infolist() if not m.is_dir()]
            if len(members) != 1 or not members[0].filename.lower().endswith(".xlsx"):
                raise ValueError(f"archive members {[m.filename for m in members]}, expected one .xlsx workbook")
            return z.read(members[0])
    except zipfile.BadZipFile as exc:
        raise ValueError(f"not a zip archive: {exc}") from exc


def merged_areas(body: bytes) -> list[dict[str, Any]]:
    """One cell-shaped row per <mergeCell> of every worksheet, at the area's top-left cell."""
    out = []
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        for index, (name, part) in enumerate(xlsx_cells.sheets(z), start=1):
            if part not in z.namelist():
                continue
            for _event, node in ET.iterparse(z.open(part)):
                if node.tag != xlsx_cells.MAIN + "mergeCell":
                    if node.tag == xlsx_cells.MAIN + "c":
                        node.clear()
                    continue
                ref = node.attrib.get("ref", "")
                m = MERGE.match(ref)
                if not m:
                    raise ValueError(f"merged area {ref!r} on sheet {name!r} is not a cell range")
                out.append(
                    {
                        "sheet_index": index,
                        "sheet_name": name,
                        "row_number": int(m.group(2)),
                        "column_number": xlsx_cells.column_number(m.group(1)),
                        "cell_ref": m.group(1) + m.group(2),
                        "cell_type": "merge",
                        "value_text": ref,
                        "number_format": None,
                    }
                )
    return out


def decode(body: bytes, receipt: dict[str, Any]):
    """Cells and merged areas of the workbook; its sheets must be exactly the declared sheets of the entity."""
    expected = SHEETS.get(receipt["entity"])
    if expected is None:
        raise ValueError(f"undeclared entity {receipt['entity']!r}")
    xlsx = workbook(body, receipt["entity"])
    try:
        cells = list(xlsx_cells.cells(xlsx))
        merges = merged_areas(xlsx)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError(f"not an XLSX workbook: {exc}") from exc
    found = {c["sheet_name"] for c in cells}
    if found != expected:
        raise ValueError(f"sheets: missing {sorted(expected - found)}, not declared {sorted(found - expected)}")
    base = bulk_bronze.provenance(receipt)
    rows = [{**base, **c, "source_row_number": i} for i, c in enumerate([*cells, *merges], 1)]
    return bulk_bronze.pa.Table.from_pylist(rows, schema=bulk_bronze.arrow_schema(xlsx_cells.COLUMNS))


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: eight workbooks of together about 9 MB (about 400,000 cells)."""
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
