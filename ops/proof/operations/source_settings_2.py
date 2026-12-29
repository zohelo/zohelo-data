"""Scenario check of OPER-052: the settings of a source may state its speed, its own way and that it reads no pages.

Written by the architect before the code. It changes a copy of the settings in memory and asks config_problems of
run.py, which adds the refusals of the new function own_lines in ops/run_parts/check.py. What it relies on:

    requests_per_second   a number above 0 and at most 100
    own_fetcher           a text that is not empty: why the source does not use the shared way
    reads_pages           true or false. A source that reads pages without this line is no fault any more, because
                          FETCH-005 finds it and asks robots.txt all the same
    a refusal             begins with the name of the source and names the line. Without such a line nothing changes
"""

from __future__ import annotations

import copy
import functools
import importlib
from typing import Any

from ops.proof.cases import Cases

PROVES = ["ops/run_parts/check.py"]
OWN = "nfz_contracts"
PAGES = "zus_psz"


@functools.cache
def config() -> dict[str, Any]:
    """The settings of today."""
    return importlib.import_module("run").load_config()


def problems(source: str, **lines: Any) -> list[str]:
    """What the check says about these lines; None takes a line away."""
    changed = copy.deepcopy(config())
    settings = changed["sources"][source]
    for name, value in lines.items():
        settings.pop(name, None)
        if value is not None:
            settings[name] = value
    return importlib.import_module("run").config_problems(changed)


def accepted(source: str, **lines: Any) -> str:
    """How many refusals there are."""
    found = problems(source, **lines)
    return f"{len(found)} refusals" if not found else f"{len(found)} refusals: {found[:2]}"


def refused(line: str, value: Any) -> str:
    """One refusal with the name of the source and of the line."""
    found = problems(OWN, **{line: value})
    right = len(found) == 1 and found[0].startswith(f"{OWN}: ") and line in found[0]
    right = right and (line == "speeed" or "unknown key" not in found[0])
    return f"refused: {line}" if right else f"found {found[:3]}"


def main() -> int:
    """All scenarios of OPER-052."""
    cases = Cases()
    three = "S-OPER-052-3"
    cases.same(three, "reads_pages: false", found=lambda: accepted(PAGES, reads_pages=False), expected="0 refusals")
    cases.same(three, "no such line", found=lambda: accepted(PAGES, reads_pages=None), expected="0 refusals")
    cases.same(three, "reads_pages: true", found=lambda: accepted(PAGES, reads_pages=True), expected="0 refusals")
    cases.same(three, "a text", found=lambda: refused("reads_pages", "no"), expected="refused: reads_pages")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
