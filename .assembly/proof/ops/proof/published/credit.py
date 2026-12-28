"""Scenario check of PUBL-004: every published KPI carries its credit.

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
from ops.proof.publishing import rules
from ops.proof.worlds.published_credit import KPI, converted, credit_line, decimals, head, pipeline, refuses, series

PROVES = ["warehouse/publish_parts/kpi_v3.py", "warehouse/publish_parts/steps.yaml"]


def main() -> int:
    """All cases."""
    cases = Cases()
    one = "S-PUBL-004-1"
    six = "S-PUBL-004-6"
    with rules():
        cases.same(one, KPI, found=credit_line, expected="credit_pl, credit_en, terms, page")
        cases.same(
            one,
            "the head of the file",
            found=head,
            expected="3, unemployment_rate, ['pct_labour_force'], wrong: [], "
            "sources: [('eurostat', 'UNE_RT_A'), ('eurostat', 'UNE_RT_Q')]",
        )
        cases.same(
            one,
            "the series",
            found=series,
            expected=[
                ["UNE_RT_A", "PL", "A", {}, ["2025", "2026"], [5.0, 5.1], {"2026": "provisional"}],
                ["UNE_RT_A", "PL", "A", {"sex": "F"}, ["2025"], [4.95], {}],
                ["UNE_RT_A", "TR", "A", {}, ["2025"], [8.7], {}],
                ["UNE_RT_A", "US", "A", {}, ["2025"], [4.2], {}],
                ["UNE_RT_Q", "PL", "Q", {}, ["2026-Q3"], [5.2], {}],
            ],
        )
        cases.same(
            one,
            "another unit",
            found=converted,
            expected="Source: eurostat, downloaded 2026-12-23, converted",
        )
        for path in (("sources", 0, "credit_pl"), ("sources", 0, "terms"), ("series", 0, "commercial"), ("decimals",)):
            cases.same(one, f"a file without {path[-1]}", found=lambda path=path: refuses(*path), expected="refused")
    try:
        pipeline()
    except (Exception, SystemExit) as fault:
        dict.fromkeys(("set", "list", "files", "taken", "text"), f"{type(fault).__name__}: {fault}"[:300])
    with rules():
        cases.same(six, "5.0, 5.1, 4.95", found=lambda: decimals(5.0, 5.1, 4.95), expected='"decimals": 2')
        cases.same(six, "whole numbers", found=lambda: decimals(5.0, 38000000.0), expected='"decimals": 0')
        cases.same(six, "a very small number", found=lambda: decimals(0.00001), expected='"decimals": 5')
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
