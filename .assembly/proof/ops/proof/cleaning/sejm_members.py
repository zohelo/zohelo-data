"""Scenario check of CLEAN-009: the clean table of members of the Sejm has names and terms.

Written by the architect before the code. It fills bronze.sejm_members (LOAD-008) in the temporary store and builds
silver.sejm_mps with its data tests. What it relies on:

    the columns     term, mp_id, first_name, last_name, is_active, club, district_num, district_name, voivodeship,
                    source_version, raw_sha256, with the types of today; no other one
    what is read    only bronze.sejm_members; the old table bronze.sejm_mps is not read any more
    the data tests  term may be 9 or 10, one row per term and mp_id, first_name and last_name are not empty.
                    warehouse/tests/sejm_mps_complete.sql counts the active members of term 10 only (QUAL-010), so the
                    check has 450 of them
"""

from __future__ import annotations

from typing import Any

import pyarrow as pa

from ops.proof.cases import Cases
from ops.proof.store import Store

PROVES = ["warehouse/models/silver/sejm/sejm_mps.sql", "warehouse/models/silver/sejm/_sejm.yml"]
TABLE = "silver.sejm_mps"
DISTRICT = ["club", "district_num", "district_name", "voivodeship"]
TODAY = ["term", "mp_id", "is_active", *DISTRICT, "source_version", "raw_sha256"]
FIELDS = ["mp_id", "first_name", "last_name", "is_active", *DISTRICT]
SCHEMA = pa.schema(
    [
        *((name, pa.string()) for name in ("entity", "term", *FIELDS, "raw_sha256", "source_version")),
        ("ingested_at", pa.timestamp("us", tz="UTC")),
        ("source_row_number", pa.int64()),
    ]
)


def published(term: int, count: int, *, active: int) -> list[dict[str, Any]]:
    """The list of a term as it is loaded; members above `active` have left."""
    return [
        {
            "entity": f"term{term}_members",
            "term": str(term),
            "mp_id": str(n),
            "first_name": "Anna",
            "last_name": f"Próba{n}",
            "is_active": str(n <= active).lower(),
            "club": "KLUB" if n % 2 else None,
            "district_num": str(n % 41 + 1),
            "district_name": "Chełm",
            "voivodeship": "lubelskie",
            "raw_sha256": f"{term:064d}",
            "source_version": "20261227T100000Z",
            "source_row_number": n,
        }
        for n in range(1, count + 1)
    ]


def twice(rows: list[dict[str, Any]]) -> str:
    """Member 3 in both terms."""
    found = [row for row in rows if row["mp_id"] == 3]
    names = {(row["first_name"], row["last_name"]) for row in found}
    return f"{len(found)} rows" if names == {("Anna", "Próba3")} else f"{len(found)} rows, names {names}"


def others(rows: list[dict[str, Any]]) -> str:
    """The columns beside those of the issue."""
    more = set(rows[0]) - {*TODAY, "first_name", "last_name"}
    return f"{len(more)} others" if "last_name" in rows[0] else "no names"


def same_as_today(rows: list[dict[str, Any]]) -> str:
    """The columns of today for term 10."""
    found = {row["mp_id"]: tuple(row[name] for name in TODAY) for row in rows if row["term"] == 10}
    wanted = {
        n: (
            10,
            n,
            n <= 450,
            "KLUB" if n % 2 else None,
            n % 41 + 1,
            "Chełm",
            "lubelskie",
            "20261227T100000Z",
            f"{10:064d}",
        )
        for n in range(1, 456)
    }
    wrong = sum(found.get(n) != row for n, row in wanted.items()) + len(found.keys() - wanted.keys())
    return f"{wrong} differences for term 10"


def main() -> int:
    """All scenarios of CLEAN-009."""
    cases = Cases()
    with Store() as store:
        store.put("bronze.sejm_members", published(9, 460, active=455) + published(10, 455, active=450), SCHEMA)
        built: list[dict[str, Any]] = []

        def rows() -> list[dict[str, Any]]:
            if not built:
                store.build("sejm_mps")
                built.extend(store.rows(TABLE))
            return built

        cases.same("S-CLEAN-009-1", "terms 9 and 10", found=lambda: twice(rows()), expected="2 rows")
        cases.same("S-CLEAN-009-2", "columns", found=lambda: others(rows()), expected="0 others")
        cases.same(
            "S-CLEAN-009-3",
            "is_active, district_name, voivodeship",
            found=lambda: same_as_today(rows()),
            expected="0 differences for term 10",
        )

        def double() -> str:
            store.put("bronze.sejm_members", 2 * published(10, 455, active=450), SCHEMA)
            store.build("sejm_mps", fails=True)
            return "not built"

        cases.same("S-CLEAN-009-1", "a member twice in a term", found=double, expected="not built")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
