"""Scenario check of FACTS-012: the votes of the Sejm and the Senate are one table, their sitting days another.

Written by the architect before the code. It fills the four clean tables in the temporary store, builds the two new
tables with dbt and reads them. The models read the clean tables only:

    silver.sejm_votings, silver.senat_votes              -> gold.fact_parliament_voting
    silver.sejm_sitting_days, silver.senat_sitting_days  -> gold.fact_parliament_voting_sitting

fact_parliament_voting, one row per vote
    voting_key           'sejm:<term>:<sitting_number>:<voting_number>' or 'senat:<vote_id>'
    chamber              'sejm' or 'senat'
    term                 as in the clean table; the clean tables of the Senate hold only its term 11, so 11 there
    sitting_number, voting_number (Senate: vote_number), date_key (the day of the vote)
    title, topic         Sejm: title and topic; Senate: subject and subtitle
    kind                 Sejm: kind as published; Senate: empty
    votes_for, votes_against, abstained, voted (Sejm: total_voted; Senate: voted), present, not_participating
                         as in the clean table; the Senate has no present and no not_participating.
                         Empty stays empty (not counted, or not read yet) and a real 0 stays 0.
    source_system ('sejm' or 'senat'), source_sk, source_version, raw_sha256

fact_parliament_voting_sitting, one row per chamber, term, sitting and day
    chamber, term, sitting_number, date_key
    is_held              Sejm: is_held; Senate: is_finished or day_page_landed
    votings_listed       Sejm: votings_listed; Senate: votes_listed
    source_system, source_sk, source_version, raw_sha256

The properties file gives both models `meta` with table_type fact and grain ([voting_key]; [chamber, term,
sitting_number, date_key]) and fact_type transaction for the votes and factless for the days (rule in
ops/repo_check.py, FACT_TYPES). It tests that the grain is unique.
Limits of rows (`rows_at_most` in the same file, read by warehouse/declared.py): 26,000 votes and
1,000 days.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from ops.proof.cases import Cases
from ops.proof.filled import fill
from ops.proof.store import Store

PROVES = [
    "warehouse/models/gold/events/fact_parliament_voting.sql",
    "warehouse/models/gold/events/fact_parliament_voting_sitting.sql",
    "warehouse/models/gold/events/_fact_parliament_voting.yml",
]
SEJM = """term int, item_term int, sitting_number int, sitting_day int, voting_number int, voted_at time,
    voting_date date, kind, is_list_vote flag, majority_type, majority_votes int, title, topic, description, yes int,
    no int, abstain int, not_participating int, total_voted int, present int, against_all int, voting_options int,
    votings_listed int"""
SENATE = """vote_id long, sitting_id, sitting_number int, day_number int, day_date date, vote_number int, subject,
    subtitle, is_finished flag, results_landed flag, voted int, votes_for int, votes_against int, abstained int,
    senators_listed int, mark_counts, result_title, result_version, result_raw_sha256"""
SEJM_DAYS = """term int, sitting_number int, day_date date, sitting_title, is_current_sitting flag, is_held flag,
    votings_listed int"""
SENATE_DAYS = """sitting_id, sitting_number int, day_number int, day_date date, sitting_date_text, status_text,
    is_finished flag, day_page_landed flag, votes_listed long"""


def sejm(term: int, sitting: int, number: int, day: str, **more: Any) -> dict[str, Any]:
    """One vote of the Sejm as the clean table holds it."""
    row = {"term": term, "sitting_number": sitting, "voting_number": number, "voting_date": day}
    given = {"voted_at": f"{day}T12:00:00", "kind": "ELECTRONIC", "is_list_vote": False, "title": f"Druk {number}"}
    counts = {"yes": 240, "no": 200, "abstain": 5, "not_participating": 15, "total_voted": 445, "present": 445}
    return {**row, **given, **counts, "topic": "całość projektu", **more}


def senate(vote: int, sitting: int, number: int, day: str, **more: Any) -> dict[str, Any]:
    """One vote of the Senate as the clean table holds it."""
    row = {"vote_id": vote, "sitting_id": f"s{sitting}", "sitting_number": sitting, "day_number": 1, "day_date": day}
    counts = {"voted": 92, "votes_for": 60, "votes_against": 30, "abstained": 2, "results_landed": True}
    return {**row, "vote_number": number, "subject": "Ustawa o rzekach", "is_finished": True, **counts, **more}


NOTHING = {"yes": None, "no": None, "abstain": None}
NOT_COUNTED = {**NOTHING, "not_participating": None, "total_voted": None, "present": None}
VOTES = [
    sejm(10, 5, 7, "2026-01-21"),
    sejm(10, 5, 8, "2026-01-22", kind="TRADITIONAL", **NOT_COUNTED),
    sejm(10, 5, 9, "2026-01-22", kind="ON_LIST", is_list_vote=True, **{**NOT_COUNTED, "total_voted": 431}),
    sejm(10, 6, 7, "2026-02-04", yes=445, no=0, abstain=0),
    sejm(9, 5, 7, "2020-01-22"),
]
SENATE_VOTES = [
    senate(14870, 5, 1, "2026-01-28", subtitle="głosowanie nad całością"),
    senate(
        14871, 5, 2, "2026-01-28", voted=None, votes_for=None, votes_against=None, abstained=None, results_landed=False
    ),
    senate(14900, 6, 1, "2026-02-11", votes_against=0),
]
DAYS = [
    {"term": 10, "sitting_number": 5, "day_date": f"2026-01-{day}", "is_held": True, "votings_listed": listed}
    for day, listed in ((21, 1), (22, 2), (23, None))
] + [
    {"term": 10, "sitting_number": 6, "day_date": "2026-02-04", "is_held": False, "votings_listed": None},
    {"term": 9, "sitting_number": 5, "day_date": "2020-01-22", "is_held": True, "votings_listed": 1},
]
SENATE_DAY_ROWS = [
    {"sitting_id": "s5", "sitting_number": 5, "day_number": 1, "day_date": "2026-01-28", "votes_listed": 2,
     "is_finished": True, "day_page_landed": True},
    {"sitting_id": "s6", "sitting_number": 6, "day_number": 1, "day_date": "2026-02-11", "votes_listed": 1,
     "is_finished": False, "day_page_landed": True},
    {"sitting_id": "s6", "sitting_number": 6, "day_number": 2, "day_date": "2026-02-12", "votes_listed": None,
     "is_finished": False, "day_page_landed": False},
]  # fmt: skip


class Votes:
    """The two tables, built from the clean ones above."""

    def __init__(self, store: Store) -> None:
        self.store = store

    def build(self) -> str:
        """Fills the clean tables, builds, and counts the votes."""
        fill(self.store, "silver.sejm_votings", SEJM, VOTES)
        fill(self.store, "silver.senat_votes", SENATE, SENATE_VOTES)
        fill(self.store, "silver.sejm_sitting_days", SEJM_DAYS, DAYS)
        fill(self.store, "silver.senat_sitting_days", SENATE_DAYS, SENATE_DAY_ROWS)
        self.store.build("fact_parliament_voting", "fact_parliament_voting_sitting")
        return f"{len(self.store.rows('gold.fact_parliament_voting'))} rows"

    def count(self, *keys: str) -> str:
        """How many rows these votes have together."""
        return f"{sum(row['voting_key'] in keys for row in self.store.rows('gold.fact_parliament_voting'))} rows"

    def vote(self, key: str, *columns: str) -> str:
        """These columns of one vote; an empty one reads "empty"."""
        row = next(r for r in self.store.rows("gold.fact_parliament_voting") if r["voting_key"] == key)
        return ", ".join("empty" if row[column] is None else str(row[column]) for column in columns)

    def differences(self) -> str:
        """Sittings whose number of votes is not that of the clean tables, which the old tables copied row by row."""
        old = Counter(("sejm", row["term"], row["sitting_number"]) for row in VOTES)
        old.update(("senat", 11, row["sitting_number"]) for row in SENATE_VOTES)
        rows = self.store.rows("gold.fact_parliament_voting")
        new = Counter((row["chamber"], row["term"], row["sitting_number"]) for row in rows)
        return f"{sum(old[key] != new[key] for key in old | new)} differences"

    def days(self, chamber: str, term: int, sitting: int) -> list[str]:
        """The days of one sitting."""
        rows = self.store.rows("gold.fact_parliament_voting_sitting")
        found = [r for r in rows if (r["chamber"], r["term"], r["sitting_number"]) == (chamber, term, sitting)]
        words = {True: "held", False: "planned"}
        return sorted(f"{r['date_key']} {words[r['is_held']]} {r['votings_listed']}" for r in found)


def main() -> int:
    """All scenarios of FACTS-012."""
    cases = Cases()
    with Store() as store:
        votes = Votes(store)
        one, two, three, four = (f"S-FACTS-012-{number}" for number in (1, 2, 3, 4))
        cases.same(three, "votes with the same numbers in two terms", found=votes.build, expected="8 rows")
        cases.same(
            one,
            "a vote of each chamber",
            found=lambda: votes.count("sejm:10:5:7", "senat:14870"),
            expected="2 rows",
        )
        said = ("chamber", "term", "sitting_number", "voting_number", "date_key", "title", "topic", "kind")
        counts = ("votes_for", "votes_against", "abstained", "voted", "present", "not_participating", "source_system")
        cases.same(
            one,
            "the vote of the Sejm",
            found=lambda: [votes.vote("sejm:10:5:7", *said), votes.vote("sejm:10:5:7", *counts)],
            expected=[
                "sejm, 10, 5, 7, 2026-01-21, Druk 7, całość projektu, ELECTRONIC",
                "240, 200, 5, 445, 445, 15, sejm",
            ],
        )
        cases.same(
            one,
            "the vote of the Senate",
            found=lambda: [votes.vote("senat:14870", *said), votes.vote("senat:14870", *counts)],
            expected=[
                "senat, 11, 5, 1, 2026-01-28, Ustawa o rzekach, głosowanie nad całością, empty",
                "60, 30, 2, 92, empty, empty, senat",
            ],
        )
        cases.same(three, "votes per sitting", found=votes.differences, expected="0 differences")
        cases.same(
            two, "a vote by show of hands", found=lambda: votes.vote("sejm:10:5:8", "votes_for"), expected="empty"
        )
        cases.same(
            two,
            "all its counts",
            found=lambda: votes.vote("sejm:10:5:8", *counts[:6]),
            expected="empty, empty, empty, empty, empty, empty",
        )
        cases.same(
            two,
            "a vote on a list keeps the number of voters",
            found=lambda: votes.vote("sejm:10:5:9", *counts[:4]),
            expected="empty, empty, empty, 431",
        )
        cases.same(
            two,
            "a vote of the Senate whose page is not read yet",
            found=lambda: votes.vote("senat:14871", *counts[:4]),
            expected="empty, empty, empty, empty",
        )
        cases.same(
            two,
            "nobody against is 0, not empty",
            found=lambda: [votes.vote("sejm:10:6:7", *counts[:3]), votes.vote("senat:14900", *counts[:3])],
            expected=["445, 0, 0", "60, 0, 2"],
        )
        cases.same(
            four, "a sitting of three days", found=lambda: f"{len(votes.days('sejm', 10, 5))} rows", expected="3 rows"
        )
        cases.same(
            four,
            "its days",
            found=lambda: votes.days("sejm", 10, 5),
            expected=["2026-01-21 held 1", "2026-01-22 held 2", "2026-01-23 held None"],
        )
        cases.same(
            four,
            "days of the Senate and a planned day of the Sejm",
            found=lambda: [*votes.days("senat", 11, 5), *votes.days("senat", 11, 6), *votes.days("sejm", 10, 6)],
            expected=["2026-01-28 held 2", "2026-02-11 held 1", "2026-02-12 planned None", "2026-02-04 planned None"],
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
