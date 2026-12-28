"""Scenario check of CAT-003: what depends on this.

Written by the architect before the code. It runs the rule on small repositories with a branch. What it relies on:

    warehouse/catalogue/dependents.py   check_pull_request(root) -> list[str], started by ops/runs/find_rules.py
                                        (OPER-037). It has no key and asks no store.
    links.py      links(), models(), after() of .assembly/agreed/warehouse/catalogue/links.py, called through the module
                  (from warehouse.catalogue import links). They are asked for two folders: root, and the program files
                  of main in a temporary folder (git archive), which is deleted at the end.
    main          the point where the branch left origin/main, or origin/<GITHUB_BASE_REF> when that name is set.
                  Without a difference from it nothing is printed.
    removed       a table of models() of main that no model of root makes any more, and "kpi:<k>" when it has a
                  step to a file or from a table in main and none in root. A model that moved to another file is not
                  removed.
    changed       a table whose model file differs, and kpi:<k> when warehouse/semantic_models/kpi/<k>.yml differs
    published     a KPI that has a step to a name "file:..." in main and in root, so a pull request may withdraw a KPI
                  and remove its tables together

    What depends on a name is read from the steps of main. For every removed name, then for every changed one, in the
    order of the alphabet, one line is printed: "remove gold.fact_x: 9 KPIs: a, b, c" or "change gold.fact_x: ...": all
    KPIs that depend on it, published or not; without a KPI "remove silver.x: used by no KPI".
    A removed table on which published KPIs depend gives the text
    "gold.fact_x is removed but used by published KPI cpi_annual_rate"; more than one: "used by published KPIs a, b".
    Removing a KPI and changing anything is never refused.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
from typing import Any

from ops.proof.branch import Branch
from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in

PROVES = ["warehouse/catalogue/dependents.py"]
MODELS = "warehouse/models"
KPIS = ["cpi_annual_rate", *(f"kpi_{n}" for n in range(1, 9))]
STEPS = "steps.txt"  # read by the stand-in for links()


def steps(kpis: list[str], published: list[str]) -> str:
    """The steps that the stand-in answers: x -> fact_x -> KPIs -> files, and a table that nothing uses."""
    found = ["bronze.x silver.y", "silver.y gold.fact_x", "bronze.x silver.x"]
    found += [f"gold.fact_x kpi:{key}" for key in kpis]
    return "\n".join([*found, *(f"kpi:{key} file:v1/kpi/{key}/latest.json" for key in published)])


def links(root: Path) -> list[tuple[str, str]]:
    """Stands in for links() of CAT-002."""
    lines = (root / STEPS).read_text(encoding="utf-8").splitlines()
    return sorted((line.split()[0], line.split()[1]) for line in lines)


def models(root: Path) -> dict[str, str]:
    """Stands in for models() of CAT-002: the group is the folder, the name that of the file."""
    paths = sorted((root / MODELS).rglob("*.sql"))
    return {p.relative_to(root).as_posix(): f"{p.relative_to(root / MODELS).parts[0]}.{p.stem}" for p in paths}


def after(name: str, held: list[tuple[str, str]]) -> list[str]:
    """Stands in for after() of CAT-002."""
    found: list[str] = []
    now = [name]
    while now:
        now = sorted({to for start, to in held if start in now} - {name, *found})
        found += now
    return found


def rule(kpis: list[str], *acts: Any, published: list[str] | None = None) -> tuple[list[str], list[str]]:
    """The texts and the printed lines of the rule after these acts on the branch."""
    files = {f"{MODELS}/{name}.sql": "select 1\n" for name in ("silver/x", "silver/y", "gold/fact_x")}
    files |= {f"warehouse/semantic_models/kpi/{key}.yml": "a: 1\n" for key in kpis}
    files |= {STEPS: steps(kpis, kpis if published is None else published)}
    out = io.StringIO()
    with Branch(files) as branch, stand_in("warehouse.catalogue.links", links=links, models=models, after=after):
        for act in acts:
            act(branch)
        with contextlib.redirect_stdout(out):
            faults = importlib.import_module("warehouse.catalogue.dependents").check_pull_request(branch.root)
    return faults, out.getvalue().strip().splitlines()


def remove(name: str) -> Any:
    """Takes a model away."""
    return lambda branch: branch.remove(f"{MODELS}/{name}.sql")


def change(name: str) -> Any:
    """Changes a file."""
    return lambda branch: branch.write(name, "select 2\n")


def result(*acts: Any, kpis: list[str] | None = None) -> str:
    """The answer in the words of the issue."""
    faults, _ = rule(kpis or KPIS[:1], *acts)
    return "; ".join(f"refused: {fault.split(' but ', 1)[-1]}" for fault in faults) or "passes"


def main() -> int:
    """All scenarios of CAT-003."""
    cases = Cases()
    cases.same(
        "S-CAT-003-1",
        "remove fact_x",
        found=lambda: result(remove("gold/fact_x")),
        expected="refused: used by published KPI cpi_annual_rate",
    )
    cases.same(
        "S-CAT-003-1",
        "remove a table two steps before two KPIs",
        found=lambda: rule(KPIS[:2], remove("silver/y")),
        expected=(
            ["silver.y is removed but used by published KPIs cpi_annual_rate, kpi_1"],
            ["remove silver.y: 2 KPIs: cpi_annual_rate, kpi_1"],
        ),
    )
    cases.same(
        "S-CAT-003-1",
        "a draft does not stop it",
        found=lambda: rule(KPIS[:1], remove("gold/fact_x"), published=[]),
        expected=([], ["remove gold.fact_x: 1 KPI: cpi_annual_rate"]),
    )
    cases.same(
        "S-CAT-003-1",
        "a KPI that is withdrawn in the same pull request",
        found=lambda: rule(
            KPIS[:1],
            remove("gold/fact_x"),
            lambda branch: branch.remove("warehouse/semantic_models/kpi/cpi_annual_rate.yml"),
            lambda branch: branch.write(STEPS, steps([], [])),
        ),
        expected=([], ["remove gold.fact_x: 1 KPI: cpi_annual_rate", "remove kpi:cpi_annual_rate: used by no KPI"]),
    )
    cases.same(
        "S-CAT-003-1",
        "a model that moves to another file is not removed",
        found=lambda: rule(KPIS[:1], remove("gold/fact_x"), change(f"{MODELS}/gold/facts/fact_x.sql")),
        expected=([], ["change gold.fact_x: 1 KPI: cpi_annual_rate"]),
    )

    def nine() -> str:
        faults, lines = rule(KPIS, change(f"{MODELS}/gold/fact_x.sql"))
        listed = lines[0].removeprefix("change gold.fact_x: 9 KPIs: ").split(", ") if lines else []
        return f"{'refused' if faults else 'passes'}, {len(set(listed) & set(KPIS))} KPIs listed"

    cases.same("S-CAT-003-2", "change fact_x", found=nine, expected="passes, 9 KPIs listed")
    cases.same(
        "S-CAT-003-2",
        "several changes, one of them a KPI",
        found=lambda: rule(
            KPIS[:1],
            change("warehouse/semantic_models/kpi/cpi_annual_rate.yml"),
            change(f"{MODELS}/silver/y.sql"),
            change(f"{MODELS}/silver/new.sql"),
            change("README.md"),
            remove("silver/x"),
        ),
        expected=(
            [],
            [
                "remove silver.x: used by no KPI",
                "change kpi:cpi_annual_rate: used by no KPI",
                "change silver.y: 1 KPI: cpi_annual_rate",
            ],
        ),
    )
    cases.same("S-CAT-003-3", "remove silver.x", found=lambda: result(remove("silver/x")), expected="passes")
    cases.same("S-CAT-003-3", "nothing is changed", found=lambda: rule(KPIS[:1]), expected=([], []))
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
