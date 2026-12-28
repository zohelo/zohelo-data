"""Scenario check of PUBL-023: every published KPI carries its credit.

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

from typing import Any

from ops.proof.cases import Cases
from ops.proof.parts import step
from ops.proof.publishing import rules
from ops.proof.worlds.published_credit import STEPS, missing_table, moved_table, order, pipeline

PROVES = ["warehouse/publish_parts/kpi_v3.py", "warehouse/publish_parts/steps.yaml"]


def main() -> int:
    """All cases."""
    cases = Cases()
    two = "S-PUBL-023-2"
    four = "S-PUBL-023-4"
    five = "S-PUBL-023-5"
    try:
        found: dict[str, Any] = pipeline()
    except (Exception, SystemExit) as fault:
        found = dict.fromkeys(("set", "list", "files", "taken", "text"), f"{type(fault).__name__}: {fault}"[:300])
    cases.same(two, "in the run", found=found["text"], expected="inflation: left out: terms link")
    cases.same(four, "1 run", found=found["set"], expected="found in the set")
    cases.same(four, "the published KPI alone", found=found["files"], expected="kpi/unemployment_rate.json")
    cases.same(
        four, "the day of the last check", found=found["taken"], expected="Source: eurostat, downloaded 2026-12-27"
    )
    cases.same(four, "a table is missing", found=missing_table, expected="broke off, 1, old set")
    cases.same(four, "the table coverage in another group", found=moved_table, expected="found in meta")
    cases.same(five, "gold.publish", found=found["list"], expected="named in v3/set.json")
    with rules():
        cases.same(
            five,
            "the line of the step",
            found=lambda: step(STEPS, "publish.kpi_v3"),
            expected="warehouse.publish_parts.kpi_v3:main, after: gold.publish",
        )
    cases.same(five, "its place", found=order, expected="before set.py")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
