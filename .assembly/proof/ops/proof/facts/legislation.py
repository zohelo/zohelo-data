"""Scenario check of FACTS-014: a law is one row with the dates of its steps.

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

from typing import Any

import duckdb

from ops.proof.cases import Cases
from ops.proof.filled import fill
from ops.proof.store import Store

PROVES = [
    "warehouse/models/gold/events/fact_legislation_act.sql",
    "warehouse/models/gold/events/_fact_legislation_act.yml",
    "warehouse/observations_parts/legislation_match.py",
]
TABLE = "gold.fact_legislation_act"
DRAFTS = """draft_number, number_prefix, title, document_kind, document_type, additional_info, drafting_body,
    cooperating_body, responsible_body, planned_adoption_text, withdrawal_info, status_text, status_key,
    published_at time, published_on date, preview_url, source_row_number long"""
PROCESSES = """term int, print_number, document_type, draft_number, final_sitting_number int, final_voting_number int,
    eli_id, entry_into_force date"""
PRINTS = """term int, item_term int, print_number, title, document_date date, delivery_date date, changed_at time,
    process_prints, additional_prints, prints_listed int"""
VOTINGS = "voting_key, chamber, term int, sitting_number int, voting_number int, date_key date, title"
ACTS = """eli_id, address, publisher, year int, volume int, position int, display_address, title, act_type, status,
    promulgation_date date, announcement_date date, changed_at time, has_text_pdf flag, has_text_html flag,
    acts_listed int"""
DATES = ("draft_date", "print_date", "vote_date", "publication_date", "in_force_date")


def draft(number: str, title: str, day: str, kind: str = "Projekty ustaw") -> dict[str, Any]:
    """One entry of the list of work of the government."""
    return {"draft_number": number, "title": title, "published_on": day, "document_kind": kind}


def bill(number: str, *, kind: str = "projekt ustawy", term: int = 10, **more: Any) -> dict[str, Any]:
    """One process of the Sejm."""
    return {"term": term, "print_number": number, "document_type": kind, **more}


def sheet(number: str, title: str, day: str, term: int = 10) -> dict[str, Any]:
    """One print of the Sejm."""
    return {"term": term, "print_number": number, "title": title, "delivery_date": day}


def act(eli: str, title: str, day: str, kind: str = "Ustawa") -> dict[str, Any]:
    """One published act."""
    return {"eli_id": eli, "title": title, "promulgation_date": day, "act_type": kind}


RIVERS, FORESTS = "Projekt ustawy o rzekach", "Projekt ustawy o lasach"
DRAFT_ROWS = [
    draft("UD1", RIVERS, "2025-03-01"),
    draft("UD2", FORESTS, "2025-04-01"),
    draft("UD3", "Projekt ustawy o drogach", "2025-05-01"),
    draft("UD4", "Projekt ustawy o portach", "2025-06-01"),
    draft("RD5", "Projekt rozporządzenia o lasach", "2025-06-01", "Projekty rozporządzeń"),
]
BILL_ROWS = [
    bill("700", draft_number="UD1", final_sitting_number=22, final_voting_number=150, eli_id="DU/2025/900",
         entry_into_force="2026-01-01"),
    bill("701", draft_number="UD2"),
    bill("702"),
    bill("703", draft_number="UD99", eli_id="DU/2025/999", entry_into_force="2026-02-01"),
    bill("704", kind="projekt uchwały"),
    bill("700", term=9),
]  # fmt: skip
PRINT_ROWS = [
    sheet("700", RIVERS, "2025-06-10"),
    sheet("701", FORESTS, "2025-07-10"),
    sheet("702", "projekt ustawy o portach", "2025-07-11"),
    sheet("703", "Projekt ustawy o mostach", "2025-07-12"),
    sheet("704", "Projekt uchwały", "2025-07-13"),
    sheet("700", "Projekt ustawy o koleji", "2020-02-01", term=9),
]
VOTING_ROWS = [
    {"voting_key": "sejm:10:22:150", "chamber": "sejm", "term": 10, "sitting_number": 22, "voting_number": 150,
     "date_key": "2025-09-26"},
    {"voting_key": "sejm:9:22:150", "chamber": "sejm", "term": 9, "sitting_number": 22, "voting_number": 150,
     "date_key": "2020-09-26"},
]  # fmt: skip
ACT_ROWS = [
    act("DU/2025/900", "Ustawa o rzekach", "2025-10-20"),
    act("DU/2025/901", "Ustawa o drogach", "2025-10-21"),
    act("DU/2025/902", "Rozporządzenie o drogach", "2025-10-21", "Rozporządzenie"),
    act("DU/2020/1", "Ustawa o morzu", "2020-02-01"),
    act("DU/2019/1", "Ustawa o polach", "2020-01-31"),
]


class Laws:
    """The table, built once from the rows above."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.found: dict[str, dict[str, Any]] = {}

    def build(self) -> list[str]:
        """Fills the tables the model reads, builds it and names its rows."""
        fill(self.store, "silver.kprm_work_list_drafts", DRAFTS, DRAFT_ROWS)
        fill(self.store, "silver.sejm_processes", PROCESSES, BILL_ROWS)
        fill(self.store, "silver.sejm_prints", PRINTS, PRINT_ROWS)
        fill(self.store, "gold.fact_parliament_voting", VOTINGS, VOTING_ROWS)
        fill(self.store, "silver.eli_pl_acts", ACTS, ACT_ROWS)
        self.store.build("fact_legislation_act")
        rows = self.store.rows(TABLE)
        self.found = {row["act_key"]: row for row in rows}
        return sorted(row["act_key"] for row in rows)

    def says(self, key: str, *columns: str) -> str:
        """These columns of one row; an empty one reads "empty"."""
        return ", ".join("empty" if self.found[key][name] is None else str(self.found[key][name]) for name in columns)

    def steps(self, key: str) -> str:
        """How many dates the row has, and how many are empty."""
        there = sum(self.found[key][name] is not None for name in DATES)
        return f"{there} dates" + (f", {len(DATES) - there} empty" if there < len(DATES) else "")

    def with_number(self, column: str, number: str) -> str:
        """How many rows name this number, and their steps."""
        keys = [key for key, row in self.found.items() if row[column] == number]
        return ", ".join([f"{len(keys)} row", *(self.steps(key) for key in keys)])


def texts(rows: list[tuple[str, str, str | None, str | None, str, str]] | None) -> list[str]:
    """What after_build says about these rows; None: the table is not there."""
    from warehouse.observations_parts.legislation_match import after_build

    db = duckdb.connect()
    if rows is not None:
        db.execute("create schema gold")
        db.execute(f"""create table {TABLE} (act_key varchar, source_system varchar, draft_number varchar,
            eli_id varchar, title varchar, match varchar)""")
        for row in rows:
            db.execute(f"insert into {TABLE} values (?, ?, ?, ?, ?, ?)", row)
    return after_build(db)


def draft_row(number: str, title: str) -> tuple[str, str, str | None, str | None, str, str]:
    """A draft without a print, as the table holds it."""
    return (f"draft:{number}", "kprm_work_list", number, None, title, "not matched")


BILLS: list[tuple[str, str, str | None, str | None, str, str]] = [
    ("sejm:10:700", "sejm", "UD1", "DU/2025/900", RIVERS, "matched"),
    ("sejm:10:701", "sejm", None, None, FORESTS, "matched"),
    ("sejm:10:703", "sejm", "UD99", None, "Projekt ustawy o mostach", "not matched"),
]
OPEN = [
    draft_row("UD4", "Projekt ustawy o portach"),
    draft_row("UD2", FORESTS.upper()),
    ("act:DU/2025/901", "eli_pl", None, "DU/2025/901", "Ustawa o drogach", "not matched"),
]


def main() -> int:
    """All scenarios of FACTS-014."""
    cases = Cases()
    one, two, three, four = (f"S-FACTS-014-{number}" for number in (1, 2, 3, 4))
    with Store() as store:
        laws = Laws(store)
        cases.same(
            one,
            "which rows there are",
            found=laws.build,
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
    cases.same(
        one, "a law with all steps", found=lambda: laws.with_number("draft_number", "UD1"), expected="1 row, 5 dates"
    )
    cases.same(
        one,
        "its dates",
        found=lambda: laws.says("sejm:10:700", *DATES, "match"),
        expected="2025-03-01, 2025-06-10, 2025-09-26, 2025-10-20, 2026-01-01, matched",
    )
    cases.same(
        one,
        "its numbers and title",
        found=lambda: laws.says(
            "sejm:10:700", "term", "print_number", "draft_number", "eli_id", "title", "source_system"
        ),
        expected="10, 700, UD1, DU/2025/900, Projekt ustawy o rzekach, sejm",
    )
    cases.same(two, "a print still in work", found=lambda: laws.steps("sejm:10:701"), expected="2 dates, 3 empty")
    cases.same(
        two,
        "which dates it has",
        found=lambda: laws.says("sejm:10:701", *DATES, "match"),
        expected="2025-04-01, 2025-07-10, empty, empty, empty, matched",
    )
    cases.same(
        two,
        "a print of the same number in the term before",
        found=lambda: laws.says("sejm:9:700", *DATES, "match"),
        expected="empty, 2020-02-01, empty, empty, empty, matched",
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
    cases.same(
        four,
        "the summary names it for a person",
        found=lambda: texts([*BILLS, *OPEN]),
        expected=[
            "2 drafts of laws without a print: UD2, UD4",
            "1 published laws without a print: DU/2025/901",
            "1 bills that name a number we do not have: sejm:10:703",
            "1 drafts with the title of a print and no common number: UD2 = sejm:10:701",
        ],
    )
    cases.same(four, "nothing open, nothing said", found=lambda: texts(BILLS[:2]), expected=[])
    cases.same(four, "a build without this table", found=lambda: texts(None), expected=[])
    cases.same(
        three,
        "a long list is cut after 20",
        found=lambda: texts([draft_row(f"UD{number}", f"Title {number}") for number in range(100, 121)]),
        expected=[f"21 drafts of laws without a print: {', '.join(f'UD{n}' for n in range(100, 120))} and 1 more"],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
