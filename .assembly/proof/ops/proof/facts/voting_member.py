"""Scenario check of FACTS-013: one row per member and vote, for the Sejm and the Senate.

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

from collections import Counter
from hashlib import md5
from typing import Any

from ops.proof.cases import Cases
from ops.proof.filled import fill
from ops.proof.store import Store

PROVES = [
    "warehouse/models/gold/events/fact_parliament_voting_member.sql",
    "warehouse/models/gold/events/_fact_parliament_voting_member.yml",
]
TABLE = "gold.fact_parliament_voting_member"
VOTINGS = """voting_key, chamber, term int, sitting_number int, voting_number int, date_key date, title, topic, kind,
    votes_for int, votes_against int, abstained int, voted int, present int, not_participating int, source_system,
    source_sk long"""
PERSONS = "person_sk long, person_key, chamber, term int, member_number, name, office_from date, office_to date"
SEJM = "term int, sitting_number int, voting_number int, mp_id int, club, vote, vote_published"
SENATE = "vote_id long, row_number int, senator_name, senator_id int, mark"
PUBLISHED = {"for": "YES", "against": "NO", "abstained": "ABSTAIN", "absent": "ABSENT", None: "VOTE_VALID"}


def key(*parts: str) -> int:
    """The surrogate key as the macro poc_sk makes it (warehouse/macros/poc_keys.sql)."""
    number = int(md5("|".join(("person", *parts)).encode(), usedforsecurity=False).hexdigest()[:16], 16)
    return number - 2**64 if number >= 2**63 else number


UNKNOWN = key("_U")


def person(chamber: str, term: int, number: int) -> dict[str, Any]:
    """One office of one person."""
    return {
        "person_sk": key(chamber, str(term), str(number)),
        "person_key": f"{chamber}-{term}-{number}",
        "chamber": chamber,
        "term": term,
        "member_number": str(number),
        "name": "made-up name",
    }


def voting(name: str, chamber: str, term: int, day: str, counts: tuple[int | None, ...]) -> dict[str, Any]:
    """One vote with its counts for, against, abstained."""
    numbers = dict(zip(("votes_for", "votes_against", "abstained"), counts, strict=True))
    return {"voting_key": name, "chamber": chamber, "term": term, "date_key": day, "source_system": chamber, **numbers}


def member(number: int, voting_number: int, vote: str | None, *, term: int = 10, club: str = "KO") -> dict[str, Any]:
    """The vote of one member of the Sejm."""
    row = {"term": term, "sitting_number": 5, "voting_number": voting_number, "mp_id": number}
    return {**row, "club": club, "vote": vote, "vote_published": PUBLISHED[vote]}


def senator(vote: int, row: int, number: int | None, mark: str | None) -> dict[str, Any]:
    """One line on the page of a vote of the Senate."""
    return {"vote_id": vote, "row_number": row, "senator_name": "Made-up Name", "senator_id": number, "mark": mark}


WAYS = ["for"] * 240 + ["against"] * 200 + ["abstained"] * 5 + ["absent"] * 15
VOTINGS_ROWS = [
    voting("sejm:10:5:7", "sejm", 10, "2026-01-21", (240, 200, 5)),
    voting("sejm:10:5:8", "sejm", 10, "2026-01-22", (2, 0, 0)),
    voting("sejm:10:5:9", "sejm", 10, "2026-01-22", (None, None, None)),
    voting("sejm:10:5:10", "sejm", 10, "2026-01-22", (1, 1, 0)),
    voting("sejm:9:5:7", "sejm", 9, "2020-01-22", (1, 0, 0)),
    voting("senat:14870", "senat", 11, "2026-01-28", (2, 1, 1)),
    voting("senat:14871", "senat", 11, "2026-01-28", (0, 0, 1)),
]
SEJM_ROWS = [
    *(member(number, 7, vote, club="PiS" if number == 2 else "KO") for number, vote in enumerate(WAYS, 1)),
    *(member(1, 8, "for", club="PSL"), member(2, 8, "for"), member(3, 8, "for")),
    member(1, 9, None),
    member(1, 10, "for"),
    member(1, 7, "for", term=9, club="KO-9"),
]
SENATE_ROWS = [
    senator(14870, 1, 501, "za"),
    senator(14870, 2, None, "za"),
    senator(14870, 3, 502, "przec."),
    senator(14870, 4, 503, "wstrz."),
    senator(14870, 5, 504, "nie gł."),
    senator(14870, 6, 505, "nieob."),
    senator(14870, 7, 1, None),
    senator(14871, 1, 501, "wstrz."),
    senator(14871, 2, 502, "wstrz."),
]
PERSON_ROWS = [
    {"person_sk": UNKNOWN, "person_key": "_U", "name": "unknown"},
    *(person("sejm", 10, number) for number in range(1, 460)),  # member 460 is not in the table yet
    person("sejm", 9, 1),
    *(person("senat", 11, number) for number in (501, 502, 503, 504, 505)),
]


class Members:
    """The table, built once from the rows above."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.found: list[dict[str, Any]] = []

    def build(self) -> str:
        """Fills the tables the model reads, builds it and counts its rows."""
        fill(self.store, "gold.fact_parliament_voting", VOTINGS, VOTINGS_ROWS)
        fill(self.store, "gold.dim_person", PERSONS, PERSON_ROWS)
        fill(self.store, "silver.sejm_member_votes", SEJM, SEJM_ROWS)
        fill(self.store, "silver.senat_senator_votes", SENATE, SENATE_ROWS)
        self.store.build("fact_parliament_voting_member")
        self.found = self.store.rows(TABLE)
        return f"{len(self.found)} rows"

    def of(self, voting_key: str) -> list[dict[str, Any]]:
        """The rows of one vote; without a table there is nothing to look at."""
        if not self.found:
            raise ValueError(f"{TABLE} was not built")
        return sorted((r for r in self.found if r["voting_key"] == voting_key), key=lambda row: row["member_row"])

    def says(self, voting_key: str, member_row: int, *columns: str) -> str:
        """These columns of one member's vote; an empty one reads "empty"."""
        row = next(r for r in self.of(voting_key) if r["member_row"] == member_row)
        return ", ".join("empty" if row[column] is None else str(row[column]) for column in columns)

    def who(self, voting_key: str, member_row: int) -> str:
        """The person of the row, as gold.dim_person names it."""
        names = {row["person_sk"]: row["person_key"] for row in PERSON_ROWS}
        row = next(r for r in self.of(voting_key) if r["member_row"] == member_row)
        return "unknown" if row["person_sk"] == UNKNOWN else names.get(row["person_sk"], "not in the table")

    def differ(self) -> dict[str, list[Any]]:
        """What each vote says about its counts."""
        return {name: sorted({r["counts_differ"] for r in self.of(name)}, key=str) for name in VOTES}


VOTES = [row["voting_key"] for row in VOTINGS_ROWS]


def main() -> int:
    """All scenarios of FACTS-013."""
    cases = Cases()
    one, two, three = (f"S-FACTS-013-{number}" for number in (1, 2, 3))
    with Store() as store:
        members = Members(store)
        cases.same(one, "all votes of both chambers", found=members.build, expected="475 rows")
        cases.same(
            one, "one vote of the Sejm", found=lambda: f"{len(members.of('sejm:10:5:7'))} rows", expected="460 rows"
        )
        cases.same(
            one,
            "how the 460 voted",
            found=lambda: dict(Counter(row["vote"] for row in members.of("sejm:10:5:7"))),
            expected={"for": 240, "against": 200, "abstained": 5, "absent": 15},
        )
        said = ("chamber", "term", "date_key", "member_number", "club", "vote", "vote_published", "source_system")
        cases.same(
            one,
            "a member with the club on that day",
            found=lambda: [members.says("sejm:10:5:7", 1, *said), members.says("sejm:10:5:8", 1, *said)],
            expected=[
                "sejm, 10, 2026-01-21, 1, KO, for, YES, sejm",
                "sejm, 10, 2026-01-22, 1, PSL, for, YES, sejm",
            ],
        )
        cases.same(
            one,
            "the same number in two terms is two persons",
            found=lambda: [members.who("sejm:10:5:7", 1), members.who("sejm:9:5:7", 1)],
            expected=["sejm-10-1", "sejm-9-1"],
        )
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
        cases.same(
            one,
            "no column with a name",
            found=lambda: [name for name in members.of("senat:14870")[0] if "name" in name],
            expected=[],
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
