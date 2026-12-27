"""Scenario check of FACTS-028: old tables are removed, notices and filings.

Written by the architect before the change. The .sql files are removed by script. In the description files the entries
of the removed models go with their columns and tests; the entries of all other models stay as they are.

Not part of this issue: `gold:` and `size_guard` in ingestion/sources, the lists in ops/gold_shape.yaml (a name that no
program builds any more has no effect there), KPIs that share a name with an old table, comments in programs, and the
stored tables, which the weekly step for unused tables lists.
"""

from __future__ import annotations

from ops.proof.removed import Removal, prove

PROVES = [
    "warehouse/models/gold/_ted_notices.yml",
    "warehouse/models/gold/_uzp_bzp.yml",
    "warehouse/models/gold/_gpw_ebi.yml",
    "warehouse/models/gold/_knf_espi.yml",
    "warehouse/models/gold/ted_notice.sql",
    "warehouse/models/gold/uzp_bzp_notice.sql",
    "warehouse/models/gold/filing_gpw_ebi.sql",
    "warehouse/models/gold/filing_knf_espi.sql",
]
REMOVAL = Removal(
    models=["ted_notice", "uzp_bzp_notice", "filing_gpw_ebi", "filing_knf_espi"],
    stays={"poc_build_ted_notices": 4, "poc_build_uzp_bzp": 4, "poc_build_gpw_ebi": 3, "poc_build_knf_espi": 3},
    new=["fact_procurement_notice", "fact_regulatory_filing"],
)


def main() -> int:
    """The three scenarios of FACTS-028."""
    return prove(
        "FACTS-028",
        REMOVAL,
        matches="0 matches",
        clean="0 errors, 0 warnings on missing models",
        unchanged="0 differences",
    )


if __name__ == "__main__":
    raise SystemExit(main())
