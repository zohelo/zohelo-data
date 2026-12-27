"""Scenario check of KPI-006: several publishers of one indicator are one KPI with a written order.

Written by the architect before the code. The names of warehouse/kpi_rules/first_publisher.py are agreed in
.assembly/agreed/warehouse/kpi_rules/first_publisher.py. What the coder also has to know:

    first_publisher.yaml   order: <kpi>: [<source>, ...]  one source for each publisher, the first one first
                           names: <publisher>: <name>     how a publisher is called when it is not by its own name
                           The first version of names is {European Commission: Eurostat}. The first version of order
                           has a line for
                           every KPI with two or more publishers in the list kpi_measure: of each publisher the
                           source with
                           the smallest priority, publishers in the order of these priorities, equal ones by the name
                           of the
                           source.
    The publisher of a source is the column publisher of the list source; a source without a row is its own publisher.
    Sources of the same publisher (gus_bdl and gus_dbw) are one. The source with the smallest priority stands for a
    publisher of a KPI that has no line in the list.
    order()                the line of the KPI; for a KPI with one publisher its source; [] for one without series.
    first_series()         periods in their order; the first source is the first of order() that has values at all.
    check_pull_request()   by the name of the KPI:
                           "births: which comes first? GUS, Eurostat"   two or more publishers and no line, the names
                           in the
                                                                        order of their smallest priority
                           "births: Eurostat has no place"              a publisher that the line leaves out
                           "births: x gives no series"                  a source of the line without a row in
                           kpi_measure
                           "births: GUS stands twice"                   two sources of one publisher in the line
    Lists are read below root, every .csv of warehouse/seed_rows/<name>/.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from ops.proof.cases import Cases
from ops.proof.lists import kpi, lists, series

PROVES = ["warehouse/kpi_rules/first_publisher.py", "warehouse/kpi_rules/first_publisher.yaml"]
ROOT = Path(__file__).resolve().parents[3]
PEOPLE = {
    "gus_dbw": {"2024": 37.6},
    "eurostat": {"2024": 37.5, "2026": 37.3},
    "gus_bdl": {"2025": 37.4, "2024": 37.5},
}


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.kpi_rules.first_publisher")


def folder(order: dict[str, list[str]], *patterns: tuple[str, int]) -> Path:
    """The lists with one KPI, births, that has these series, and this order."""
    rows = [series("births", f"{source}:B:x", priority) for source, priority in patterns]
    body = {"order": order, "names": {"European Commission": "Eurostat"}}
    return lists({"kpi": [kpi("births")], "kpi_measure": rows}, {"warehouse/kpi_rules/first_publisher.yaml": body})


def faults(order: dict[str, list[str]], *patterns: tuple[str, int]) -> list[str]:
    """What the check of a pull request says."""
    return list(module().check_pull_request(folder(order, *patterns)))


def main() -> int:
    """All scenarios of KPI-006."""
    cases = Cases()
    three = (("eurostat", 3), ("gus_dbw", 2), ("gus_bdl", 1))
    cases.same(
        "S-KPI-006-1",
        "population, PL",
        found=lambda: ", ".join(module().names("population")[:3]),
        expected="GUS, Eurostat, World Bank",
    )
    cases.same(
        "S-KPI-006-1",
        "its first source",
        found=lambda: module().order("population")[:2],
        expected=["gus_bdl", "eurostat"],
    )
    cases.same(
        "S-KPI-006-1",
        "the written order counts, not the priority",
        found=lambda: module().names("births", folder({"births": ["eurostat", "gus_dbw"]}, *three)),
        expected=["Eurostat", "GUS"],
    )
    cases.same(
        "S-KPI-006-1",
        "one publisher with two sources, a source without a row, and no series",
        found=lambda: [
            module().order("births", folder({}, ("gus_dbw", 2), ("gus_bdl", 1))),
            module().names("births", folder({}, ("no_such", 1))),
            module().order("other", folder({}, ("gus_bdl", 1))),
        ],
        expected=[["gus_bdl"], ["no_such"], []],
    )
    cases.same(
        "S-KPI-006-2",
        "2026 missing at GUS",
        found=lambda: (
            "empty at GUS"
            if module().first_series("births", PEOPLE, folder({"births": ["gus_bdl", "eurostat"]}, *three))["2026"]
            is None
            else "filled"
        ),
        expected="empty at GUS",
    )
    cases.same(
        "S-KPI-006-2",
        "the whole series",
        found=lambda: list(
            module().first_series("births", PEOPLE, folder({"births": ["gus_bdl", "eurostat"]}, *three)).items()
        ),
        expected=[("2024", 37.5), ("2025", 37.4), ("2026", None)],
    )
    cases.same(
        "S-KPI-006-2",
        "the first publisher has no values at all",
        found=lambda: module().first_series(
            "births", {"eurostat": {"2024": 1.0}, "gus_bdl": {}}, folder({"births": ["gus_bdl", "eurostat"]}, *three)
        ),
        expected={"2024": 1.0},
    )
    cases.same(
        "S-KPI-006-3",
        "no rule",
        found=lambda: "refused: " + faults({}, *three)[0].removeprefix("births: ").removesuffix(" GUS, Eurostat"),
        expected="refused: which comes first?",
    )
    cases.same(
        "S-KPI-006-3",
        "the whole text",
        found=lambda: faults({}, *three),
        expected=["births: which comes first? GUS, Eurostat"],
    )
    cases.same(
        "S-KPI-006-3",
        "one publisher needs no rule; a good rule",
        found=lambda: faults({}, ("gus_dbw", 2), ("gus_bdl", 1)) + faults({"births": ["gus_dbw", "eurostat"]}, *three),
        expected=[],
    )
    cases.same(
        "S-KPI-006-3",
        "a rule that does not fit",
        found=lambda: [
            faults({"births": ["gus_bdl"]}, *three),
            faults({"births": ["gus_bdl", "eurostat", "world_bank_wdi"]}, *three),
            faults({"births": ["gus_bdl", "gus_dbw", "eurostat"]}, *three),
        ],
        expected=[
            ["births: Eurostat has no place"],
            ["births: world_bank_wdi gives no series"],
            ["births: GUS stands twice"],
        ],
    )
    cases.same("S-KPI-006-3", "the lists of today", found=lambda: module().check_pull_request(ROOT), expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
