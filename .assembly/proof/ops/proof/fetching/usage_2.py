"""Scenario check of FETCH-042: sources outside the shared way of fetching are listed.

Written by the architect before the code. It runs the rule on small repositories with a branch. What it relies on:

    ingestion/to_landing/patterns/usage.py   check_pull_request(root) gives one text for each refused source (OPER-037)
                                             and prints the list
    shared way    the settings of the source (ingestion/sources/<source>.yaml) say "kind: bulk_file" under extraction
    own way       every other source; its reason is the line "own_fetcher: <reason>" at the top level of the settings,
                  which the check of the settings knows since OPER-038
    refused       an own way without a reason, when the pull request brings the source or changes a file in its folder
                  ingestion/to_landing/<source>/
    changed       what differs from the point where the branch left origin/main, or origin/<GITHUB_BASE_REF> when
                  that name is set
    The list begins with "<n> shared, <m> own" and has one line "<source>: <reason>" for each own way, with the words
    "no reason given" when there is none.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path

from ops.proof.branch import Branch
from ops.proof.cases import Cases

PROVES = ["ingestion/to_landing/patterns/usage.py"]
OWN = "source_system: {}\nextraction:\n  initial: api\n"
SHARED = "source_system: {}\nextraction:\n  kind: bulk_file\n"
REASON = 'own_fetcher: "pages are read by date"\n'


def settings(name: str) -> str:
    """The settings of a source."""
    return f"ingestion/sources/{name}.yaml"


def program(name: str) -> str:
    """The program that fetches a source."""
    return f"ingestion/to_landing/{name}/extract.py"


def old() -> dict[str, str]:
    """What the main branch holds: one source of each kind."""
    return {
        settings("gus_dbw"): OWN.format("gus_dbw"),
        program("gus_dbw"): "A = 1\n",
        settings("nbp"): OWN.format("nbp") + REASON,
        program("nbp"): "A = 1\n",
        settings("who"): SHARED.format("who"),
    }


def run(changes: dict[str, str], before: dict[str, str] | None = None) -> tuple[list[str], list[str]]:
    """The refusals and the printed lines for a branch with these changes."""
    rule = importlib.import_module("ingestion.to_landing.patterns.usage").check_pull_request
    printed = io.StringIO()
    with Branch(before or old()) as branch:
        for name, text in changes.items():
            branch.write(name, text)
        with contextlib.redirect_stdout(printed):
            faults = rule(branch.root)
    return faults, [line.strip() for line in printed.getvalue().splitlines()]


def all_sources() -> str:
    """A repository with as many sources as there are today."""
    own = [f"own{n:03d}" for n in range(81)]
    files = {settings(name): OWN.format(name) for name in own}
    files |= {settings(f"shared{n}"): SHARED.format(f"shared{n}") for n in range(67)}
    files |= {program("shared1"): "A = 1\n"}
    faults, lines = run({"README.md": "x"}, files)
    names = [line.split(":")[0] for line in lines if ":" in line and line.split(":")[0] in own]
    if faults or names != own:
        return f"{faults}, {len(names)} names"
    return f'"{lines[0]}" and {len(names)} names on the first run'


def reasons() -> list[str]:
    """What the list says about sources with and without a reason."""
    return run({"README.md": "x"})[1]


def real() -> str:
    """The list of this repository names each source once."""
    root = Path(__file__).resolve().parents[3]
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        importlib.import_module("ingestion.to_landing.patterns.usage").check_pull_request(root)
    words = printed.getvalue().split()
    total = len(list((root / "ingestion/sources").glob("*.yaml")))
    return f"{total - int(words[0]) - int(words[2])} sources missing"


def main() -> int:
    """All scenarios of FETCH-042."""
    cases = Cases()
    new = {settings("new"): OWN.format("new"), program("new"): "A = 1\n"}
    {**new, settings("new"): OWN.format("new") + REASON}
    {**new, settings("new"): OWN.format("new") + 'own_fetcher: ""\n'}
    {settings("new"): SHARED.format("new"), program("new"): "A = 1\n"}
    cases.same(
        "S-FETCH-042-4", "148 sources", found=all_sources, expected='"67 shared, 81 own" and 81 names on the first run'
    )
    cases.same(
        "S-FETCH-042-4",
        "the reasons",
        found=reasons,
        expected=["1 shared, 2 own", "gus_dbw: no reason given", "nbp: pages are read by date"],
    )
    cases.same("S-FETCH-042-4", "this repository", found=real, expected="0 sources missing")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
