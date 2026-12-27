"""Scenario check of CLEAN-012: one clean table of the steps of laws.

Written by the architect before the code. It fills bronze.sejm_processes and bronze.sejm_acts (LOAD-016) in the
temporary store and builds silver.sejm_processes with its data tests. What it relies on:

    the columns       those agreed in .assembly/agreed/warehouse/models/silver/sejm/_sejm_processes.yml
    the final vote    the last vote in a step of the kind SejmReading whose name begins with "III czytanie" and whose
                      description or topic holds "całoś" in small or large letters ("całość projektu ustawy", "w
                      całości projektu"). Votes about motions, about single changes, about the position of the Senate
                      or after a veto are not it
    entry into force  from the act with the same ELI, a date
    draft_number      stays empty: the Sejm names only the number of the government (rcl_number, such as
                      RM-0610-43-24), and the page that leads from it to the number in the list of work
                      (legislacja.rcl.gov.pl) refuses connections from abroad (tried on 27 Dec 2026)
    one row           per term and print_number; the test "unique" holds this key (CLEAN-001)
"""

from __future__ import annotations

from datetime import UTC, date, datetime
import json
from typing import Any

from ops.proof.cases import Cases
from ops.proof.laws import process, reading, senate
from ops.proof.store import Store

PROVES = [
    "warehouse/models/silver/sejm/sejm_processes.sql",
    "warehouse/models/silver/sejm/_sejm_processes.yml",
]
WHOLE = "całość projektu ustawy"
LAWS = [
    process(
        10,
        471,
        act="DU/2026/1248",
        rcl="RM-0610-43-24",
        stages=[
            reading(1, 14, 3, "wniosek o odrzucenie projektu ustawy w całości"),
            reading(3, 15, 49, "poprawka 1"),
            reading(3, 15, 50, WHOLE),
            senate(16, 7),
        ],
    ),
    process(9, 15, act="DU/2026/9", stages=[reading(3, 1, 42, "", "głosowanie nad przyjęciem W CAŁOŚCI projektu")]),
    process(9, 471, stages=[reading(1, 2, 8, "wniosek o odrzucenie projektu")]),
    process(10, "471-A"),
]
ACTS = {"DU/2026/1248": "2026-12-31", "DU/2026/9": None}


def common(entity: str, number: int) -> dict[str, Any]:
    """The columns that every loaded row has."""
    return {
        "entity": entity,
        "raw_sha256": f"{number:064d}",
        "source_version": "20261227T100000Z",
        "ingested_at": datetime(2026, 12, 27, tzinfo=UTC),
        "source_row_number": 1,
    }


def fill(store: Store) -> None:
    """The loaded rows of the four processes and two acts."""
    store.put(
        "bronze.sejm_processes",
        [
            {
                **common(f"term{law['term']}_process_{law['number']}", number),
                "term": str(law["term"]),
                "print_number": law["number"],
                "document_type": law["documentType"],
                "rcl_number": law.get("rclNum"),
                "eli_id": law.get("ELI"),
                "change_date": law["changeDate"],
                "stages": json.dumps(law["stages"], ensure_ascii=False),
            }
            for number, law in enumerate(LAWS)
        ],
    )
    acts = [
        {**common(f"act_{eli.replace('/', '_')}", 100 + n), "eli_id": eli, "entry_into_force": day}
        for n, (eli, day) in enumerate(ACTS.items())
    ]
    store.put("bronze.sejm_acts", acts)


def main() -> int:
    """All scenarios of CLEAN-012."""
    cases = Cases()
    one, two = "S-CLEAN-012-1", "S-CLEAN-012-2"
    with Store() as store:
        fill(store)
        built: list[dict[str, Any]] = []

        def row(term: int, number: str) -> dict[str, Any]:
            if not built:
                store.build("sejm_processes")
                built.extend(store.rows("silver.sejm_processes"))
            (found,) = [r for r in built if (r["term"], r["print_number"]) == (term, number)]
            return found

        def vote(term: int, number: str) -> str:
            found = row(term, number)
            if found["final_voting_number"] is None and found["final_sitting_number"] is None:
                return "empty"
            return f"sitting {found['final_sitting_number']}, vote {found['final_voting_number']}"

        cases.same(one, "print 471 of term 10", found=lambda: vote(10, "471"), expected="sitting 15, vote 50")
        cases.same(one, "named only in the topic", found=lambda: vote(9, "15"), expected="sitting 1, vote 42")
        cases.same(two, "print 471 of term 9", found=lambda: vote(9, "471"), expected="empty")
        cases.same(two, "a print without a vote", found=lambda: vote(10, "471-A"), expected="empty")
        names = ("document_type", "rcl_number", "draft_number", "eli_id", "entry_into_force")
        cases.same(
            one,
            "the other columns",
            found=lambda: [row(10, "471")[name] for name in names],
            expected=["projekt ustawy", "RM-0610-43-24", None, "DU/2026/1248", date(2026, 12, 31)],
        )
        cases.same(
            two,
            "an act without a day, and no act",
            found=lambda: [(row(9, n)["eli_id"], row(9, n)["entry_into_force"]) for n in ("15", "471")],
            expected=[("DU/2026/9", None), (None, None)],
        )
        cases.same(two, "one row per process", found=lambda: row(9, "15") and len(built), expected=4)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
