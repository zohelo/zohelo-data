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

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.worlds.facts_filings import KNOWN, STRANGER, Reports, company, yearly_key

PROVES = [
    "warehouse/models/gold/events/fact_regulatory_filing.sql",
    "warehouse/models/gold/events/_fact_regulatory_filing.yml",
]


def main() -> int:
    """All scenarios of FACTS-016."""
    cases = Cases()
    one = "S-FACTS-016-1"
    three = "S-FACTS-016-3"
    with Store() as store:
        reports = Reports(store)
        counted = reports.build()
        cases.same(one, "all reports", found=counted, expected="4 rows")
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
        expected="Spółka A, 259400BBBBBBBBBBBB02, unknown",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
