"""Scenario check of KPI-003: every measure says whether it may be added up.

Written by the architect before the code. The names of warehouse/kpi_rules/adding_up.py are agreed in
.assembly/agreed/warehouse/kpi_rules/adding_up.py. What the coder also has to know:

    rule()      1. The unit is a rate (is_rate "true" in the list unit): no and no, "a rate cannot be added up",
    whatever
                   else is stated. Shares, rates and indices all have such units.
                2. Of the rows of the list indicator_additivity with this source the one with the longest
                   measure_key_pattern that fits counts; the pattern is one of SQL LIKE, "" fits everything:
                   additive            areas and time
                   semi_additive_time  areas only, "a state on one day cannot be added over time"
                   non_additive        no and no, "a rate cannot be added up"
                3. No row, or another word in it: no and no, "no rule".
                Both lists are every .csv of warehouse/seed_rows/<name>/ below root, the repository when it is None.
    refusal()   "" or "refused: <reason>"
    warehouse/semantic.py: its functions like_regex, like_covers, like_meets and pattern_additivity move unchanged to
    adding_up.py and are imported from there, so that one file knows the patterns. The files it writes stay as they are.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
from typing import Any

from ops.proof.cases import Cases
from ops.proof.lists import lists

PROVES = ["warehouse/kpi_rules/adding_up.py", "warehouse/semantic.py"]
MOVED = ("like_regex", "like_covers", "like_meets", "pattern_additivity")
STATED = {
    "gus:": "non_additive",
    "gus:births:%": "additive",
    "gus:births:mean%": "semi_additive_time",
    "gus:population:_": "semi_additive_time",
    "gus:rate:%": "additive",
    "gus:odd:%": "unknown",
    "nbp:x": "additive",
}


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.kpi_rules.adding_up")


def folder(stated: dict[str, str]) -> Path:
    """The lists with these statements."""
    rows = [
        {"source_system": pattern.split(":")[0], "measure_key_pattern": pattern, "additivity": word, "evidence": ""}
        for pattern, word in stated.items()
    ]
    return lists({"indicator_additivity": rows})


def said(measure: str, unit: str = "persons", source: str = "gus", stated: dict[str, str] | None = None) -> str:
    """The rule in the words of the issue."""
    found = module().rule(source, measure, unit, folder(STATED if stated is None else stated))
    return f"areas {'yes' if found.areas else 'no'}, time {'yes' if found.time else 'no'}"


def refused(measure: str, over: str, unit: str = "persons", stated: dict[str, str] | None = None) -> str:
    """The answer to somebody who asks for a total."""
    found = module()
    return str(found.refusal(found.rule("gus", measure, unit, folder(STATED if stated is None else stated)), over))


def generated() -> tuple[int, bool]:
    """The generated files of the metrics are still those of the repository, and the functions stand in one place."""
    semantic = importlib.import_module("warehouse.semantic")
    with contextlib.redirect_stdout(io.StringIO()):
        code = semantic.main(["--check"])
    return code, all(getattr(semantic, name).__module__ == "warehouse.kpi_rules.adding_up" for name in MOVED)


def main() -> int:
    """All scenarios of KPI-003."""
    cases = Cases()
    cases.same("S-KPI-003-1", "births", found=lambda: said("gus:births:live"), expected="areas yes, time yes")
    cases.same(
        "S-KPI-003-1",
        "no refusal",
        found=lambda: [refused("gus:births:live", over) for over in ("areas", "time")],
        expected=["", ""],
    )
    cases.same(
        "S-KPI-003-1",
        "the longest pattern counts",
        found=lambda: said("gus:births:mean of 3 years"),
        expected="areas yes, time no",
    )
    cases.same("S-KPI-003-2", "population", found=lambda: said("gus:population:x"), expected="areas yes, time no")
    cases.same(
        "S-KPI-003-2",
        "the refusal over time only",
        found=lambda: [refused("gus:population:x", over) for over in ("areas", "time")],
        expected=["", "refused: a state on one day cannot be added over time"],
    )
    cases.same(
        "S-KPI-003-3",
        "rate",
        found=lambda: refused("gus:rate:x", "areas", unit="pct_labour_force"),
        expected="refused: a rate cannot be added up",
    )
    cases.same(
        "S-KPI-003-3",
        "an index and a share, also over time",
        found=lambda: {refused("gus:rate:x", "time", unit=unit) for unit in ("index_2020_100", "pct_gdp")},
        expected={"refused: a rate cannot be added up"},
    )
    cases.same(
        "S-KPI-003-3",
        "stated as such",
        found=lambda: refused("gus:other", "areas", stated={"gus:%": "non_additive"}),
        expected="refused: a rate cannot be added up",
    )
    cases.same(
        "S-KPI-003-3",
        "the metrics use the same patterns and stay as they are",
        found=generated,
        expected=(0, True),
    )
    cases.same(
        "S-KPI-003-4",
        "nothing stated",
        found=lambda: refused("gus:other", "areas", stated={"nbp:x": "additive"}),
        expected="refused: no rule",
    )
    cases.same(
        "S-KPI-003-4",
        "the statement of another source, and an unknown word",
        found=lambda: [said("nbp:x"), refused("gus:odd:x", "time")],
        expected=["areas no, time no", "refused: no rule"],
    )
    cases.same(
        "S-KPI-003-4",
        "the lists of the repository",
        found=lambda: [tuple(module().rule("gus_bdl", f"gus_bdl:{key}", "persons")) for key in ("P2137:osoba", "none")],
        expected=[(True, False, "a state on one day cannot be added over time"), (False, False, "no rule")],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
