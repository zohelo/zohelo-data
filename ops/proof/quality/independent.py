"""Scenario check of QUAL-002: one failure does not stop the others.

Written by the architect before the code. warehouse/quality/independent.py holds

    FILE = "_control/state/build.json"      a JSON list of the entries of states(), in the lakehouse bucket

    outcome(result: dict[str, str]) -> str
        result: table to "built", "failed" or "skipped", as the place "end" of the build gets it. Answers
        "built: C; kept: A, B", the names in the order of the alphabet; "nothing" stands for no names.
    states(result, late, refused, measures, before, today) -> list[dict[str, str]]
        late: warehouse.build_parts.late_tables.read(): table to {"reason": "own error" or "waits for A", "since"}.
        refused: as refused() answers. measures: the rows of the list kpi_measure (warehouse/seed_rows.py).
        before: the entries kept last time. Each entry is
        {"source", "table", "state", "reason", "last_good"}, in the order of the names of the tables:
          a built table       source "warehouse", "good", "", today
          a table not built   source "warehouse", "late", "its own error" or "waits for A", and last_good of its entry
                              in before ("" when there is none). A failed table that late does not name has its own
                              error, a skipped one "waits for a failed table".
          a table that is not in result   its entry of before stays as it is
          a refused block     its source, table "gus_bdl:P2425", "late", the reason it was refused for, ""
          a KPI that reads it the same source, table "kpi:population_density", "late", "waits for gus_bdl:P2425", "".
                              A KPI reads a block when a measure_key_pattern of its source begins with "gus_bdl:P2425:".
                              Entries of blocks and KPIs are made anew each time, they are never taken from before.
    refused() -> list[dict[str, str]]
        {"source", "block", "reason"} of every row of the table gold.observations_rejected (source_system, block,
        error) through ingestion.common.r2.catalog(). A row whose error begins with "excluded: " is no failure and is
        left out; a table that does not exist gives an empty list.
    ended(result: dict[str, str]) -> None
        The function for the place "end": prints outcome(result), then reads FILE, puts it all together and writes FILE.
        Files are read and written with r2.storage_client() (from ingestion.common import r2).

warehouse/quality/steps.yaml: quality.independent: {run: "warehouse.quality.independent:ended", at: end}
"""

from __future__ import annotations

import importlib

from ops.proof.cases import Cases
from ops.proof.step_line import step_line

PROVES = ["warehouse/quality/independent.py", "warehouse/quality/steps.yaml"]
RESULT = {"C": "built", "B": "skipped", "A": "failed"}


def main() -> int:
    """All scenarios of QUAL-002."""
    cases = Cases()
    module = "warehouse.quality.independent"
    cases.same(
        "S-QUAL-002-1",
        "A fails",
        found=lambda: importlib.import_module(module).outcome(RESULT),
        expected="built: C; kept: A, B",
    )
    cases.same(
        "S-QUAL-002-1",
        "nothing fails",
        found=lambda: importlib.import_module(module).outcome({"B": "built", "A": "built"}),
        expected="built: A, B; kept: nothing",
    )
    cases.same(
        "S-QUAL-002-1",
        "it runs at the end of the build",
        found=lambda: step_line("warehouse/quality/steps.yaml", "quality.independent"),
        expected="warehouse.quality.independent:ended, at: end",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
