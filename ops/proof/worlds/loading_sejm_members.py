"""What the checks of LOAD-008 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from ops.proof.store import Store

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
