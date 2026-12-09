#!/usr/bin/env python3
"""GDOŚ CRFOP bronze.load: newest Landing copy of each form's workbook → bronze.gdos_crfop_rows.

A workbook (ingestion/to_landing/gdos_crfop/) is one sheet: row 1 the column names (CRFOP's own field names, e.g.
``fop_id``, ``inspire_id``, ``kod_n2k``), then one row per legal act of a form of nature protection. The first row of a
form carries the form's attributes and its first act; the following rows of the same form leave the form columns
empty and carry one further act each (``rodzaj_aktu_nazwa`` utworzenie / zmiana / plan ochrony / zadania ochronne).
Layouts seen (Dev probe 48406335213, exports of 4 Feb 2026): 20 to 30 columns per form, every name in COLUMNS.

Bronze keeps one row per non-empty sheet row: the sheet row number and every published column as text (a column the
form's layout lacks is NULL; cells read with ingestion/common/xlsx_cells.py, which keeps text as stored). Nothing is
interpreted here; Silver joins the act rows to their form.

Rejected (bronze.gdos_crfop_rejected_files): more or fewer than one sheet with cells, a column name not in COLUMNS or
repeated, a missing required column, a first data row without fop_id (an act row without its form), or a row with
fop_id and no inspire_id.
"""

from __future__ import annotations

from typing import Any

import pyarrow as pa

from ingestion.common import bulk_bronze, xlsx_cells

SOURCE = "gdos_crfop"
TABLE = "gdos_crfop_rows"
REJECTED = "gdos_crfop_rejected_files"
# Every column name of the eight forms' layouts, as published (CRFOP field names; the typo "miejesce" is GDOŚ's).
COLUMNS_PUBLISHED = [
    "fop_id",
    "inspire_id",
    "typ_formy_nazwa",
    "archiwalny",
    "nazwa",
    "data_utworzenia",
    "opis_granicy",
    "konwencja",
    "powierzchnia",
    "nadzorca",
    "kod_n2k",
    "rodzaj_n2k_nazwa",
    "otulina",
    "powierzchnia_ot",
    "opis_granicy_ot",
    "plan_ochrony",
    "zadania_ochronne",
    "cel_ochrony",
    "wartosc_przyrodnicza",
    "rodzaj_rezerwatu_nazwa",
    "typ_ochrony_nazwa",
    "podtyp_ochrony_nazwa",
    "typ_ekosystemu_nazwa",
    "podtyp_ekosystemu_nazwa",
    "rodzaj_stan_nazwa",
    "kategoria_stan_nazwa",
    "charakter_geolog",
    "rodzaj_uzytku_nazwa",
    "rodzaj_aktu_nazwa",
    "akt_prawny_nazwa",
    "akt_prawny_oznaczenie",
    "akt_prawny_miejesce_pub",
    "akt_prawny_data_pub",
    "akt_prawny_obowiazuje_do",
    "rodzaj_konw_nazwa",
    "konwencja_opis",
    "konwencja_rok",
]
REQUIRED = ("fop_id", "inspire_id", "typ_formy_nazwa", "nazwa", "powierzchnia", "rodzaj_aktu_nazwa")
COLUMNS = [
    ("entity", "VARCHAR"),
    ("sheet_row", "BIGINT"),
    *[(c, "VARCHAR") for c in COLUMNS_PUBLISHED],
    *bulk_bronze.PROVENANCE,
    ("source_row_number", "BIGINT"),
]
ARROW = bulk_bronze.arrow_schema(COLUMNS)


def decode(body: bytes, receipt: dict[str, Any]) -> pa.Table:
    grid: dict[str, dict[int, dict[int, str]]] = {}
    for c in xlsx_cells.cells(body):
        grid.setdefault(c["sheet_name"], {}).setdefault(c["row_number"], {})[c["column_number"]] = c["value_text"]
    if len(grid) != 1:
        raise ValueError(f"expected one sheet with cells, found {sorted(grid)}")
    rows = next(iter(grid.values()))
    numbers = sorted(rows)
    header = {n: " ".join(text.split()) for n, text in rows[numbers[0]].items()}
    names = list(header.values())
    unknown = [h for h in names if h not in COLUMNS_PUBLISHED]
    if unknown or len(set(names)) != len(names):
        raise ValueError(f"unknown or repeated columns: {unknown or sorted({h for h in names if names.count(h) > 1})}")
    missing = [h for h in REQUIRED if h not in names]
    if missing:
        raise ValueError(f"required columns missing {missing}")
    out: list[dict[str, Any]] = []
    for n in numbers[1:]:
        record = {name: None for name in COLUMNS_PUBLISHED}
        for column, text in rows[n].items():
            if column not in header:
                raise ValueError(f"row {n}: a value in column {column}, which has no name")
            record[header[column]] = text.strip() or None
        if not any(record.values()):
            continue
        if not out and record["fop_id"] is None:
            raise ValueError(f"row {n}: first data row without fop_id")
        if record["fop_id"] is not None and record["inspire_id"] is None:
            raise ValueError(f"row {n}: fop_id {record['fop_id']} without inspire_id")
        out.append({"sheet_row": n, **record})
    if not out:
        raise ValueError("no data rows")
    base = bulk_bronze.provenance(receipt)
    for k, row in enumerate(out, start=1):
        row.update(base, source_row_number=k)
    return pa.Table.from_pylist(out, schema=ARROW)


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: eight workbooks of under 2 MB."""
    del budget_minutes
    from ingestion.to_landing import gdos_crfop as landing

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
