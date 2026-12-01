#!/usr/bin/env python3
"""Centrum e-Zdrowia registers bronze.load: newest Landing copy of each register export → one Bronze table per entity,
allowlisted fields only (registers PLS-041, PLS-042, PLS-043).

Each Landing file is the whole register on one day (ingestion/to_landing/cez_registers/); the day is read from the
file name of the resource URL ("..._stan_na_dzien_<yyyy-mm-dd or yyyymmdd>_<hash>.<ext>") into ``state_date``; a file
name without it rejects the file. One Bronze row per register record, values as source text, plus the record's
position and provenance. Layouts seen in Dev probe 46594684256 (1 Dec 2026):

- ``pharmacies`` → bronze.cez_registers_pharmacies: the XLS export (BIFF, one sheet "Rejestr Aptek", row 1 the column
  names, 77 columns, every cell text), read with xlrd. Only the columns of PHARMACY are read; never read (natural
  persons and contacts, register PLS-041 "No natural persons"): the pharmacy's name (it can carry the owner's name),
  street, building and flat number, postcode, post office, phone, fax, e-mail and web addresses, every column of the
  manager, deputy manager and owner (names, professional licence numbers, NIP, REGON, KRS, addresses), opening hours,
  permit numbers, permit change records and the free-text scope of activity.
- ``medicinal_products`` → bronze.cez_registers_products: the XML export (root ``produktyLecznicze`` with
  ``stanNaDzien``, which must equal the file name's day; one ``produktLeczniczy`` element per product). The product's
  attributes of PRODUCT and its ATC codes (``kodyATC/kodATC``, in document order, joined with '|'; none = '') are
  kept; routes, active substances, packages, manufacturers, leaflets and educational materials are not read.
  Authorisation holders are companies (register PLS-042).
- ``wholesalers`` → bronze.cez_registers_wholesalers: the CSV export (UTF-8 with BOM, ';', 517 columns of which 60
  scope flags). Only the columns of WHOLESALER are read; never read: the wholesaler's name (223 of 1,099 have one; it
  can carry a person's name), street, building and flat number, postcode, post office, every owner column, case
  signatures, permit numbers, change records and free text.

Rejected (bronze.cez_registers_rejected_files): a file whose kept columns are missing or repeated, a row of another
width, another sheet or root, no records, or no day in its file name. Code shared with other small bulk sources:
ingestion/common/bulk_bronze.py.
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any
from urllib.parse import unquote
import xml.etree.ElementTree as ET

import pyarrow as pa

from ingestion.common import bulk_bronze

SOURCE = "cez_registers"
REJECTED = "cez_registers_rejected_files"
# source column → Bronze column (pharmacies XLS)
PHARMACY = {
    "identyfikator_apteki": "pharmacy_id",
    "stan_apteki": "status",
    "rodzaj_apteki": "pharmacy_type",
    "data_uruchomienia_apteki": "opening_date",
    "rodzaj_zezwolenia": "permit_kind",
    "data_wydania_zezwolenia": "permit_issue_date",
    "data_cofniecia_zezwolenia": "permit_withdrawal_date",
    "data_wygaszenia_zezwolenia": "permit_expiry_date",
    "organ_wydajacy": "issuing_authority",
    "wojewodztwo": "voivodeship_name",
    "powiat": "powiat_name",
    "gmina": "gmina_name",
    "miejscowosc": "locality",
    "terc": "terc",
    "simc": "simc",
    "czy_szprzedaz_wysylkowa": "mail_order",
}
PHARMACY_SHEET = "Rejestr Aptek"
# XML attribute → Bronze column (medicinal products)
PRODUCT = {
    "id": "product_id",
    "nazwaProduktu": "product_name",
    "nazwaPowszechnieStosowana": "common_name",
    "rodzajPreparatu": "product_type",
    "nazwaPostaciFarmaceutycznej": "pharmaceutical_form",
    "moc": "strength",
    "podmiotOdpowiedzialny": "authorisation_holder",
    "typProcedury": "procedure_type",
    "numerPozwolenia": "authorisation_number",
    "waznoscPozwolenia": "authorisation_validity",
    "podstawaPrawna": "legal_basis",
    "zakazStosowaniaUZwierzat": "animal_use_ban",
}
# source column → Bronze column (wholesalers CSV)
WHOLESALER = {
    "hurtownia_unikalneId": "wholesaler_id",
    "hurtownia_status": "status",
    "hurtownia_rodzaj": "wholesaler_type",
    "hurtownia_adres_miejscowość": "locality",
    "hurtownia_adres_województwo": "voivodeship_name",
    "hurtownia_adres_powiat": "powiat_name",
    "hurtownia_adres_gmina": "gmina_name",
    "hurtownia_adres_simc": "simc",
    "hurtownia_adres_terc": "terc",
    "zezwolenie_dataWydania": "permit_issue_date",
    "zezwolenie_dataCofnięciaZezwolenia": "permit_withdrawal_date",
    "zezwolenie_dataWygaszeniaZezwolenia": "permit_expiry_date",
}
TAIL = [*bulk_bronze.PROVENANCE, ("source_row_number", "BIGINT")]
TABLES: dict[str, tuple[str, list[str]]] = {  # entity → (Bronze table, data columns)
    "pharmacies": ("cez_registers_pharmacies", list(PHARMACY.values())),
    "medicinal_products": ("cez_registers_products", [*PRODUCT.values(), "atc_codes"]),
    "wholesalers": ("cez_registers_wholesalers", list(WHOLESALER.values())),
}


def columns(entity: str) -> list[tuple[str, str]]:
    return [("entity", "VARCHAR"), ("state_date", "VARCHAR"), *[(c, "VARCHAR") for c in TABLES[entity][1]], *TAIL]


def state_date(url: str) -> str:
    """The register's day from the file name of the resource URL: '..._stan_na_dzien_20261129_<hash>.xml' or
    '...Rejestr_Aptek_stan_na_dzien_2026-11-30_<hash>.xls' → 'yyyy-mm-dd'."""
    name = unquote(url.rsplit("/", 1)[-1]).replace(" ", "_").lower()
    m = re.search(r"stan_na_dzien_(\d{4})-?(\d{2})-?(\d{2})_", name)
    if not m:
        raise ValueError(f"no register day in the file name {name!r}")
    return "-".join(m.groups())


def kept_positions(header: list[str], kept: dict[str, str], entity: str) -> list[int]:
    """Positions of the kept source columns; a missing or repeated one is a layout change (the file is rejected)."""
    clean = [h.strip() for h in header]
    missing = [c for c in kept if clean.count(c) != 1]
    if missing:
        raise ValueError(f"{entity}: kept columns missing or repeated: {missing}")
    return [clean.index(c) for c in kept]


def table(entity: str, day: str, records: list[list[str]], receipt: dict[str, Any]) -> pa.Table:
    if not records:
        raise ValueError(f"{entity}: no records")
    names = TABLES[entity][1]
    prov = bulk_bronze.provenance(receipt)
    n = len(records)
    data: dict[str, list[Any]] = {"entity": [entity] * n, "state_date": [day] * n}
    for i, name in enumerate(names):
        data[name] = [r[i] for r in records]
    for name in ("raw_sha256", "source_version", "ingested_at"):
        data[name] = [prov[name]] * n
    data["source_row_number"] = list(range(1, n + 1))
    return pa.Table.from_pydict(data, schema=bulk_bronze.arrow_schema(columns(entity)))


def pharmacies(body: bytes) -> list[list[str]]:
    import xlrd

    try:
        book = xlrd.open_workbook(file_contents=body, on_demand=True)
    except xlrd.XLRDError as exc:
        raise ValueError(f"pharmacies: not a readable XLS workbook: {exc}") from exc
    if book.sheet_names() != [PHARMACY_SHEET]:
        raise ValueError(f"pharmacies: expected one sheet {PHARMACY_SHEET!r}, found {book.sheet_names()}")
    sheet = book.sheet_by_index(0)
    header = [str(c.value) for c in sheet.row(0)]
    positions = kept_positions(header, PHARMACY, "pharmacies")
    out = []
    for i in range(1, sheet.nrows):
        row = sheet.row(i)
        if len(row) != len(header):
            raise ValueError(f"pharmacies: sheet row {i + 1} has {len(row)} cells, the header {len(header)}")
        if any(row[p].ctype not in (xlrd.XL_CELL_TEXT, xlrd.XL_CELL_EMPTY) for p in positions):
            raise ValueError(f"pharmacies: sheet row {i + 1} has a kept cell that is not text")
        out.append([str(row[p].value) for p in positions])
    return out


def products(body: bytes, day: str) -> list[list[str]]:
    out: list[list[str]] = []
    root_seen = False
    codes: list[str] = []
    attrs: dict[str, str] = {}
    for event, el in ET.iterparse(io.BytesIO(body), events=("start", "end")):
        tag = el.tag.rsplit("}", 1)[-1]
        if event == "start":
            if not root_seen:
                root_seen = True
                if tag != "produktyLecznicze":
                    raise ValueError(f"medicinal_products: root {tag!r}, expected 'produktyLecznicze'")
                if el.attrib.get("stanNaDzien") != day:
                    raise ValueError(f"medicinal_products: stanNaDzien {el.attrib.get('stanNaDzien')!r} is not {day}")
            elif tag == "produktLeczniczy":
                attrs, codes = dict(el.attrib), []
                if not attrs.get("id"):
                    raise ValueError("medicinal_products: a product without id")
            continue
        if tag == "kodATC":
            code = (el.text or "").strip()
            if "|" in code:
                raise ValueError(f"medicinal_products: ATC code with '|': {code!r}")
            codes.append(code)
        elif tag == "produktLeczniczy":
            out.append([attrs.get(a, "") for a in PRODUCT] + ["|".join(codes)])
            el.clear()
    return out


def wholesalers(body: bytes) -> list[list[str]]:
    text = body.decode("utf-8-sig")
    rows = csv.reader(io.StringIO(text, newline=""), delimiter=";")
    header = next(rows, None)
    if not header:
        raise ValueError("wholesalers: empty file")
    positions = kept_positions(header, WHOLESALER, "wholesalers")
    out = []
    for i, row in enumerate(rows, start=2):
        if len(row) != len(header):
            raise ValueError(f"wholesalers: line {i} has {len(row)} fields, the header {len(header)}")
        out.append([row[p] for p in positions])
    return out


def decode(body: bytes, receipt: dict[str, Any]) -> pa.Table:
    entity = receipt["entity"]
    if entity not in TABLES:
        raise ValueError(f"no declared layout for entity {entity!r}")
    day = state_date(receipt["source_url"])
    if entity == "pharmacies":
        records = pharmacies(body)
    elif entity == "medicinal_products":
        records = products(body, day)
    else:
        records = wholesalers(body)
    return table(entity, day, records, receipt)


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze", specs=None) -> int:
    """budget_minutes is unused: three files (about 110 MB in all), each decoded in well under a minute."""
    from ingestion.to_landing import cez_registers as landing

    held = set(landing.held(landing_root)) if specs is None else {s["entity"] for s in specs}
    code = 0
    for entity, (name, _) in TABLES.items():
        if entity not in held:
            continue
        code |= bulk_bronze.load(
            SOURCE,
            (namespace, name),
            (namespace, REJECTED),
            columns(entity),
            decode,
            entity,
            landing_root=landing_root,
            lake_root="02_bronze" if namespace == "bronze" else namespace,
            specs=[{"entity": entity}],
        )
    return code
