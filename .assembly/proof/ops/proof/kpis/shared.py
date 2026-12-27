"""Scenario check of KPI-001: KPIs no longer import the publishing program.

Written by the architect before the code. warehouse/kpi_rules/shared.py gives BUILD_WAIT_SECONDS and read_tables, the two
names that warehouse/kpi.py took from warehouse.publish. They are not written a second time: shared.py takes them from
warehouse.publish_parts.tables_v1, where PUBL-001 put them. warehouse/kpi.py reads its tables with them and names
warehouse.publish in no import line, also not inside a function. Nothing else changes.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in
from ops.proof.tables import kpi_values, one_kpi, tables

PROVES = ["warehouse/kpi.py", "warehouse/kpi_rules/shared.py", "warehouse/kpi_rules/__init__.py"]
ROOT = Path(__file__).resolve().parents[3]
KPI = "unemployment_rate"
MOVED = "warehouse.publish_parts.tables_v1"
VALUES = [('{"sex":"F"}', "2026", 4.5), ("{}", "2024", 5.0), ("{}", "2025", 5.1), ("{}", "2026", 5.2)]


def imported(path: str) -> list[str]:
    """Every name that the import lines of the file name, also those inside functions."""
    found = []
    for node in ast.walk(ast.parse((ROOT / path).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found += [name.name for name in node.names]
        elif isinstance(node, ast.ImportFrom):
            found += [f"{node.module}.{name.name}" for name in node.names]
    return found


def matches() -> str:
    """How often warehouse/kpi.py imports from publishing."""
    names = imported("warehouse/kpi.py")
    return f"{sum(name.startswith('warehouse.publish') for name in names)} matches"


def moved() -> Any:
    """Where PUBL-001 puts the two names; as long as the file is missing, the names of today stand in for it."""
    if (ROOT / f"{MOVED.replace('.', '/')}.py").exists():
        return stand_in(MOVED)
    publish = importlib.import_module("warehouse.publish")
    return stand_in(MOVED, read_tables=publish.read_tables, BUILD_WAIT_SECONDS=publish.BUILD_WAIT_SECONDS)


def calculated() -> tuple[str, bool]:
    """The values of the sample KPI against those of before, and whether the tables were read by the shared helper."""
    with moved(), tables(one_kpi()) as catalog:
        shared = importlib.import_module("warehouse.kpi_rules.shared")
        kpi = importlib.import_module("warehouse.kpi")
        with (
            mock.patch.object(shared, "read_tables", side_effect=shared.read_tables) as asked,
            mock.patch.object(kpi, "read_tables", asked, create=True),
        ):
            read = kpi.read(catalog, "gold", {KPI}, waits=())
        found = kpi_values(kpi.rows(read["inputs"], {KPI})[KPI])
    return f"{len(set(found) ^ set(VALUES))} differences", asked.call_count == 2


def missing() -> tuple[Any, int]:
    """A table that is not there is waited for as before."""
    held = one_kpi()
    del held["gold.dim_series"]
    with moved(), tables(held) as catalog, mock.patch("time.sleep") as slept:
        importlib.import_module("warehouse.kpi_rules.shared")
        read = importlib.import_module("warehouse.kpi").read(catalog, "gold", {KPI})
    return read["lost"], slept.call_count


def main() -> int:
    """All scenarios of KPI-001."""
    cases = Cases()
    cases.same("S-KPI-001-1", "import lines", found=matches, expected="0 matches")
    cases.same(
        "S-KPI-001-1",
        "the helper is taken from where it stands now, and not written again",
        found=lambda: [name for name in imported("warehouse/kpi_rules/shared.py") if name.startswith("warehouse.")],
        expected=[f"{MOVED}.BUILD_WAIT_SECONDS", f"{MOVED}.read_tables"],
    )
    cases.same("S-KPI-001-2", "sample KPIs", found=calculated, expected=("0 differences", True))
    cases.same("S-KPI-001-2", "a table that is not there", found=missing, expected=(["gold.dim_series"], 7))
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
