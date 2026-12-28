"""Scenario check of FACTS-057: the notices of the Polish bulletin (BZP) and of TED are one table.

Written by the architect before the code. It fills the tables the model reads in the temporary store, builds
gold.fact_procurement_notice with dbt and reads it. The model reads

    silver.uzp_bzp_notices, silver.ted_notices
    gold_stage.map_geography        ref('poc_map_geography'), the area of a code, by source_system and source_code
    gold.dim_organisation           (names in .assembly/agreed/), its rows with is_current

Columns, one row per notice
    notice_key          'uzp_bzp:<notice_number>' or 'ted_notices:<publication_number>'
    notice_number       notice_number or publication_number
    source_system       'uzp_bzp' or 'ted_notices'; also source_sk, source_version, raw_sha256
    date_key            publication_date
    notice_type         as published
    title               BZP: order_object; TED: empty (not in the clean table)
    geography_key, geography_sk   the area of the buyer, by the rules of the models gold/uzp_bzp_notice.sql and
                        gold/ted_notice.sql. TED can name several buyers: one area is taken, several become 'PL', none
                        is '_Z'; codes of other countries and PLZ do not count. BZP: '_Z' without a province. A code
                        that maps to nothing is '_X'
    cpv_codes           list as in the clean table
    value, currency     BZP: contract_value and its currency, else estimated_value and its currency; TED: the estimated
                        value and its currency. Never converted, empty when not published
    value_kind          'contract' or 'estimated', empty without a value
    buyer_name          BZP: organization_name, always; TED: empty, because the names of its buyers are not loaded
    organisation_sk     BZP: the current organisation whose nip (10 digits) or regon (9 or 14 digits) equals the digits
                        of organization_national_id, when exactly one fits. Else, and for TED, the unknown one,
                        poc_sk('organisation', ["'_U'"]). A name is never compared
    other_notice_keys   list of the notice_key of the same tender in the other source, sorted, an empty list without
                        one. The two belong together only when the printed text of the BZP notice (order_object) names
                        the publication number of the TED notice (1 to 8 digits, '-', 4 digits, not part of a longer
                        number) and TED has it. Both rows get the mark and both stay

A total over several currencies has no meaning. The properties file says so with `meta: {total_within: [currency]}`: a
reader that adds up `value` refuses when the rows hold more than one of what is named there. The check adds up by that
rule. `meta` also has table_type fact, fact_type transaction and grain [notice_key]; the file tests that it is unique.

Limits of rows (`rows_at_most` in the same file, read by warehouse/declared.py): 700,000.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.worlds.facts_procurement import Notices

PROVES = [
    "warehouse/models/gold/events/fact_procurement_notice.sql",
    "warehouse/models/gold/events/_fact_procurement_notice.yml",
]


def main() -> int:
    """All scenarios of FACTS-057."""
    cases = Cases()
    two = "S-FACTS-057-2"
    three = "S-FACTS-057-3"
    with Store() as store:
        notices = Notices(store)
        notices.build()
    first, second, tender = "uzp_bzp:2026/BZP 1/01", "uzp_bzp:2026/BZP 2/01", "ted_notices:5001-2026"
    cases.same(
        two, "one tender in both places", found=lambda: notices.together(tender, second), expected="2 rows, marked"
    )
    cases.same(
        two,
        "a longer number, a number TED does not have, and a TED notice nobody names",
        found=lambda: [
            notices.found[name]["other_notice_keys"]
            for name in ("uzp_bzp:2026/BZP 3/01", "uzp_bzp:2026/BZP 4/01", "ted_notices:5002-2026", first)
        ],
        expected=[[], [], [], []],
    )
    cases.same(
        three, "a total over EUR and PLN", found=lambda: notices.total("EUR", "PLN"), expected="refused: 2 currencies"
    )
    cases.same(three, "a total in one currency", found=lambda: notices.total("EUR"), expected="1200")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
