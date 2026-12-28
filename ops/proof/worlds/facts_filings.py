"""What the checks of FACTS-016 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from hashlib import md5
from typing import Any

from ops.proof.filled import fill
from ops.proof.present import present
from ops.proof.store import Store

ESPI = "report_id, issuer_name, received_date date, report_type, link, listed_for_day int, entity, ingested_at"
EBI = """report_id, published_at time, published_date date, category, report_number, issuer_name, isin, link, entity,
    ingested_at"""
ESEF = """fxo_id, lei, issuer_name, period_end date, country_code, report_standard, filing_sequence int,
    filings_for_period long, date_added time, processed_at time, error_count int, warning_count int,
    inconsistency_count int, package_sha256, package_url, report_url, viewer_url, json_url, has_json flag,
    filing_id long, ingested_at"""
VALUES = """fxo_id, lei, filing_sequence int, filings_for_period long, concept, period_start date, period_end date,
    unit_code, value number, value_min number, value_max number, values_distinct long, facts long, decimals,
    is_reporting_period flag, reporting_period_candidates long"""
COMPANIES = "organisation_sk long, organisation_key, name, krs, regon, nip, lei, is_current flag"
KNOWN, STRANGER = "259400AAAAAAAAAAAA01", "259400BBBBBBBBBBBB02"


def key(*parts: str) -> int:
    """The surrogate key as the macro poc_sk makes it (warehouse/macros/poc_keys.sql)."""
    number = int(md5("|".join(parts).encode(), usedforsecurity=False).hexdigest()[:16], 16)
    return number - 2**64 if number >= 2**63 else number


UNKNOWN = key("organisation", "_U")
COMPANY_ROWS = [
    {"organisation_sk": UNKNOWN, "organisation_key": "_U", "name": "unknown", "is_current": True},
    {"organisation_sk": 1, "organisation_key": "A", "name": "Spółka A", "lei": KNOWN, "is_current": True},
    {"organisation_sk": 2, "organisation_key": "A", "name": "Spółka A dawniej", "lei": KNOWN, "is_current": False},
]
ESPI_ROWS = [
    {"report_id": "77", "issuer_name": "Spółka A", "received_date": "2026-04-01", "report_type": "raport bieżący",
     "link": "https://example.org/77"},
]  # fmt: skip
EBI_ROWS = [
    {"report_id": "77", "issuer_name": "Spółka B", "published_at": "2026-04-02T23:30:00",
     "published_date": "2026-04-02", "category": "bieżący", "report_number": "3/2026", "isin": "PLAAAAA00001",
     "link": "https://example.org/ebi/77"},
]  # fmt: skip


def yearly(lei: str, name: str) -> dict[str, Any]:
    """One yearly report in the European form."""
    row = {"fxo_id": f"{lei}-2025-12-31-ESEF-PL-0", "lei": lei, "issuer_name": name, "period_end": "2025-12-31"}
    return {**row, "date_added": "2026-04-30T10:00:00", "package_url": "https://example.org/zip", "country_code": "PL"}


def value(lei: str, concept: str, low: float, high: float | None = None, **more: Any) -> dict[str, Any]:
    """One reported value; with `high` it was reported with two numbers."""
    row = {"fxo_id": f"{lei}-2025-12-31-ESEF-PL-0", "lei": lei, "concept": concept, "unit_code": "iso4217:PLN"}
    period = {"period_start": "2025-01-01", "period_end": "2025-12-31", "decimals": "-3", "is_reporting_period": True}
    numbers = {
        "value_min": low,
        "value_max": low if high is None else high,
        "values_distinct": 1 if high is None else 2,
    }
    return {**row, **period, **numbers, "value": low if high is None else None, **more}


ESEF_ROWS = [yearly(KNOWN, "SPÓŁKA A SA"), yearly(STRANGER, "Spółka A")]
VALUE_ROWS = [
    *(value(KNOWN, f"ifrs-full:Item{number}", number) for number in range(1, 118)),
    value(KNOWN, "ifrs-full:Revenue", 0),
    value(KNOWN, "ifrs-full:Revenue", 900, period_start="2024-01-01", period_end="2024-12-31",
          is_reporting_period=False),
    value(KNOWN, "ifrs-full:Assets", -5, period_start=None, unit_code="iso4217:EUR"),
    value(STRANGER, "ifrs-full:Revenue", 100, 110),
]  # fmt: skip


class Reports:
    """The two tables, built once from the rows above."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.found: dict[str, dict[str, Any]] = {}
        self.items: list[dict[str, Any]] = []

    def build(self) -> str:
        """Fills the tables the models read, builds them and counts the reports."""
        fill(self.store, "silver.knf_espi_reports", ESPI, ESPI_ROWS)
        fill(self.store, "silver.gpw_ebi_reports", EBI, EBI_ROWS)
        fill(self.store, "silver.xbrl_filings_filings", ESEF, ESEF_ROWS)
        fill(self.store, "silver.xbrl_filings_facts", VALUES, VALUE_ROWS)
        fill(self.store, "gold.dim_organisation", COMPANIES, COMPANY_ROWS)
        self.store.build(
            *(present("fact_regulatory_filing", "fact_regulatory_filing_item") or ["fact_regulatory_filing"])
        )
        rows = self.store.rows("gold.fact_regulatory_filing") if present("fact_regulatory_filing") else []
        if present("fact_regulatory_filing_item"):
            self.items = self.store.rows("gold.fact_regulatory_filing_item")
        self.found = {row["filing_key"]: row for row in rows}
        return f"{len(rows)} rows"

    def says(self, filing: str, *columns: str) -> str:
        """These columns of one report, and the company it points to."""
        row = self.found[filing]
        words = ["empty" if row[column] is None else str(row[column]) for column in columns]
        return ", ".join([*words, company(row)])

    def of(self, lei: str) -> list[dict[str, Any]]:
        """The values of one yearly report."""
        if not self.items:
            raise ValueError("gold.fact_regulatory_filing_item was not built")
        return [row for row in self.items if row["filing_key"] == yearly_key(lei)]

    def one(self, lei: str, concept: str) -> list[str]:
        """The rows of one value."""
        columns = ("period_start", "period_end", "date_key", "unit_code", "decimals", "value", "value_order")
        marks = ("values_differ", "values_reported")
        rows = [row for row in self.of(lei) if row["concept"] == concept]
        return sorted(", ".join(str(row[column]) for column in columns + marks) for row in rows)


def yearly_key(lei: str) -> str:
    """The key of the yearly report of a company."""
    return f"xbrl_filings:{lei}-2025-12-31-ESEF-PL-0"


def company(row: dict[str, Any]) -> str:
    """The company a row points to."""
    names = {entry["organisation_sk"]: entry["name"] for entry in COMPANY_ROWS}
    return names.get(row["organisation_sk"], "not in the table")
