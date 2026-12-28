"""What the checks of FACTS-014 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from typing import Any

import duckdb

from ops.proof.filled import fill
from ops.proof.store import Store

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
        rows = self.store.rows(TABLE) if self.store.exists(TABLE) else []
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
