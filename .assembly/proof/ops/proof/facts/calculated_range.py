"""Scenario check of FACTS-034: the KPIs that we calculate ourselves have a possible range.

Written by the architect before the code. warehouse/macros/value_range/calculated.sql declares the macro
poc_value_range__calculated in the form of warehouse/macros/value_range/nbp_interest_rates.sql, with one line for each
KPI and "%" as the pattern of the measure:

    real_interest_rate   -30 to 30     the reference rate less the change of consumer prices, in percent
    real_wage_growth     -50 to 100    the yearly change of wages after the change of consumer prices, in percent

The comment above it says what the two KPIs are and names warehouse/kpi_rules/calculated.yaml, where the formulas stand.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import jinja2

from ops.proof.cases import Cases

PROVES = ["warehouse/macros/value_range/calculated.sql"]
ROOT = Path(__file__).resolve().parents[3]


def text() -> str:
    """The program file."""
    return (ROOT / PROVES[0]).read_text(encoding="utf-8")


def bounds() -> dict[str, list[str]]:
    """What the macro returns: the KPI to its pattern, lowest and highest value."""
    given: list[Any] = []
    world = jinja2.Environment(extensions=["jinja2.ext.do"], autoescape=False)
    world.globals["return"] = lambda value: given.append(value) or ""
    world.from_string(text() + "{{ poc_value_range__calculated() }}").render()
    return {line[0]: line[1:] for line in given[0]["bounds"]}


def span(kpi: str) -> str:
    """The range in words."""
    _, low, high = bounds()[kpi]
    return f"{low} to {high}"


def inside(kpi: str, *values: float) -> str:
    """Whether these values are possible."""
    _, low, high = bounds()[kpi]
    return "inside" if all(float(low) <= value <= float(high) for value in values) else "outside"


def main() -> int:
    """All scenarios of FACTS-034."""
    cases = Cases()
    one, two = "S-FACTS-034-1", "S-FACTS-034-2"
    cases.same(one, "real_interest_rate", found=lambda: span("real_interest_rate"), expected="-30 to 30")
    cases.same(one, "real_wage_growth", found=lambda: span("real_wage_growth"), expected="-50 to 100")
    cases.same(
        one,
        "for every measure, and no other KPI",
        found=lambda: {kpi: line[0] for kpi, line in bounds().items()},
        expected={"real_interest_rate": "%", "real_wage_growth": "%"},
    )
    cases.same(
        one,
        "found by the rule that decides what is published",
        found=lambda: [f"['{kpi}'," in text() for kpi in ("real_interest_rate", "real_wage_growth")],
        expected=[True, True],
    )
    low = "6.75 - 18.4, February 2023"
    cases.same(two, low, found=lambda: inside("real_interest_rate", 6.75 - 18.4), expected="inside")
    cases.same(two, "45 percent", found=lambda: inside("real_interest_rate", 45.0), expected="outside")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
