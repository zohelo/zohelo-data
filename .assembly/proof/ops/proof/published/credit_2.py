"""Scenario check of PUBL-022: every published KPI carries its credit.

Written by the architect before the code, with the names of .assembly/agreed/warehouse/publish_parts/kpi_v3.py: copy
that file as it stands and fill in its functions. What is settled here:

- warehouse/publish_parts/steps.yaml gets, before the line of set.py,
      publish.kpi_v3: {run: "warehouse.publish_parts.kpi_v3:main", after: gold.publish}
- content() takes the credit from ops.access.credit.credit(source, taken, changed, dataset), where changed is
  "converted" when a value was changed into another unit ("unit" is not "unit_published") and else ""; "terms" is the
  "url" of ops.access.terms_for.terms_for(source, dataset, area) and "commercial" of a series is its "commercial" for
  the area of the series; "page" is the column url of the list source. Names, definitions and the unit come from the
  list kpi.
- Rows without a value do not count. When every source is without settled terms, NotPublished says "terms". When one
  source with settled terms has no credit line in both languages, no terms link or no page, the KPI is not published.
- "decimals" is the answer of warehouse.kpi_rules.decimals.decimals(values, unit, False), which gets the numbers
  as short texts: "5", "5.1", "4.95".
- sources stand in the order of source and dataset, series in the order of source, dataset, measure and area, those for
  all before the breakdowns; periods from old to new. The frequencies are those of the values: A "2026", Q "2026-Q3",
  M "2026-11", D "2026-11-05".
- main() reads the rows with warehouse/kpi.py and the days of the last check from the table coverage (checked_at), whose
  group it asks from warehouse/build_parts/table_group.py, group("coverage"). It writes with set.part("kpi") and checks
  every file against warehouse/published/schemas/v3/kpi.schema.json before. When a table is missing it breaks off inside
  its part, so that no new list of the set is written.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.publishing import rules, value
from ops.proof.worlds.published_credit import (
    BANK,
    KPI,
    VALUES,
    YEAR,
    by_dataset,
    commercial,
    left_out,
    no_page,
    only_bank,
    pipeline,
    without,
)

PROVES = ["warehouse/publish_parts/kpi_v3.py", "warehouse/publish_parts/steps.yaml"]


def main() -> int:
    """All cases."""
    cases = Cases()
    two = "S-PUBL-022-2"
    three = "S-PUBL-022-3"
    cases.same(two, "no link", found=lambda: left_out(terms=without("url")), expected="left out: terms link")
    cases.same(two, "no page of the publisher", found=no_page, expected="left out: publisher page")
    cases.same(
        two,
        "no Polish credit",
        found=lambda: left_out(credit=lambda *_, **__: {"pl": "", "en": "Source: x"}),
        expected="left out: credit line",
    )
    cases.same(
        two, "terms not settled", found=lambda: left_out(terms=lambda *_, **__: None), expected="left out: terms"
    )
    cases.same(
        two,
        "no value",
        found=lambda: left_out(values=[value("gini", YEAR, "PL", "2025", 1)]),
        expected="left out: values",
    )
    cases.same(
        two,
        "one of two sources without settled terms",
        found=lambda: left_out(terms=only_bank, values=[*VALUES, value(KPI, BANK, "PL", "2025", 3.1)]),
        expected="published: [('world_bank_wdi', 'SL.UEM.TOTL.ZS')]",
    )
    with rules():
        cases.same(three, "TR in Eurostat", found=lambda: commercial("TR"), expected='"commercial": false')
        cases.same(three, "US in Eurostat", found=lambda: commercial("US"), expected='"commercial": false')
        cases.same(three, "PL in Eurostat", found=lambda: commercial("PL"), expected='"commercial": true')
    cases.same(three, "terms of one dataset", found=by_dataset, expected="UNE_RT_Q PL")
    try:
        pipeline()
    except (Exception, SystemExit) as fault:
        dict.fromkeys(("set", "list", "files", "taken", "text"), f"{type(fault).__name__}: {fault}"[:300])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
