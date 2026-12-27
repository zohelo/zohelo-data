"""Scenario check of KPI-005, the names: every KPI has a plain name in both languages.

Written by the architect before the code. The names of warehouse/kpi_rules/names.py are agreed in
.assembly/agreed/warehouse/kpi_rules/names.py. What the coder also has to know: a name is only a code when it has a "_",
or when it is one word with a digit, or one word without a small letter ("UNE_RT_M", "tps00001", "HICP"). The rows are those of every
.csv of warehouse/seed_rows/kpi/ below root; the texts come in the order of the files, English before Polish.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from ops.proof.cases import Cases
from ops.proof.lists import kpi, lists

PROVES = ["warehouse/kpi_rules/names.py"]
ROOT = Path(__file__).resolve().parents[3]


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.kpi_rules.names")


def main() -> int:
    """The scenario of KPI-005 about names."""
    cases = Cases()
    cases.same(
        "S-KPI-005-1",
        "UNE_RT_M",
        found=lambda: "accepted" if module().plain("UNE_RT_M") else "refused",
        expected="refused",
    )
    cases.same(
        "S-KPI-005-1",
        "other codes",
        found=lambda: [name for name in ("tps00001", "HICP", "P2425", "une_rt m", "", " ") if module().plain(name)],
        expected=[],
    )
    good = [
        "Population",
        "Ludność",
        "GDP per capita",
        "PISA mean score, reading",
        "Świadczenia 500+",
        "Płaca PIT-37 brutto",
    ]
    cases.same(
        "S-KPI-005-1",
        "names in plain words",
        found=lambda: [name for name in good if module().plain(name)],
        expected=good,
    )
    cases.same(
        "S-KPI-005-1",
        "the check of a pull request",
        found=lambda: module().check_pull_request(
            lists(
                {
                    "kpi": [
                        kpi("a", name_en="UNE_RT_M"),
                        kpi("b", name_pl=""),
                        kpi("c"),
                        kpi("d", name_en=" ", name_pl="X1"),
                    ]
                }
            )
        ),
        expected=[
            "a: the name UNE_RT_M is only a code",
            "b: no name in Polish",
            "d: no name in English",
            "d: the name X1 is only a code",
        ],
    )
    cases.same("S-KPI-005-1", "the KPIs of today", found=lambda: module().check_pull_request(ROOT), expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
