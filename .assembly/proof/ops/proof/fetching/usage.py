"""Scenario check of FETCH-007: sources outside the shared way of fetching are listed.

Written by the architect before the code. It runs the rule on small repositories with a branch. What it relies on:

    ingestion/to_landing/patterns/usage.py   check_pull_request(root) gives one text for each refused source (OPER-037)
                                             and prints the list
    shared way    the settings of the source (ingestion/sources/<source>.yaml) say "kind: bulk_file" under extraction
    own way       every other source; its reason is the line "own_fetcher: <reason>" at the top level of the settings,
                  which the check of the settings in run.py knows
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


def refused(changes: dict[str, str], source: str) -> str:
    """The one refusal, without the name of the source when it is the right one."""
    faults, _ = run(changes)
    if not faults:
        return "not refused"
    return "refused: " + "; ".join(faults).replace(f"{source}: ", "", 1)


def listed(changes: dict[str, str]) -> str:
    """Is gus_dbw on the list although nobody refuses it?"""
    faults, lines = run(changes)
    there = "gus_dbw: no reason given" in lines
    return f"{'listed' if there else lines}, {'refused' if faults else 'not refused'}"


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


def known_setting() -> str:
    """The check of the settings knows the line."""
    keys = importlib.import_module("run").SOURCE_KEYS
    return "known" if "own_fetcher" in keys else "unknown key"


def main() -> int:
    """All scenarios of FETCH-007."""
    cases = Cases()
    new = {settings("new"): OWN.format("new"), program("new"): "A = 1\n"}
    cases.same(
        "S-FETCH-007-1",
        'own code, no "own_fetcher:" line',
        found=lambda: refused(new, "new"),
        expected="refused: use bulk_file or state own_fetcher: <reason>",
    )
    with_reason = {**new, settings("new"): OWN.format("new") + REASON}
    cases.same("S-FETCH-007-1", "with a reason", found=lambda: run(with_reason)[0], expected=[])
    empty = {**new, settings("new"): OWN.format("new") + 'own_fetcher: ""\n'}
    cases.same("S-FETCH-007-1", "an empty reason", found=lambda: len(run(empty)[0]), expected=1)
    shared = {settings("new"): SHARED.format("new"), program("new"): "A = 1\n"}
    cases.same("S-FETCH-007-1", "a new source on the shared way", found=lambda: run(shared)[0], expected=[])
    cases.same("S-FETCH-007-1", "the line in the settings", found=known_setting, expected="known")
    cases.same(
        "S-FETCH-007-2",
        "gus_dbw, not changed",
        found=lambda: listed({"docs/landing.md": "x"}),
        expected="listed, not refused",
    )
    cases.same(
        "S-FETCH-007-2",
        "another source of the same beginning is changed",
        found=lambda: listed({"ingestion/to_landing/gus_dbw_more/extract.py": "A = 2\n"}),
        expected="listed, not refused",
    )
    cases.same(
        "S-FETCH-007-3",
        "gus_dbw/extract.py changed",
        found=lambda: refused({program("gus_dbw"): "A = 2\n"}, "gus_dbw").split(":")[0],
        expected="refused",
    )
    cases.same(
        "S-FETCH-007-3",
        "a new file beside it",
        found=lambda: refused({"ingestion/to_landing/gus_dbw/more.py": "A = 2\n"}, "gus_dbw"),
        expected="refused: use bulk_file or state own_fetcher: <reason>",
    )
    cases.same(
        "S-FETCH-007-3",
        "nbp/extract.py changed, with a reason",
        found=lambda: run({program("nbp"): "A = 2\n"})[0],
        expected=[],
    )
    cases.same(
        "S-FETCH-007-4", "148 sources", found=all_sources, expected='"67 shared, 81 own" and 81 names on the first run'
    )
    cases.same(
        "S-FETCH-007-4",
        "the reasons",
        found=reasons,
        expected=["1 shared, 2 own", "gus_dbw: no reason given", "nbp: pages are read by date"],
    )
    cases.same("S-FETCH-007-4", "this repository", found=real, expected="0 sources missing")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
