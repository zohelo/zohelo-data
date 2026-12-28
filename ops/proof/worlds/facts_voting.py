"""What the checks of FACTS-012 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from ops.proof.filled import fill
from ops.proof.present import present
from ops.proof.store import Store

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
        self.store.build(
            *(present("fact_parliament_voting", "fact_parliament_voting_sitting") or ["fact_parliament_voting"])
        )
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
