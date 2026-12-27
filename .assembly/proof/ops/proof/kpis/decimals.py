"""Scenario check of KPI-005, the decimals: a KPI has the number of decimals of its publisher.

Written by the architect before the code. The names of warehouse/kpi_rules/decimals.py are agreed in
.assembly/agreed/warehouse/kpi_rules/decimals.py. What the coder also has to know: values are texts as the publisher
wrote
them, with "." or "," before the decimals; a zero at the end counts ("5.10" has 2); an empty text and one that is no
number
(":", "-") are left out; without any number the answer is 0. of_unit() reads every .csv of
warehouse/seed_rows/unit_decimals/ and raises LookupError("no decimals for the unit <unit>") for a unit without a row.
"""

from __future__ import annotations

import importlib
from typing import Any

from ops.proof.cases import Cases

PROVES = ["warehouse/kpi_rules/decimals.py"]


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.kpi_rules.decimals")


def said(number: int) -> str:
    """The number in words."""
    return f"{number} decimal{'' if number == 1 else 's'}"


def unknown() -> str:
    """The answer for a unit that the list does not have."""
    try:
        return said(module().of_unit("no_such"))
    except LookupError as error:
        return str(error).strip("'\"")


def main() -> int:
    """The scenarios of KPI-005 about decimals."""
    cases = Cases()
    cases.same(
        "S-KPI-005-2",
        "5.0, 5.1, 4.95",
        found=lambda: said(module().decimals(["5.0", "5.1", "4.95"], "pct", False)),
        expected="2 decimals",
    )
    cases.same(
        "S-KPI-005-2",
        "other ways to write a number",
        found=lambda: [module().of_values([value]) for value in ("5.10", "-0,125", "36620970", "", ":", "1.2.3")],
        expected=[2, 3, 0, 0, 0, 0],
    )
    cases.same("S-KPI-005-2", "no values", found=lambda: module().of_values([]), expected=0)
    cases.same(
        "S-KPI-005-3",
        "5, 5.1",
        found=lambda: said(module().decimals(["5", "5.1"], "persons", False)),
        expected="1 decimal",
    )
    cases.same(
        "S-KPI-005-4",
        "unit pct",
        found=lambda: said(module().decimals(["4.8543689"], "pct", True)),
        expected="1 decimal",
    )
    cases.same("S-KPI-005-4", "unit persons", found=lambda: module().of_unit("persons"), expected=0)
    cases.same("S-KPI-005-4", "a unit without a row", found=unknown, expected="no decimals for the unit no_such")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
