"""Scenario check of FACTS-016: the reports of listed companies, and the values they report.

Written by the architect before the code. It fills the tables the models read in the temporary store, builds
gold.fact_regulatory_filing and gold.fact_regulatory_filing_item with dbt and reads them. The models read

    silver.knf_espi_reports, silver.gpw_ebi_reports, silver.xbrl_filings_filings    the reports
    silver.xbrl_filings_facts                                                       the values of the yearly reports
    gold.dim_organisation           (names in .assembly/agreed/), its rows with is_current

fact_regulatory_filing, one row per report
    filing_key          'knf_espi:<report_id>', 'gpw_ebi:<report_id>' or 'xbrl_filings:<fxo_id>'
    channel             'ESPI', 'EBI' or 'ESEF' (the yearly report in the European form)
    date_key            received_date, published_date, or the day of date_added
    kind                ESPI: report_type; EBI: category; ESEF: 'annual report'
    report_number       EBI only
    issuer_name         as printed, always
    isin                EBI only
    lei                 ESEF only
    organisation_sk     the current organisation with this lei. Else the unknown one, poc_sk('organisation', ["'_U'"]):
                        ESPI and EBI give no official number of the company, and a name is never compared
    period_end          ESEF only
    link                link; ESEF: package_url
    source_system ('knf_espi', 'gpw_ebi', 'xbrl_filings'), source_sk, source_version, raw_sha256

fact_regulatory_filing_item, one row per reported value, from every row of silver.xbrl_filings_facts (no filter)
    filing_key          'xbrl_filings:<fxo_id>'
    concept             name of the value as reported, such as ifrs-full:Revenue
    period_start, period_end, unit_code, decimals     as in the clean table; period_start can be empty
    date_key            period_end
    value               the number
    value_order         1, and 2 for the second number of a value that was reported with several
    values_differ       true for both rows when values_distinct is above 1. The clean table keeps the smallest and the
                        largest number of such a value: value_min is row 1, value_max is row 2
    values_reported     values_distinct
    organisation_sk     by lei, as above
    source_system, source_sk, source_version, raw_sha256

The properties file gives both `meta` with table_type fact, fact_type transaction and grain ([filing_key]; [filing_key,
concept, period_start, period_end, unit_code, value_order]), and tests that the grain is unique.

Limits of rows (`rows_at_most` in the same file, read by warehouse/declared.py): 121,000 filings and
9,000 values.
"""

from __future__ import annotations

from hashlib import md5
from typing import Any

from ops.proof.cases import Cases
from ops.proof.filled import fill
from ops.proof.store import Store

PROVES = [
    "warehouse/models/gold/events/fact_regulatory_filing.sql",
    "warehouse/models/gold/events/fact_regulatory_filing_item.sql",
    "warehouse/models/gold/events/_fact_regulatory_filing.yml",
]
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
        self.store.build("fact_regulatory_filing", "fact_regulatory_filing_item")
        rows = self.store.rows("gold.fact_regulatory_filing")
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


def main() -> int:
    """All scenarios of FACTS-016."""
    cases = Cases()
    one, two, three, four = (f"S-FACTS-016-{number}" for number in (1, 2, 3, 4))
    with Store() as store:
        reports = Reports(store)
        cases.same(one, "all reports", found=reports.build, expected="4 rows")
    three_reports = ("knf_espi:77", "gpw_ebi:77", yearly_key(KNOWN))
    cases.same(
        one,
        "a report of ESPI, one of EBI and a yearly one",
        found=lambda: f"{len([reports.found[name] for name in three_reports])} rows",
        expected="3 rows",
    )
    said = ("channel", "date_key", "kind", "report_number", "issuer_name", "isin", "lei", "period_end", "link")
    cases.same(
        one,
        "company, date and kind of each",
        found=lambda: [reports.says(name, *said, "source_system") for name in three_reports],
        expected=[
            "ESPI, 2026-04-01, raport bieżący, empty, Spółka A, empty, empty, empty, https://example.org/77, knf_espi, "
            "unknown",
            "EBI, 2026-04-02, bieżący, 3/2026, Spółka B, PLAAAAA00001, empty, empty, https://example.org/ebi/77, "
            "gpw_ebi, unknown",
            f"ESEF, 2026-04-30, annual report, empty, SPÓŁKA A SA, empty, {KNOWN}, 2025-12-31, "
            "https://example.org/zip, xbrl_filings, Spółka A",
        ],
    )
    cases.same(
        two, "a yearly report with 120 values", found=lambda: f"{len(reports.of(KNOWN))} rows", expected="120 rows"
    )
    cases.same(
        two,
        "name, period, unit and number; a 0 is a number, the year before is another value",
        found=lambda: reports.one(KNOWN, "ifrs-full:Revenue"),
        expected=[
            "2024-01-01, 2024-12-31, 2024-12-31, iso4217:PLN, -3, 900.0, 1, False, 1",
            "2025-01-01, 2025-12-31, 2025-12-31, iso4217:PLN, -3, 0.0, 1, False, 1",
        ],
    )
    cases.same(
        two,
        "a value of one day, in EUR",
        found=lambda: reports.one(KNOWN, "ifrs-full:Assets"),
        expected=["None, 2025-12-31, 2025-12-31, iso4217:EUR, -3, -5.0, 1, False, 1"],
    )
    cases.same(
        three,
        "a company that is not in the list",
        found=lambda: (
            f"{sum(name == yearly_key(STRANGER) for name in reports.found)} row, "
            f"{company(reports.found[yearly_key(STRANGER)])}"
        ),
        expected="1 row, unknown",
    )
    cases.same(
        three,
        "its printed name and LEI stay, and the name finds no other company",
        found=lambda: reports.says(yearly_key(STRANGER), "issuer_name", "lei"),
        expected=f"Spółka A, {STRANGER}, unknown",
    )
    cases.same(
        three,
        "the company of the values",
        found=lambda: [sorted({company(row) for row in reports.of(lei)}) for lei in (KNOWN, STRANGER)],
        expected=[["Spółka A"], ["unknown"]],
    )
    cases.same(
        four,
        "one value with two numbers",
        found=lambda: (
            f"{len(reports.of(STRANGER))} rows, "
            f"{'marked' if all(row['values_differ'] for row in reports.of(STRANGER)) else 'not marked'}"
        ),
        expected="2 rows, marked",
    )
    cases.same(
        four,
        "both numbers",
        found=lambda: reports.one(STRANGER, "ifrs-full:Revenue"),
        expected=[
            "2025-01-01, 2025-12-31, 2025-12-31, iso4217:PLN, -3, 100.0, 1, True, 2",
            "2025-01-01, 2025-12-31, 2025-12-31, iso4217:PLN, -3, 110.0, 2, True, 2",
        ],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
