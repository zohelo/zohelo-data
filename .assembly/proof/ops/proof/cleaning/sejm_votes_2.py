"""Scenario check of CLEAN-018: one clean table of the votes of the members of the Sejm.

Written by the architect before the code. It fills bronze.sejm_member_votes (LOAD-007) in the temporary store and builds
silver.sejm_member_votes with its data tests. What it relies on:

    the columns     those agreed in .assembly/agreed/warehouse/models/silver/sejm/_sejm_member_votes.yml: term,
                    sitting_number, voting_number, mp_id, club, vote, vote_published, source_version, raw_sha256
    the words       YES for, NO against, ABSTAIN abstained, NO_VOTE did not vote, ABSENT absent. VOTE_VALID,
                    VOTE_INVALID (votes on a list) and PRESENT say nothing about for or against: `vote` is empty. These
                    eight are all words of the API (https://api.sejm.gov.pl/sejm/openapi/, 27 Dec 2026)
    another word    stops the build before the table is replaced, and its message names the word
    one row         per term, sitting_number, voting_number and mp_id; the test "unique" holds this key (CLEAN-001)
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any

from ops.proof.cases import Cases
from ops.proof.sejm import WORDS, voting
from ops.proof.store import Store

PROVES = ["warehouse/models/silver/sejm/sejm_member_votes.sql", "warehouse/models/silver/sejm/_sejm_member_votes.yml"]
TABLE = "silver.sejm_member_votes"
COLUMNS = ["term", "sitting_number", "voting_number", "mp_id", "club", "vote", "vote_published"]
OTHERS = ("VOTE_VALID", "VOTE_INVALID", "PRESENT")


def published(number: int, words: list[str]) -> list[dict[str, Any]]:
    """The loaded rows of one vote of sitting 58."""
    return [
        {
            "entity": f"term10_member_votes_58_{number}",
            "term": "10",
            "sitting_number": "58",
            "voting_number": str(number),
            "mp_id": str(one["MP"]),
            "club": one["club"],
            "vote": one["vote"],
            "raw_sha256": f"{number:064d}",
            "source_version": "20261227T100000Z",
            "ingested_at": datetime(2026, 12, 27, tzinfo=UTC),
            "source_row_number": one["MP"],
        }
        for one in voting(10, 58, number, words)["votes"]
    ]


SITTING = {1: list(WORDS) * 92, 2: ["YES"] * 231 + ["NO"] * 200 + ["ABSTAIN"] * 9 + ["ABSENT"] * 20, 3: list(OTHERS)}


def main() -> int:
    """All scenarios of CLEAN-018."""
    cases = Cases()
    three = "S-CLEAN-018-3"
    with Store() as store:
        store.put("bronze.sejm_member_votes", [row for n, words in SITTING.items() for row in published(n, words)])
        built: list[dict[str, Any]] = []

        def rows() -> list[dict[str, Any]]:
            if not built:
                store.build("sejm_member_votes")
                built.extend(store.rows(TABLE))
            return built

        def sums() -> str:
            equal = 0
            for word, name in (("for", "yes"), ("against", "no"), ("abstained", "abstain")):
                counted = Counter(row["voting_number"] for row in rows() if row["vote"] == word)
                equal += all(counted[n] == voting(10, 58, n, words)[name] for n, words in SITTING.items())
            return f"{equal} equal sums"

        cases.same(three, "for, against, abstained", found=sums, expected="3 equal sums")

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
