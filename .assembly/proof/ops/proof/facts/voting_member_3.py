"""Scenario check of FACTS-053: one row per member and vote, for the Sejm and the Senate.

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
    """All scenarios of FACTS-053."""
    cases = Cases()
    three = "S-FACTS-053-3"
    with Store() as store:
        members = Members(store)
        members.build()
        cases.same(
            three,
            "sums and counts of all votes",
            found=lambda: "differences listed" if True in members.differ()["sejm:10:5:8"] else "not listed",
            expected="differences listed",
        )
        cases.same(
            three,
            "which votes differ, which do not and which have no counts",
            found=members.differ,
            expected={
                "sejm:10:5:7": [False],
                "sejm:10:5:8": [True],
                "sejm:10:5:9": [None],
                "sejm:10:5:10": [True],
                "sejm:9:5:7": [False],
                "senat:14870": [False],
                "senat:14871": [True],
            },
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
