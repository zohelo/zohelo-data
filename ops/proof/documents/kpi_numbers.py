"""Scenario check of DOCS-012: a change of a KPI shows its numbers before and after.

Written by the architect before the code. Settled here for the coder:

- ops/checks/kpi_numbers.py has `pull_request() -> str | None`, the step checks.kpi_numbers of ops/checks/steps.yaml
  with "when: a pull request". The text stands in the summary of the check; None when the pull request changes no KPI.
- "Before" is the commit where the branch left origin/<BASE_REF>: `git worktree add --detach` into a temporary folder,
  taken away at the end. "After" is ROOT, the folder of this repository, read at every call.
- A KPI is changed when its rows in warehouse/seed_rows/kpi or warehouse/seed_rows/kpi_measure differ (any .csv of the
  folder, by the column kpi_key), or its file warehouse/semantic_models/kpi/<kpi>.yml. When warehouse/kpi.py, a file of
  warehouse/kpi_rules, warehouse/seed_rows/unit, warehouse/seed_rows/unit_map or
  warehouse/models/gold/bridge_kpi_measure.sql differs, every KPI with a stored sample counts as changed.
- The values come from ops/proof/kpi_sample.py: has_sample(kpi), values(store, kpi, folder), SAMPLES. The store
  (ops.proof.store.Store) starts once, and only when a changed KPI has a sample.
- The text has a part for every changed KPI, by name. Without a sample one line:
      births: no sample: numbers not compared
  With one, a line, an empty line and a table with the newest 10 values of both together, the newest first. A value is
  the same one when period, area, source and members are equal; one that is not there is "none":
      unemployment_rate: 2 changed

      | Period | Area | Source | Members | Before | After |
      |---|---|---|---|---|---|
      | 2025-01-01 | PL | ilostat | {} | 3.0 | none |
  "2 changed" counts all values, also those that are not among the 10.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.documents_kpi_numbers import BEFORE, KPI, ROWS, SEEN, real, replaced, short, small, summary

PROVES = ["ops/checks/kpi_numbers.py", "ops/checks/steps.yaml"]


def main() -> int:
    """All scenarios of DOCS-012."""
    cases = Cases()
    first = "S-DOCS-012-1"
    cases.same(first, "10 values, 2 changed", found=real, expected=['table with 10 rows, "2 changed"', True, True])
    measure = replaced("warehouse/seed_rows/kpi_measure/gus.csv", "gus:A", "gus:C")
    cases.same(
        first,
        "a new value, a lost one and an old one that changed",
        found=lambda: "\n".join((summary(small, measure, ROWS) or "").strip().splitlines()[:7]),
        expected=SEEN,
    )
    cases.same(
        first, "more than 10", found=lambda: short(summary(small, measure, ROWS))[:18], expected="table with 10 rows"
    )
    for words, change in {
        "the KPI itself": replaced("warehouse/seed_rows/kpi/_shared.csv", f"{KPI},pct", f"{KPI},pct_gdp"),
        "its description": replaced(f"warehouse/semantic_models/kpi/{KPI}.yml", "[]", "[a]"),
        "the rules of all": replaced("warehouse/kpi_rules/order.yaml", "{}", "{births: [gus]}"),
    }.items():
        same = {"before": BEFORE, "after": BEFORE}
        cases.same(
            first,
            f"changed: {words}",
            found=lambda change=change, same=same: short(summary(small, change, same)),
            expected='table with 10 rows, "0 changed"',
        )

    replaced("warehouse/models/gold/other.sql", "1", "2")
    replaced("warehouse/seed_rows/kpi_measure/gus.csv", "gus:B", "gus:D")
    replaced("warehouse/seed_rows/kpi_measure/gus.csv", "gus:", "gus:x")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
