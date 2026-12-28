"""Scenario check of QUAL-025: two checks read the new tables of companies.

Written by the architect before the code. Both files keep their names, the columns of their answer and their question;
only the tables of Gold change. What the coder also has to know:

warehouse/tests/esef_issuer_period_values_differ.sql, severity warn as today
    reads   fact_regulatory_filing (filing_key 'xbrl_filings:<fxo_id>', channel 'ESEF', lei, period_end) and
            fact_regulatory_filing_item (filing_key, concept, period_start, period_end, unit_code, value, value_order,
            values_differ), both with ref(). The old table esef_financial_fact left rows out that the new one keeps.
            The check leaves them out itself:
              - a value whose period_end is not the period_end of its filing (the year before, for comparison);
              - a value reported with two numbers in one filing (values_differ);
              - every value of a filing, concept and unit for which several periods with another period_start end on the
                period_end of the filing; a value with values_differ counts here too.
            fxo_ids are the numbers of the filings without 'xbrl_filings:', in the order of the alphabet.
warehouse/tests/companies_house_poland_origin_complete.sql
            Only the last of the four checks changes: "gold rows = silver rows" counts the rows of dim_organisation with
            is_current whose register_numbers holds a British number, '%|GB-COH:%' (a text such as
            '|GB-COH:01234567|KNF:ae1|', empty for most; a company with an LEI has another organisation_key).

The check runs the two files with DuckDB, with small tables in the place of ref() and source().
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pyarrow as pa

from ops.proof.cases import Cases
from ops.proof.worlds.quality_company_checks import (
    ESEF,
    FACT,
    HOUSE,
    ITEM,
    LAST_YEAR,
    OLD_ESEF,
    OLD_HOUSE,
    STATED,
    companies,
    file,
    reports,
    run,
    value,
)

PROVES = ["warehouse/tests/esef_issuer_period_values_differ.sql"]


FACT |= {"period_end": pa.date32(), "unit_code": pa.string(), "value": pa.float64()}
ITEM |= {"value_order": pa.int32(), "values_differ": pa.bool_(), "values_reported": pa.int64()}


STATED += [value("A-en", "A", 5, concept="ifrs-full:ProfitLoss"), value("A-pl", "A", 5, unit_code="iso4217:EUR")]
STATED += [value("C-en", "C", 1, **LAST_YEAR), value("C-pl", "C", 2, **LAST_YEAR)]
STATED += [value("D-en", "D", 1, 2), value("D-pl", "D", 3)]
STATED += [value("E-en", "E", 1), value("E-en", "E", 4, period_start=date(2024, 7, 1)), value("E-pl", "E", 2)]
STATED += [value("F-en", "F", 1), value("F-en", "F", 4, 5, period_start=date(2024, 7, 1)), value("F-pl", "F", 2)]
STATED += [value("G-1", "G", 1), value("G-2", "G", 2), value("G-3", "G", 3)]


def main() -> int:
    """All scenarios of QUAL-025."""
    cases = Cases()
    all_three = ["1", "2", "3"]
    samples = {
        "all there": companies(all_three, all_three),
        "one missing in Gold": companies(["1", "3"], all_three),
        "one twice in Gold": companies([*all_three, "2"], all_three),
        "one missing in Silver": companies(["1", "2"], ["1", "2"]),
        "another file and a number twice": companies(["1", "8", "8"], ["1", "8", "8"]),
    }

    def new(sql: str, lake: dict[str, pa.Table], *old: str) -> list[dict[str, Any]]:
        return run(sql, {name: held for name, held in lake.items() if name not in old})[0]

    def both() -> str:
        esef, house = file(ESEF), file(HOUSE)
        lake = reports(STATED)
        wrong = new(esef, lake, "esef_financial_fact") != run(OLD_ESEF, lake)[0]
        for held in samples.values():
            wrong += new(house, held, "company_uk_poland_origin") != run(OLD_HOUSE, held)[0]
        return f"{int(wrong)} differences"

    cases.same("S-QUAL-025-1", "2 checks", found=both, expected="0 differences")
    cases.same(
        "S-QUAL-025-1",
        "reports: the issuers A and G, with their filings",
        found=lambda: [
            (row["lei"], row["filings"], row["values_distinct"], row["value_min"], row["value_max"], row["fxo_ids"])
            for row in new(file(ESEF), reports(STATED), "esef_financial_fact")
        ],
        expected=[("A", 2, 2, 100.0, 110.0, "A-en,A-pl"), ("G", 3, 3, 1.0, 3.0, "G-1,G-2,G-3")],
    )

    def two_values() -> str:
        found = new(file(ESEF), reports(STATED[:4]), "esef_financial_fact")
        right = [(row["lei"], row["period_end"].year) for row in found] == [("A", 2024)]
        return f"{len(found)} row" if right else str(found)

    cases.same("S-QUAL-025-2", "2 values, 2024", found=two_values, expected="1 row")
    cases.same(
        "S-QUAL-025-2",
        "it only warns, as today",
        found=lambda: (two_values(), run(file(ESEF), {k: v for k, v in reports(STATED).items() if "esef" not in k})[1]),
        expected=("1 row", {"severity": "warn"}),
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
