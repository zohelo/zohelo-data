"""Scenario check of FACTS-054: a law is one row with the dates of its steps.

Written by the architect before the code. It fills the tables the model reads in the temporary store, builds
gold.fact_legislation_act with dbt and reads it; then it calls after_build of
warehouse/observations_parts/legislation_match.py on small tables. The model reads

    silver.kprm_work_list_drafts   drafts of the government; a draft of a law has document_kind 'Projekty ustaw'
    silver.sejm_processes          (names in .assembly/agreed/) a bill has document_type 'projekt ustawy'
    silver.sejm_prints             day (delivery_date) and title of the print, by term and print_number
    gold.fact_parliament_voting    day of the final vote, voting_key 'sejm:<term>:<sitting>:<voting>'
    silver.eli_pl_acts             day of publication (promulgation_date), by eli_id; a law has act_type 'Ustawa'

Rows
    1. every bill of silver.sejm_processes, act_key 'sejm:<term>:<print_number>'
    2. every draft of a law that no bill names by its number, act_key 'draft:<draft_number>'
    3. every law that no bill names by its ELI and that was published on or after the day of the first print of all
       bills, act_key 'act:<eli_id>'. Laws published before the prints begin are left out.
Columns
    act_key, term (integer), print_number, draft_number, eli_id, title (of the print, the draft or the act)
    draft_date         published_on of the draft
    print_date         delivery_date of the print
    vote_date          day of the final vote
    publication_date   promulgation_date of the act
    in_force_date      entry_into_force of the process
    match              'matched' for a bill when every number it names (draft_number, eli_id) was found in its table,
                       else 'not matched'. A bill that names no draft is matched too: not every bill comes from the
                       government. Rows of kinds 2 and 3 are 'not matched'.
    source_system ('sejm', 'kprm_work_list', 'eli_pl' for the three kinds), source_sk, source_version, raw_sha256
A step that has not happened, or whose number was not found, has an empty date. Only numbers join; titles never do.

The properties file gives `meta` with table_type fact, fact_type accumulating_snapshot and grain [act_key], and tests
that act_key is unique.

legislation_match.after_build(db) (ops/runs/find_rules.py) reads gold.fact_legislation_act only and gives one text per
kind of open step, none for a kind without rows, and an empty list when the table is not there:

    "<n> drafts of laws without a print: <draft numbers>"
    "<n> published laws without a print: <ELIs>"
    "<n> bills that name a number we do not have: <act_keys>"
    "<n> drafts with the title of a print and no common number: <draft number> = <act_key of the bill>, ..."
The numbers are sorted, joined by ", ", at most 20, then " and <m> more". The last text is a hint for a person: titles
are the same when they are equal without regard to upper and lower case.

Limits of rows (`rows_at_most` in the same file, read by warehouse/declared.py): 300,000.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.worlds.facts_legislation import DATES, Laws

PROVES = [
    "warehouse/models/gold/events/fact_legislation_act.sql",
    "warehouse/models/gold/events/_fact_legislation_act.yml",
]


def main() -> int:
    """All scenarios of FACTS-054."""
    cases = Cases()
    one = "S-FACTS-054-1"
    three = "S-FACTS-054-3"
    four = "S-FACTS-054-4"
    with Store() as store:
        laws = Laws(store)
        laws.build()
        cases.same(
            one,
            "which rows there are",
            found=lambda: sorted(laws.found),
            expected=[
                "act:DU/2020/1",
                "act:DU/2025/901",
                "draft:UD3",
                "draft:UD4",
                "sejm:10:700",
                "sejm:10:701",
                "sejm:10:702",
                "sejm:10:703",
                "sejm:9:700",
            ],
        )
    cases.same(three, "a draft without a print", found=lambda: laws.says("draft:UD3", "match"), expected="not matched")
    cases.same(
        three,
        "its row",
        found=lambda: laws.says("draft:UD3", "print_number", *DATES, "title", "source_system"),
        expected="empty, 2025-05-01, empty, empty, empty, empty, Projekt ustawy o drogach, kprm_work_list",
    )
    cases.same(
        three,
        "a law without a print",
        found=lambda: laws.says("act:DU/2025/901", *DATES, "title", "match", "source_system"),
        expected="empty, empty, empty, 2025-10-21, empty, Ustawa o drogach, not matched, eli_pl",
    )
    cases.same(
        three,
        "a bill whose numbers are not in our tables",
        found=lambda: laws.says("sejm:10:703", *DATES, "match"),
        expected="empty, 2025-07-12, empty, empty, 2026-02-01, not matched",
    )
    cases.same(
        four, "the same title and no number", found=lambda: laws.says("draft:UD4", "match"), expected="not matched"
    )
    cases.same(
        four,
        "the bill of that title has no draft",
        found=lambda: laws.says("sejm:10:702", "draft_number", *DATES),
        expected="empty, empty, 2025-07-11, empty, empty, empty",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
