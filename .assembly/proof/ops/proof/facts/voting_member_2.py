"""Scenario check of FACTS-052: one row per member and vote, for the Sejm and the Senate.

Written by the architect before the code. It fills the tables the model reads in the temporary store, builds
gold.fact_parliament_voting_member with dbt and reads it. The model reads

    silver.sejm_member_votes            (CLEAN-008)  every member of the Sejm in every vote
    silver.senat_senator_votes                       every line of the page of a vote of the Senate
    gold.fact_parliament_voting         (FACTS-012)  day, chamber, term and counts, joined by voting_key
    gold.dim_person                     (DIM-007)    the person, by chamber, term and member_number
    (names in .assembly/agreed/)

Columns, one row per voting_key and member_row
    voting_key      as in gold.fact_parliament_voting
    chamber, term, date_key     those of the vote
    member_row      integer: Sejm mp_id, Senate row_number (the line on the page)
    member_number   text: Sejm mp_id, Senate senator_id; empty when the printed name fits no senator or several
    person_sk       gold.dim_person.person_sk of the member's office in this chamber and term; the unknown person,
                    poc_sk('person', ["'_U'"]), when there is no member_number or no such person in the table
    club            Sejm: the club published with the vote; Senate: empty, because the Senate publishes only the clubs
                    of today and nothing is guessed
    vote            'for', 'against', 'abstained', 'did not vote', 'absent' or empty. Sejm: as in the clean table.
                    Senate: za, przec., wstrz., nie gł., nieob. in this order; an empty mark stays empty
    vote_published  the mark as published; Senate: mark
    counts_differ   true for every row of a vote whose rows for, against and abstained are not as many as the vote's
                    own counts, else false; empty when the vote has no counts. These rows are the list of differences
    source_system ('sejm' or 'senat'), source_sk, source_version, raw_sha256
No column holds a name: names stand in gold.dim_person only.

The properties file gives `meta` with table_type fact, fact_type transaction and grain [voting_key, member_row], and
tests that the grain is unique.
Limits of rows (`rows_at_most` in the same file, read by warehouse/declared.py): 11,000,000.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.worlds.facts_voting_member import Members

PROVES = [
    "warehouse/models/gold/events/fact_parliament_voting_member.sql",
    "warehouse/models/gold/events/_fact_parliament_voting_member.yml",
]


def main() -> int:
    """All scenarios of FACTS-052."""
    cases = Cases()
    one = "S-FACTS-052-1"
    two = "S-FACTS-052-2"
    with Store() as store:
        members = Members(store)
        members.build()
        said = ("chamber", "term", "date_key", "member_number", "club", "vote", "vote_published", "source_system")
        cases.same(
            one,
            "a vote on a list has no way of voting",
            found=lambda: members.says("sejm:10:5:9", 1, "vote", "vote_published"),
            expected="empty, VOTE_VALID",
        )
        cases.same(
            one,
            "the marks of the Senate",
            found=lambda: [members.says("senat:14870", row, "vote", "vote_published") for row in range(1, 8)],
            expected=[
                "for, za",
                "for, za",
                "against, przec.",
                "abstained, wstrz.",
                "did not vote, nie gł.",
                "absent, nieob.",
                "empty, empty",
            ],
        )
        cases.same(
            one,
            "a senator, without a club",
            found=lambda: [members.says("senat:14870", 1, *said), members.who("senat:14870", 1)],
            expected=["senat, 11, 2026-01-28, 501, empty, for, za, senat", "senat-11-501"],
        )
        cases.same(
            two, "a name that fits two senators", found=lambda: members.who("senat:14870", 2), expected="unknown"
        )
        cases.same(
            two,
            "the vote itself is there",
            found=lambda: members.says("senat:14870", 2, "member_number", "vote"),
            expected="empty, for",
        )
        cases.same(
            two,
            "a member who is not in the table of persons, and a senator with the number of a member of the Sejm",
            found=lambda: [members.who("sejm:10:5:7", 460), members.who("senat:14870", 7)],
            expected=["unknown", "unknown"],
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
