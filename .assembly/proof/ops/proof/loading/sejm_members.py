"""Scenario check of LOAD-008: names and terms of the members of the Sejm are loaded.

Written by the architect before the code. It lands lists in the temporary store and runs bronze.load of sejm. What it
relies on:

    the files        term9_members and term10_members (FETCH-022): the eight fields of each member
    the table        bronze.sejm_members, beside bronze.sejm_mps, which keeps its rows and goes on as today until
                     CLEAN-009 reads the new one. Columns: entity, term, mp_id, first_name, last_name, is_active, club,
                     district_num, district_name, voivodeship and those that every table of this source has. All are
                     text as published
    its description  in warehouse/models/bronze/sejm.yml, with the three facts of LOAD-006 ("One row per",
                     "Identified by"); ingestion/sources/sejm.yaml names the table since SRC-011
    a refused file   is noted in bronze.sejm_rejected_files as today; the reason names the field
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.store import Store

PROVES = [
    "ingestion/to_bronze/sejm/load.py",
    "ingestion/to_bronze/sejm/__init__.py",
    "ingestion/to_bronze/sejm/members.py",
    "warehouse/models/bronze/sejm.yml",
]
ROOT = Path(__file__).resolve().parents[3]
TABLE = "bronze.sejm_members"
COLUMNS = [
    "term",
    "mp_id",
    "first_name",
    "last_name",
    "is_active",
    "club",
    "district_num",
    "district_name",
    "voivodeship",
]


def members(first: int, last: int, **more: Any) -> bytes:
    """A stored list."""
    entries = [
        {
            "id": n,
            "firstName": "Anna",
            "lastName": f"Próba{n}",
            "active": n % 2 == 0,
            "club": "KLUB",
            "districtNum": 7,
            "districtName": "Chełm",
            "voivodeship": "lubelskie",
            **more,
        }
        for n in range(first, last + 1)
    ]
    return json.dumps(entries, ensure_ascii=False).encode()


def day(number: int) -> dict[str, str]:
    """The date of a copy."""
    return dict.fromkeys(("version", "ingested"), f"202612{number:02d}T100000Z")


def rows(store: Store) -> list[tuple[Any, ...]]:
    """What is in the table."""
    return [tuple(row[name] for name in COLUMNS) for row in store.rows(TABLE)] if store.exists(TABLE) else []


def both(store: Store) -> str:
    """Members 1 and 2 in term 9, 2 and 3 in term 10."""
    found = sorted(rows(store))
    wanted = [
        (term, str(n), "Anna", f"Próba{n}", str(n % 2 == 0).lower(), "KLUB", "7", "Chełm", "lubelskie")
        for term, n in (("10", 2), ("10", 3), ("9", 1), ("9", 2))
    ]
    return "1 row per member and term" if found == wanted else f"{len(found)} rows: {found[:2]}"


def refused(store: Store) -> str:
    """The file with a field that nobody knows."""
    before = rows(store)
    store.land("sejm", "term10_members", members(2, 4, email="a@example.org"), **day(5))
    store.step("sejm", "bronze.load")
    noted = [row["error"] for row in store.rows("bronze.sejm_rejected_files") if row["entity"] == "term10_members"]
    if not before or len(noted) != 1 or "email" not in noted[0]:
        return f"{len(before)} rows before, noted: {noted}"
    loaded = [row for row in rows(store) if row[1] == "4"]  # what stays of the older list is for LOAD-001
    return "the file is loaded" if loaded else "refused: email"


def described() -> str:
    """The description of the table."""
    content = yaml.safe_load((ROOT / "warehouse/models/bronze/sejm.yml").read_text(encoding="utf-8"))
    texts = {table["name"]: table.get("description", "") for table in content["sources"][0]["tables"]}
    text = " ".join(texts.get("sejm_members", "").split())
    after = text.partition("Identified by")[2]
    right = "one row per" in text.lower() and "term" in after and "mp_id" in after
    return "described" if right and "sejm_mps" in texts else f"found: {text}"


def main() -> int:
    """All scenarios of LOAD-008."""
    cases = Cases()
    one, two, three = (f"S-LOAD-008-{n}" for n in (1, 2, 3))
    with Store() as store:
        store.land("sejm", "term9_members", members(1, 2), **day(1))
        store.land("sejm", "term10_members", members(2, 3), **day(1))
        old = [{key: value for key, value in one.items() if "Name" not in key} for one in json.loads(members(2, 3))]
        store.land(
            "sejm", "term10_mps", json.dumps([{**one, "districtName": "Chełm"} for one in old]).encode(), **day(1)
        )
        store.step("sejm", "bronze.load")
        cases.same(one, "2 lists", found=lambda: both(store), expected="1 row per member and term")
        cases.same(
            one,
            "the old list beside them",
            found=lambda: f"{len(store.rows('bronze.sejm_mps'))} and {len(rows(store))} rows",
            expected="2 and 4 rows",
        )
        cases.same(one, "the description", found=described, expected="described")

        def again() -> str:
            before = rows(store)
            store.step("sejm", "bronze.load")
            return f"{len(rows(store)) - len(before)} rows" if before else "no table"

        cases.same(two, "second time", found=again, expected="0 rows")
        cases.same(three, 'field "email"', found=lambda: refused(store), expected="refused: email")

        def newer() -> str:
            store.land("sejm", "term10_members", members(2, 5), **day(6))
            store.step("sejm", "bronze.load")
            return str(sorted({row[1] for row in rows(store) if row[0] == "10"}))

        cases.same(two, "a newer list", found=newer, expected="['2', '3', '4', '5']")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
