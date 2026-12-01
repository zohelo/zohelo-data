#!/usr/bin/env python3
"""Centrum e-Zdrowia open data bronze.load: newest Landing copy of each entity → bronze.cez_open_data_rows, and of
the four PLS-038 entities → bronze.cez_open_data_wide_rows.

Each Landing file is one CSV resource of dane.gov.pl (ingestion/to_landing/cez_open_data/). Its column names must be
exactly the entity's layout in LAYOUTS (compared after trimming white space; the order is part of the layout), then
every data row must have that many fields. One Bronze row per data row: the fields as published text in col_1 ...
col_7 in the layout's order (Silver names them by entity), plus the row's position. Encoding UTF-8 (with or without
BOM), else Windows-1250 (the staff-type and ATC files); the delimiter is the one that splits the column-name line
into the layout. The ATC file opens with a title line and an empty line before its column names (PREAMBLE: the title
must start as given). Rejected (bronze.cez_open_data_rejected_files): another layout, a row of another width, or no
data rows. Nothing is interpreted here: ``<5`` (a count below five, suppressed by the publisher) stays text.

Layouts seen in Dev probe 46511551188 (30 Nov 2026), newest resource of each entity.

The PLS-038 entities (WIDE_LAYOUTS; Dev probe 46566716265, 1 Dec 2026) go to their own table, because their files are
wider (up to 24 columns) and the two archives are ZIP files of one CSV per report day whose columns changed over
time: ``covid_powiat_archive`` (four layouts), ``covid_voivodeship_archive`` (three), ``covid_national_history`` and
``vaccination_gmina_coverage`` (one each). A member's (or file's) column names must be exactly one of the entity's
layouts; its fields go to the position of each column name in the entity's canonical list (WIDE_COLUMNS), so col_n
means the same column in every member, and a column the member does not have is NULL (an empty published field is
''). ``member`` is the ZIP member name (it carries the report date), else the file name of the resource URL (the gmina
file's name carries its date). A ZIP may hold only report CSVs named ``<yyyymmddhhmmss>_rap_<rcb|gov>_<pow|woj>
_eksport.csv`` and ``readme.txt`` (the methodology note, not loaded); anything else rejects the archive.
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any
from urllib.parse import unquote
import zipfile

import pyarrow as pa

from ingestion.common import bulk_bronze

SOURCE = "cez_open_data"
TABLE = "cez_open_data_rows"
REJECTED = "cez_open_data_rejected_files"
WIDTH = 7
LAYOUTS: dict[str, list[str]] = {
    "covid_powiat_daily": ["data_szczepienia", "wojewodztwo", "powiat", "powiat_id", "l_szczep_p_covid"],
    "flu_voivodeship_daily": ["szczep_data", "wojewodztwo", "l_szczep_p_grypie"],
    "vaccination_staff_annual": [
        "rok",
        "typ_pracownika_med",
        "uslugodawca_typ",
        "l_szczepien_p_covid",
        "l_szczepien_p_grypie",
        "l_pracowników_szczep_p_covid",
        "l_pracowników_szczep_p_grypie",
    ],
    "rx_voivodeship_monthly": ["rok", "mc", "wojewodztwo", "status_realizacji", "liczba_recept"],
    "rx_atc_monthly": ["ATC", "Rok", "Miesiąc", "Liczba_recept"],
}
# entity → the start of its title line; the line after it must be empty (only delimiters).
PREAMBLE = {"rx_atc_monthly": "Liczba wystawionych recept farmaceutycznych w aptekach"}
COLUMNS = [
    ("entity", "VARCHAR"),
    *[(f"col_{n}", "VARCHAR") for n in range(1, WIDTH + 1)],
    *bulk_bronze.PROVENANCE,
    ("source_row_number", "BIGINT"),  # data row number in the file, from 1 (after the column names)
]
ARROW = bulk_bronze.arrow_schema(COLUMNS)

WIDE_TABLE = "cez_open_data_wide_rows"
WIDE_WIDTH = 24
_COVID = [
    "wojewodztwo",
    "powiat_miasto",
    "liczba_przypadkow",
    "liczba_na_10_tys_mieszkancow",
    "zgony",
    "zgony_w_wyniku_covid_bez_chorob_wspolistniejacych",
    "zgony_w_wyniku_covid_i_chorob_wspolistniejacych",
    "liczba_zlecen_poz",
    "liczba_ozdrowiencow",
    "liczba_osob_objetych_kwarantanna",
    "liczba_wykonanych_testow",
    "liczba_testow_z_wynikiem_pozytywnym",
    "liczba_testow_z_wynikiem_negatywnym",
    "liczba_pozostalych_testow",
    "teryt",
    "stan_rekordu_na",
]


def _without(columns: list[str], *drop: str) -> list[str]:
    return [c for c in columns if c not in drop]


# entity → canonical column list (col_n = the n-th name); the layouts a member may have are listed in WIDE_LAYOUTS.
WIDE_COLUMNS: dict[str, list[str]] = {
    "covid_powiat_archive": _COVID,
    "covid_voivodeship_archive": _COVID,
    "covid_national_history": [
        "",  # the weekday
        "Data",
        "Nowe przypadki",
        "Wszystkie przypadki kumulatywnie",
        "Zgony",
        "Wszystkie zgony kumulatywnie",
        "Ozdrowieńcy (dzienna)",
        "Ozdrowieńcy (suma)",
        "Aktywne przypadki",
        "Kwarantanna",
        "Nadzór",
    ],
    "vaccination_gmina_coverage": [
        "wojewodztwo_teryt",
        "wojewodztwo_nazwa",
        "powiat_teryt",
        "powiat_nazwa",
        "gmina_teryt",
        "gmina_nazwa",
        "kategoria",
        "liczba_ludnosci",
        "w1_zaszczepieni_pacjenci",
        "w3_zaszczepieni_pelna_dawka",
        "%_zaszczepionych",
        "%_zaszczepionych_pełną_dawką",
        "w1_zaszczepieni_w_wieku_0_11",
        "w1_zaszczepieni_w_wieku_12_19",
        "w1_zaszczepieni_w_wieku_20_39",
        "w1_zaszczepieni_w_wieku_40_59",
        "w1_zaszczepieni_w_wieku_60_69",
        "w1_zaszczepieni_w_wieku_70plus",
        "w3_zaszczepieni_pełną_dawką_w_wieku_0_11",
        "w3_zaszczepieni_pełną_dawką_w_wieku_12_19",
        "w3_zaszczepieni_pełną_dawką_w_wieku_20_39",
        "w3_zaszczepieni_pełną_dawką_w_wieku_40_59",
        "w3_zaszczepieni_pełną_dawką_w_wieku_60_69",
        "w3_zaszczepieni_pełną_dawką_w_wieku_70plus",
    ],
}
_P1 = _COVID  # 232 powiat files (Dev probe 46566716265)
_P2 = _without(_COVID, "stan_rekordu_na")  # 34 files of December 2020 and January 2021
_P3 = _without(_COVID, "liczba_ozdrowiencow")  # 30 files from 24 November 2020
_P4 = [*_COVID[:7], "teryt"]  # one file, 20210107054535_rap_gov_pow_eksport.csv
WIDE_LAYOUTS: dict[str, list[list[str]]] = {
    "covid_powiat_archive": [_P1, _P2, _P3, _P4],
    "covid_voivodeship_archive": [_without(x, "powiat_miasto") for x in (_P1, _P2, _P3)],
    "covid_national_history": [WIDE_COLUMNS["covid_national_history"]],
    "vaccination_gmina_coverage": [WIDE_COLUMNS["vaccination_gmina_coverage"]],
}
MEMBER = re.compile(r"[0-9]{14}_rap_(rcb|gov)_(pow|woj)_eksport\.csv")
MEMBER_KIND = {"covid_powiat_archive": "pow", "covid_voivodeship_archive": "woj"}
WIDE_COLUMNS_SCHEMA = [
    ("entity", "VARCHAR"),
    ("member", "VARCHAR"),  # ZIP member name, else the resource file name
    *[(f"col_{n}", "VARCHAR") for n in range(1, WIDE_WIDTH + 1)],
    *bulk_bronze.PROVENANCE,
    ("source_row_number", "BIGINT"),  # data row number in the member or file, from 1
]
WIDE_ARROW = bulk_bronze.arrow_schema(WIDE_COLUMNS_SCHEMA)


def text_of(body: bytes) -> str:
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        return body.decode("cp1250")


def rows_of(entity: str, body: bytes) -> list[list[str]]:
    """The data rows of one file, each as the layout's fields; ValueError for anything else."""
    if entity not in LAYOUTS:
        raise ValueError(f"unknown entity {entity!r}")
    layout = LAYOUTS[entity]
    lines = text_of(body).splitlines()
    skip = 0
    if entity in PREAMBLE:
        if len(lines) < 3 or not lines[0].startswith(PREAMBLE[entity]) or lines[1].strip(";, ") != "":
            raise ValueError(f"no title line {PREAMBLE[entity]!r} and empty line: {lines[:2]!r}")
        skip = 2
    header_line = lines[skip] if len(lines) > skip else ""
    for delimiter in (",", ";"):
        header = next(csv.reader([header_line], delimiter=delimiter))
        if [h.strip() for h in header] == layout:
            break
    else:
        raise ValueError(f"column names {header_line[:200]!r} are not the layout of {entity}: {layout}")
    rows = list(csv.reader(io.StringIO("\n".join(lines[skip + 1 :])), delimiter=delimiter))
    while rows and not any(f.strip() for f in rows[-1]):
        rows.pop()  # trailing empty lines
    if not rows:
        raise ValueError("no data rows")
    for n, row in enumerate(rows, start=1):
        if len(row) != len(layout):
            raise ValueError(f"data row {n} has {len(row)} fields, the layout {len(layout)}: {row[:8]!r}")
    return rows


def decode(body: bytes, receipt: dict[str, Any]) -> pa.Table:
    rows = rows_of(receipt["entity"], body)
    columns: dict[str, list[Any]] = {name: [] for name, _ in COLUMNS}
    for n, row in enumerate(rows, start=1):
        padded = row + [None] * (WIDTH - len(row))
        for i in range(WIDTH):
            columns[f"col_{i + 1}"].append(padded[i])
        columns["source_row_number"].append(n)
    for name, value in bulk_bronze.provenance(receipt).items():
        columns[name] = [value] * len(rows)
    return pa.Table.from_pydict(columns, schema=ARROW)


def wide_rows_of(entity: str, text: str) -> list[list[str | None]]:
    """The data rows of one CSV text of a wide entity, each in the entity's canonical column order (None where the
    layout has no such column); ValueError for anything else."""
    lines = text.splitlines()
    header_line = lines[0] if lines else ""
    header = next(csv.reader([header_line], delimiter=";"))
    names = [h.strip() for h in header]
    if names not in WIDE_LAYOUTS[entity]:
        raise ValueError(f"column names {header_line[:300]!r} are none of the layouts of {entity}")
    rows = list(csv.reader(io.StringIO("\n".join(lines[1:])), delimiter=";"))
    while rows and not any(f.strip() for f in rows[-1]):
        rows.pop()
    if not rows:
        raise ValueError("no data rows")
    position = [WIDE_COLUMNS[entity].index(n) for n in names]
    out = []
    for n, row in enumerate(rows, start=1):
        if len(row) != len(names):
            raise ValueError(f"data row {n} has {len(row)} fields, the layout {len(names)}: {row[:6]!r}")
        canonical: list[str | None] = [None] * WIDE_WIDTH
        for i, value in zip(position, row, strict=True):
            canonical[i] = value
        out.append(canonical)
    return out


def wide_members(entity: str, body: bytes, receipt: dict[str, Any]) -> list[tuple[str, str]]:
    """(member name, text) of every CSV of one Landing file: the report CSVs of an archive in name order, else the
    file itself under the resource file name."""
    if entity in MEMBER_KIND:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            names = sorted(i.filename for i in archive.infolist() if not i.is_dir())
            out = []
            for name in names:
                if name == "readme.txt":
                    continue
                m = MEMBER.fullmatch(name)
                if not m or m.group(2) != MEMBER_KIND[entity]:
                    raise ValueError(f"unexpected member {name!r} in the {entity} archive")
                out.append((name, text_of(archive.read(name))))
        if not out:
            raise ValueError("no report CSV in the archive")
        return out
    name = unquote(str(receipt.get("source_url") or "").rsplit("/", 1)[-1]).split(";")[0].strip()
    return [(name, text_of(body))]


def decode_wide(body: bytes, receipt: dict[str, Any]) -> pa.Table:
    entity = receipt["entity"]
    if entity not in WIDE_LAYOUTS:
        raise ValueError(f"unknown entity {entity!r}")
    columns: dict[str, list[Any]] = {name: [] for name, _ in WIDE_COLUMNS_SCHEMA}
    total = 0
    for member, text in wide_members(entity, body, receipt):
        try:
            rows = wide_rows_of(entity, text)
        except ValueError as exc:
            raise ValueError(f"{member}: {exc}") from exc
        for n, row in enumerate(rows, start=1):
            columns["member"].append(member)
            for i in range(WIDE_WIDTH):
                columns[f"col_{i + 1}"].append(row[i])
            columns["source_row_number"].append(n)
        total += len(rows)
    for name, value in bulk_bronze.provenance(receipt).items():
        columns[name] = [value] * total
    return pa.Table.from_pydict(columns, schema=WIDE_ARROW)


def load(budget_minutes: float, landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    """budget_minutes is unused: nine files of at most about 10 MB."""
    del budget_minutes
    from ingestion.to_landing import cez_open_data as landing

    held = sorted(landing.held(landing_root))
    lake_root = "02_bronze" if namespace == "bronze" else namespace
    narrow = bulk_bronze.load(
        SOURCE,
        (namespace, TABLE),
        (namespace, REJECTED),
        COLUMNS,
        decode,
        "rows",
        landing_root=landing_root,
        lake_root=lake_root,
        specs=[{"entity": e} for e in held if e not in WIDE_LAYOUTS],
    )
    wide = bulk_bronze.load(
        SOURCE,
        (namespace, WIDE_TABLE),
        (namespace, REJECTED),
        WIDE_COLUMNS_SCHEMA,
        decode_wide,
        "wide_rows",
        landing_root=landing_root,
        lake_root=lake_root,
        specs=[{"entity": e} for e in held if e in WIDE_LAYOUTS],
    )
    return narrow or wide
