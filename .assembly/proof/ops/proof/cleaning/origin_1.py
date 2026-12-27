"""Scenario check of CLEAN-010: original files of eurostat_codes and ulc_airports_airports.

Written by the architect before the code. It fills the tables that the two models read in the temporary store
(ops/proof/newest_file.py) and builds both with their data tests. What it relies on:

    newest file     the one with the latest ingested_at among the rows that a row is made from
    an airport that no table prints is made from no row: it names the newest file of all, because that one was
                    searched for it
    raw_sha256      is never empty; the description files say so with a test not_null
"""

from __future__ import annotations

from datetime import date
from functools import partial
from pathlib import Path
from typing import Any

import pyarrow as pa
import yaml

from ops.proof.cases import Cases
from ops.proof.models import once
from ops.proof.newest_file import Made, schema
from ops.proof.store import Store

PROVES = [
    "warehouse/models/silver/eurostat/eurostat_codes.sql",
    "warehouse/models/silver/ulc_airports/ulc_airports_airports.sql",
    "warehouse/models/silver/eurostat/_eurostat.yml",
    "warehouse/models/silver/ulc_airports/_ulc_airports.yml",
]
SILVER = Path(__file__).resolve().parents[3] / "warehouse/models/silver"
ITEMS = schema("dataset_id artefact agency_id artefact_id artefact_version item_id parent_id names_json")
NAMES = '{"en": "Poland", "de": "Polen", "fr": "Pologne"}'
TRAFFIC = schema(
    "period_date airport_code airport_label measure_code value",
    period_date=pa.date32(),
    value=pa.int64(),
)
AIRPORTS = {
    "EPWA": ("WAW", "Warszawa-Chopin", "14"),
    "EPKK": ("KRK", "Kraków-Balice", "12"),
    "EPGD": ("GDN", "Gdańsk im. Lecha Wałęsy", "22"),
    "EPKT": ("KTW", "Katowice-Pyrzowice", "24"),
    "EPWR": ("WRO", "Wrocław-Strachowice", "02"),
    "EPPO": ("POZ", "Poznań-Ławica", "30"),
    "EPMO": ("WMI", "Warszawa/Modlin", "14"),
    "EPRZ": ("RZE", "Rzeszów-Jasionka", "18"),
    "EPLL": ("LCJ", "Łódź-Lublinek", "10"),
    "EPBY": ("BZG", "Bydgoszcz-Szwederowo", "04"),
    "EPSC": ("SZZ", "Szczecin-Goleniów", "32"),
    "EPLB": ("LUZ", "Lublin", "06"),
    "EPSY": ("SZY", "Olsztyn-Mazury", "28"),
    "EPZG": ("IEG", "Zielona Góra-Babimost", "08"),
    "EPRA": ("RDO", "Warszawa-Radom", "14"),
}


def codes(store: Store) -> Made:
    """Three codes: PL in three datasets, DE in one file, and an item that is no code."""

    def item(dataset: str, code: str, day: str, artefact: str = "code") -> dict[str, Any]:
        return {
            "dataset_id": dataset,
            "artefact": artefact,
            "agency_id": "ESTAT",
            "artefact_id": "GEO",
            "artefact_version": "1.0",
            "item_id": code,
            "parent_id": "EU",
            "names_json": NAMES,
            "file": day,
        }

    rows = [item("a", "PL", "1 June"), item("b", "PL", "1 May"), item("b", "PL", "1 June")]
    rows += [item("a", "DE", "1 April"), item("a", "FR", "1 June"), item("c", "FR", "1 July")]
    rows += [item("c", "geo", "1 July", "dimension")]
    today = [
        {
            "agency_id": "ESTAT",
            "codelist_id": "GEO",
            "codelist_version": "1.0",
            "code": code,
            "parent_code": "EU",
            "name_en": "Poland",
            "name_de": "Polen",
            "name_fr": "Pologne",
            "dataset_count": count,
        }
        for code, count in (("PL", 2), ("DE", 1), ("FR", 2))
    ]
    store.put("gold.nuts_pl", [{"nuts_code": "PL1"}])  # a data test of the table looks codes up there
    return Made(store, "eurostat_codes", "bronze.eurostat_structure_items", rows, ITEMS, key="code", today=today)


def airports(store: Store) -> Made:
    """The list of airports; two of them have numbers."""

    def cell(code: str, quarter: str, value: int, day: str, label: str, measure: str = "passengers") -> dict[str, Any]:
        return {
            "period_date": date.fromisoformat(quarter),
            "airport_code": code,
            "airport_label": label,
            "measure_code": measure,
            "value": value,
            "file": day,
        }

    rows = [
        cell("EPWA", "2025-01-01", 10, "1 May", "Chopin"),
        cell("EPWA", "2024-10-01", 12, "1 June", "Chopina"),
        cell("EPWA", "2025-04-01", 0, "1 May", "Chopin"),
        cell("EPKK", "2025-01-01", 5, "1 April", "Kraków"),
        cell("EPKK", "2025-01-01", 7, "1 July", "Kraków", "passenger_operations"),
    ]
    found = {
        "EPWA": ("Chopin | Chopina", "2024-10-01", "2025-04-01", "2025-01-01"),
        "EPKK": ("Kraków", "2025-01-01", "2025-01-01", "2025-01-01"),
    }
    names = ["airport_code", "iata_code", "airport_name", "terc_woj_code"]
    more = ["names_published", "first_period", "last_period", "last_period_with_passengers"]
    today = [
        dict(zip([*names, *more], (code, *fixed, *found.get(code, (None,) * 4)), strict=True))
        for code, fixed in AIRPORTS.items()
    ]
    table = "silver.ulc_airports_traffic"
    return Made(store, "ulc_airports_airports", table, rows, TRAFFIC, key="airport_code", today=today)


def tested(file: str, model: str) -> str:
    """The tests of raw_sha256 in the description of the table."""
    described = yaml.safe_load((SILVER / file).read_text(encoding="utf-8"))["models"]
    (entry,) = (m for m in described if m["name"] == model)
    tests = [t for c in entry["columns"] if c["name"] == "raw_sha256" for t in c.get("tests") or c.get("data_tests")]
    return "not_null" if "not_null" in tests else f"tests {tests}"


def main() -> int:
    """All scenarios of CLEAN-010."""
    cases = Cases()
    with Store() as store:
        code, airport = once(partial(codes, store)), once(partial(airports, store))
        cases.same("S-CLEAN-010-1", "eurostat_codes", found=lambda: code().without(), expected="0 rows without it")
        cases.same(
            "S-CLEAN-010-1", "ulc_airports_airports", found=lambda: airport().without(), expected="0 rows without it"
        )
        newest = "S-CLEAN-010-2"
        cases.same(newest, "1 May, 1 June", found=lambda: code().file_of("PL"), expected="file of 1 June")
        cases.same(newest, "1 June, 1 July", found=lambda: code().file_of("FR"), expected="file of 1 July")
        cases.same(newest, "an airport, two files", found=lambda: airport().file_of("EPWA"), expected="file of 1 June")
        cases.same(newest, "another one", found=lambda: airport().file_of("EPKK"), expected="file of 1 July")
        cases.same(
            newest,
            "an airport that no table prints",
            found=lambda: airport().file_of("EPRA"),
            expected="file of 1 July",
        )
        for words, made in (("all rows", code), ("all airports", airport)):
            cases.same(
                "S-CLEAN-010-3",
                words,
                found=lambda made=made: made().differences() if made().without()[0] == "0" else "no raw_sha256",
                expected="0 differences",
            )
    for file, model in (
        ("eurostat/_eurostat.yml", "eurostat_codes"),
        ("ulc_airports/_ulc_airports.yml", "ulc_airports_airports"),
    ):
        cases.same(
            "S-CLEAN-010-1", f"tests of {model}", found=lambda f=file, m=model: tested(f, m), expected="not_null"
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
