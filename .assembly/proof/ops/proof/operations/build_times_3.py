"""Scenario check of OPER-054: builds keep their time.

Written by the architect before the code. What is settled:

warehouse/build_parts/times.py
    STATE = "_control/state/build_times.json"
    def keep(tables: dict[str, float], seconds: float, full: bool) -> dict[str, Any]
        tables: "silver.x" to the seconds dbt needed for it ("execution_time", all tries together); seconds: the whole
        build. Answers {"minutes": 25, "tables": 40, "slowest": "silver.x 4.1 min"}, shows it as the notice
        "warehouse build times" and keeps it in STATE with "each": table to minutes. "each" keeps the last time of the
        tables that this build did not touch, so every table has one to compare with.
        A build of what changed may take 60 minutes, a full one 180. Above that a warning "11 minutes over 60" names
        the 5 slowest tables. For each of the 5 slowest that took at least 1 minute more or less than the time before,
        the notice "build times against the build before" holds "silver.x +4.9 min". A storage that does not answer
        gives a warning and changes nothing else.

warehouse/build.py calls it once at the end of every build that ran dbt, also of one that failed. Full is what
ingestion.common.catalog_budget.full_build says about the step silver_gold.build, its selectors and the number of
models of the plan. Tests of dbt are no tables, their time belongs to the build only; skipped tables do not count.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
import re
from typing import Any

from ops.proof.cases import Cases
from ops.proof.memory import Memory

PROVES = ["warehouse/build.py", "warehouse/build_parts/times.py"]


def keep(store: Memory, tables: dict[str, float], minutes: float, full: bool = False) -> tuple[dict[str, Any], str]:
    """What the function answers and what it printed."""
    printed = io.StringIO()
    with redirect_stdout(printed):
        found = importlib.import_module("warehouse.build_parts.times").keep(tables, minutes * 60, full)
    return found, printed.getvalue()


def compared(second: dict[str, float], *between: dict[str, float]) -> str:
    """What is shown after a second build; silver.x took 4.1 minutes in the first."""
    with Memory() as store:
        for tables in ({"silver.x": 246.0, "gold.c": 120.0}, *between):
            keep(store, tables, 10)
        printed = keep(store, second, 10)[1]
    return ", ".join(re.findall(r"[\w.]+ [+-]\d+\.\d min", printed)) or "nothing"


def main() -> int:
    """All scenarios of OPER-054."""
    cases = Cases()
    cases.same(
        "S-OPER-054-3",
        "silver.x 4.1 then 9.0 min",
        found=lambda: compared({"silver.x": 540.0, "gold.c": 130.0, "gold.new": 600.0}),
        expected="silver.x +4.9 min",
    )
    cases.same(
        "S-OPER-054-3",
        "a build without silver.x between them; it is faster now",
        found=lambda: compared({"silver.x": 60.0}, {"gold.c": 120.0}),
        expected="silver.x -3.1 min",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
