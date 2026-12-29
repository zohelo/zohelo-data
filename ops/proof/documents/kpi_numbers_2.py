"""Scenario check of DOCS-020: a change of a KPI shows its numbers before and after.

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

from collections.abc import Callable
from pathlib import Path

import yaml

from ops.proof import kpi_sample
from ops.proof.cases import Cases
from ops.proof.worlds.documents_kpi_numbers import KPI, ROOT, ROWS, replaced, small, summary

PROVES = ["ops/checks/kpi_numbers.py", "ops/checks/steps.yaml"]


def main() -> int:
    """All scenarios of DOCS-020."""
    cases = Cases()
    first = "S-DOCS-020-1"
    second = "S-DOCS-020-2"
    third = "S-DOCS-020-3"
    replaced("warehouse/seed_rows/kpi_measure/gus.csv", "gus:A", "gus:C")

    def tables(change: Callable[[Path], None]) -> str:
        text = summary(small, change, ROWS)
        return f"{(text or '').count('| Period |')} tables" + (f" but {text!r}" if text is not None else "")

    cases.same(
        second, "docs only", found=lambda: tables(replaced("docs/model.md", "Model", "Gold")), expected="0 tables"
    )
    another = replaced("warehouse/models/gold/other.sql", "1", "2")
    cases.same(second, "a table of another kind", found=lambda: tables(another), expected="0 tables")
    births = replaced("warehouse/seed_rows/kpi_measure/gus.csv", "gus:B", "gus:D")
    cases.same(
        third,
        "no sample",
        found=lambda: '"' + (summary(small, births, ROWS) or "").strip().removeprefix("births: ") + '"',
        expected='"no sample: numbers not compared"',
    )
    both = replaced("warehouse/seed_rows/kpi_measure/gus.csv", "gus:", "gus:x")
    cases.same(
        third,
        "one with and one without",
        found=lambda: [line for line in (summary(small, both, ROWS) or "").splitlines() if ": " in line],
        expected=["births: no sample: numbers not compared", f"{KPI}: 3 changed"],
    )
    cases.same(first, "the sample is stored", found=lambda: kpi_sample.has_sample(KPI), expected=True)
    cases.same(
        first,
        "started in the check of a pull request",
        found=lambda: yaml.safe_load((ROOT / "ops/checks/steps.yaml").read_text())["checks.kpi_numbers"],
        expected={"run": "ops.checks.kpi_numbers:pull_request", "when": "a pull request"},
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
