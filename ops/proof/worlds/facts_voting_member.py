"""What the checks of FACTS-013 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from hashlib import md5
from typing import Any

from ops.proof.filled import fill
from ops.proof.store import Store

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
        self.found = self.store.rows(TABLE) if self.store.exists(TABLE) else []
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
