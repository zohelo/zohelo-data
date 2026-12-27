"""Scenario check of LOAD-007: the votes of each member of the Sejm are loaded.

Written by the architect before the code. It lands answers of the server (ops/proof/sejm.py) in the temporary store and
runs bronze.load of sejm. What it relies on:

    the files        term<t>_member_votes_<sitting>_<number> (FETCH-020), one JSON object for each vote
    the table        bronze.sejm_member_votes, one row per vote and member: entity, term, sitting_number, voting_number,
                     mp_id, club, vote and the columns that every table of this source has; all text as published. The
                     names are not loaded, they stand in bronze.sejm_members
    its description  in warehouse/models/bronze/sejm_member_votes.yml, a dbt source of its own with the name
                     sejm_member_votes, the schema bronze, "landing" under meta and the facts of LOAD-006
    a list vote      has the mark VOTE_VALID; its choices ("listVotes") are not loaded
    many files       only votes that are not in the table yet are looked up in Landing, because there are 15,000 of them
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.sejm import marks, voting
from ops.proof.store import Store

PROVES = [
    "ingestion/to_bronze/sejm/__init__.py",
    "ingestion/to_bronze/sejm/member_votes.py",
    "warehouse/models/bronze/sejm_member_votes.yml",
]
ROOT = Path(__file__).resolve().parents[3]
TABLE = "bronze.sejm_member_votes"
DAY = dict.fromkeys(("version", "ingested"), "20261201T100000Z")


def land(store: Store, sitting: int, number: int, words: list[str], **more: Any) -> None:
    """The stored answer about one vote, and the lists from which the votes are known."""
    entry = voting(10, sitting, number, words) | more
    short = [{key: value for key, value in entry.items() if key != "votes"}]
    days = [{"proceeding": n, "date": "2026-12-01", "votingsNum": 1} for n in range(1, sitting + 1)]
    copy = dict.fromkeys(("version", "ingested"), f"202612{sitting:02d}T090000Z")
    store.land("sejm", "term10_voting_days", json.dumps(days).encode(), **copy)
    store.land("sejm", f"term10_votings_{sitting}", json.dumps(short).encode(), **copy)
    store.land("sejm", f"term10_member_votes_{sitting}_{number}", json.dumps(entry).encode(), **DAY)


def rows(store: Store) -> list[dict[str, Any]]:
    """What is in the table."""
    return store.rows(TABLE) if store.exists(TABLE) else []


def first(store: Store) -> str:
    """One file with 460 members."""
    found = rows(store)
    names = {name for row in found for name in row if "name" in name} | {
        str(value) for row in found for value in row.values() if "Próba" in str(value)
    }
    wrong = Counter(row["vote"] for row in found) != Counter(marks(460))
    keys = {(row["term"], row["sitting_number"], row["voting_number"], row["club"]) for row in found}
    numbers = {row["mp_id"] for row in found}
    if wrong or names or keys != {("10", "1", "7", "KLUB")} or numbers != {str(n) for n in range(1, 461)}:
        return f"{len(found)} rows, names {sorted(names)[:2]}, {sorted(keys)[:2]}, {found[:1]}"
    return f"{len(found)} rows"


def described() -> str:
    """The description of the table."""
    content = yaml.safe_load((ROOT / PROVES[2]).read_text(encoding="utf-8"))
    (source,) = content["sources"]
    text = " ".join(source["tables"][0].get("description", "").split())
    right = "one row per" in text.lower() and "mp_id" in text.partition("Identified by")[2]
    named = (source["name"], source["schema"], source["tables"][0]["name"], "landing" in source.get("meta", {}))
    return (
        "described"
        if right and named == ("sejm_member_votes", "bronze", "sejm_member_votes", True)
        else f"{named}: {text}"
    )


def main() -> int:
    """All scenarios of LOAD-007."""
    cases = Cases()
    one, two = "S-LOAD-007-1", "S-LOAD-007-2"
    with Store() as store:
        land(store, 1, 7, marks(460))
        store.step("sejm", "bronze.load")
        cases.same(one, "1 file", found=lambda: first(store), expected="460 rows")
        cases.same(one, "the description", found=described, expected="described")

        def again() -> str:
            before = rows(store)
            store.step("sejm", "bronze.load")
            return f"{len(rows(store)) - len(before)} rows" if before else "no table"

        cases.same(two, "second time", found=again, expected="0 rows")

        def more() -> str:
            land(store, 2, 1, ["VOTE_VALID", "ABSENT"])
            land(store, 3, 1, marks(3), votes="none")
            store.step("sejm", "bronze.load")
            found = Counter((row["sitting_number"], row["vote"]) for row in rows(store) if row["sitting_number"] != "1")
            refused = [r["entity"] for r in store.rows("bronze.sejm_rejected_files")]
            return f"{sorted(found)}, refused {refused}"

        cases.same(
            one,
            "a vote on a list, and an answer without votes",
            found=more,
            expected="[('2', 'ABSENT'), ('2', 'VOTE_VALID')], refused ['term10_member_votes_3_1']",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
