"""Scenario check of FACTS-029: old tables are removed, companies.

Written by the architect before the change. The .sql files are removed by script. In the description files the entries
of the removed models go with their columns and tests; the entries of all other models stay as they are.

The two checks in warehouse/tests that read old tables are written again before this issue (QUAL-009).

Not part of this issue: `gold:` and `size_guard` in ingestion/sources, the lists in ops/gold_shape.yaml (a name that no
program builds any more has no effect there), KPIs that share a name with an old table, comments in programs, and the
stored tables, which the weekly step for unused tables lists.
"""

from __future__ import annotations

from ops.proof.removed import Removal, prove

PROVES = [
    "warehouse/models/gold/_xbrl_filings.yml",
    "warehouse/models/gold/_ms_krs.yml",
    "warehouse/models/gold/_knf_entities.yml",
    "warehouse/models/gold/_companies_house.yml",
    "warehouse/models/gold/esef_filing.sql",
    "warehouse/models/gold/esef_financial_fact.sql",
    "warehouse/models/gold/esef_issuer.sql",
    "warehouse/models/gold/krs_entity.sql",
    "warehouse/models/gold/knf_supervised_entity.sql",
    "warehouse/models/gold/company_uk_poland_origin.sql",
]
REMOVAL = Removal(
    models=[
        "esef_filing",
        "esef_financial_fact",
        "esef_issuer",
        "krs_entity",
        "knf_supervised_entity",
        "company_uk_poland_origin",
    ],
    stays={
        "poc_build_xbrl_filings": 2,
        "poc_build_ms_krs": 5,
        "poc_build_knf_entities": 8,
        "poc_build_companies_house": 4,
    },
    new=["fact_regulatory_filing", "fact_regulatory_filing_item", "dim_organisation"],
)


def main() -> int:
    """The three scenarios of FACTS-029."""
    return prove(
        "FACTS-029",
        REMOVAL,
        matches="0 matches",
        clean="0 errors, 0 warnings on missing models",
        unchanged="0 differences",
    )


if __name__ == "__main__":
    raise SystemExit(main())
