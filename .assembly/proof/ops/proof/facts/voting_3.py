"""Scenario check of FACTS-051: the votes of the Sejm and the Senate are one table, their sitting days another.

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

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.worlds.facts_voting import Votes

PROVES = [
    "warehouse/models/gold/events/fact_parliament_voting.sql",
    "warehouse/models/gold/events/fact_parliament_voting_sitting.sql",
    "warehouse/models/gold/events/_fact_parliament_voting.yml",
]


def main() -> int:
    """All scenarios of FACTS-051."""
    cases = Cases()
    with Store() as store:
        votes = Votes(store)
        four = "S-FACTS-051-4"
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
