"""Scenario check of KPI-008: the key figures of docs/domains and the KPIs.

Written by the architect before the code. The names of warehouse/kpi_rules/key_figures.py are agreed in
.assembly/agreed/warehouse/kpi_rules/key_figures.py. What the coder also has to know:

    The figures of a domain are the first column of the table under "## 2. Key indicators" in docs/domains/<domain>.md
    (every .md there but README.md), without the head of the table.
    key_figures.yaml is a list. Each entry has domain, figure (word for word the first column) and either
        kpi: <name>            and, when something is known to be missing, lacks: <words>
        missing: <reason>
    An entry may name a figure that no table has.
    states()   "there: <kpi>" when the KPI has every part (complete.missing(kpi, root) of
               warehouse/kpi_rules/complete.py is empty) and the entry has no lacks; else "draft: <kpi>, lacks <parts
               and
               then the words of lacks, joined by ", ">"; a KPI that the list kpi does not have (LookupError) is
               "missing: no KPI <name>"; an entry without a KPI is "missing: <reason>".
    check_pull_request()   by domain and place in the table "economy, Exports: not in the list"; then, in the order
    of the
               list, "economy, Exports: no KPI exports" and "economy, Exports: neither a KPI nor a reason".
    By hand: python -m warehouse.kpi_rules.key_figures prints "<domain>, <figure>: <text>" line by line.

    The list is finished: it waits beside this check and is put in place by the assembly line.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from ops.proof.cases import Cases
from ops.proof.lists import kpi, lists, series
from ops.proof.stand_in import stand_in

PROVES = ["warehouse/kpi_rules/key_figures.py", "warehouse/kpi_rules/key_figures.yaml"]
ROOT = Path(__file__).resolve().parents[3]
PAGE = """# Economy

## 1. Scope

| Other | table |
|---|---|
| not a figure | x |

## 2. Key indicators

| Indicator | Definition | Unit |
|---|---|---|
| GDP growth | % change of volumes | % |
| Core inflation | without food and energy | % |

## 3. Methodology traps

| Trap | x |
|---|---|
| no figure either | x |
"""
LIST = [
    {"domain": "economy", "figure": "GDP growth", "kpi": "gdp_volume_growth"},
    {"domain": "economy", "figure": "Core inflation", "kpi": "core_inflation"},
    {"domain": "finance", "figure": "Real interest rate", "missing": "needs a calculated measure"},
]


def lacking(key: str, root: Path | None = None) -> list[str]:
    """Stands in for complete.missing: core inflation has no question."""
    if key not in {"gdp_volume_growth", "core_inflation"}:
        raise LookupError(f"no KPI {key}")
    return ["question"] if key == "core_inflation" else []


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.kpi_rules.key_figures")


def folder(entries: list[dict[str, str]], page: str = PAGE) -> Path:
    """The documents and lists with these entries."""
    keys = ("gdp_volume_growth", "core_inflation")
    files = {"docs/domains/economy.md": page, "docs/domains/README.md": PAGE.replace("GDP growth", "Template")}
    rows = {"kpi": [kpi(key) for key in keys], "kpi_measure": [series(key, f"gus:{key}:pct") for key in keys]}
    return lists(rows, files | {"warehouse/kpi_rules/key_figures.yaml": entries})


def ask(function: str, entries: list[dict[str, str]], page: str = PAGE) -> Any:
    """The answer of a function for these entries."""
    with stand_in("warehouse.kpi_rules.complete", missing=lacking):
        return getattr(module(), function)(folder(entries, page))


def text(figure: str, **other: str) -> str:
    """The text for one figure of the list above; other: more about its entry."""
    found = ask("states", [entry | (other if entry["figure"] == figure else {}) for entry in LIST])
    return next(entry["text"] for entry in found if entry["figure"] == figure)


def today() -> tuple[list[str], bool, list[str]]:
    """The faults of the repository, whether the list holds all 37 entries, and the KPIs it does not find."""
    found = module().states()
    wrong = [entry["text"] for entry in found if "no KPI" in entry["text"]]
    return module().check_pull_request(ROOT), len(found) >= 37, wrong


def main() -> int:
    """All scenarios of KPI-008."""
    cases = Cases()
    cases.same("S-KPI-008-1", "GDP growth", found=lambda: text("GDP growth"), expected="there: gdp_volume_growth")
    cases.same(
        "S-KPI-008-1",
        "all entries",
        found=lambda: [(entry["domain"], entry["figure"], entry["state"]) for entry in ask("states", LIST)],
        expected=[
            ("economy", "GDP growth", "there"),
            ("economy", "Core inflation", "draft"),
            ("finance", "Real interest rate", "missing"),
        ],
    )
    cases.same(
        "S-KPI-008-2",
        "core inflation",
        found=lambda: text("Core inflation").replace("lacks question", "with the missing part"),
        expected="draft: core_inflation, with the missing part",
    )
    cases.same(
        "S-KPI-008-2",
        "real interest rate",
        found=lambda: text("Real interest rate"),
        expected="missing: needs a calculated measure",
    )
    cases.same(
        "S-KPI-008-2",
        "a series that is known to be missing",
        found=lambda: [text(figure, lacks="the series of NBP") for figure in ("GDP growth", "Core inflation")],
        expected=[
            "draft: gdp_volume_growth, lacks the series of NBP",
            "draft: core_inflation, lacks question, the series of NBP",
        ],
    )
    cases.same(
        "S-KPI-008-2",
        "a KPI that does not exist",
        found=lambda: text("GDP growth", kpi="exports"),
        expected="missing: no KPI exports",
    )
    cases.same(
        "S-KPI-008-3",
        "new line in economy.md",
        found=lambda: (
            "refused: "
            + ask("check_pull_request", LIST, PAGE.replace("| Core", "| Exports | x | EUR |\n| Core"))[0].split(": ")[1]
        ),
        expected="refused: not in the list",
    )
    cases.same(
        "S-KPI-008-3",
        "every fault",
        found=lambda: ask(
            "check_pull_request",
            [
                LIST[0] | {"kpi": "exports"},
                {"domain": "economy", "figure": "Wages"},
                {"domain": "labour", "figure": "Core inflation", "missing": "x"},
            ],
        ),
        expected=[
            "economy, Core inflation: not in the list",
            "economy, GDP growth: no KPI exports",
            "economy, Wages: neither a KPI nor a reason",
        ],
    )
    cases.same("S-KPI-008-3", "a good list", found=lambda: ask("check_pull_request", LIST), expected=[])
    cases.same("S-KPI-008-3", "the documents of today", found=today, expected=([], True, []))
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
