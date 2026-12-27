"""Scenario check of OPER-039: run.py starts the rules of asking before every step that fetches.

Written by the architect before the code. The rules themselves (enforce of ingestion/to_landing/patterns/http.py,
FETCH-002) and those of robots.txt are stand-ins here that only note their call. What it relies on:

    run.py               calls http.enforce(<source>) before every step landing.* and before no other step
    ingestion/common/robots.py   its enforce() is still called for a source with "reads_pages: true"; FETCH-005 takes
                         that over later
    both                 are called before the step begins, and not when the budget of the catalogue refuses the step
"""

from __future__ import annotations

import contextlib
import importlib
import io
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in

PROVES = ["run.py"]


def order(source: str, activity: str, *, budget: bool = True) -> str:
    """What happened in which order when run.py was started with this step."""
    seen: list[str] = []

    def step(_: Any) -> int:
        seen.append("the step")
        return 0

    run = importlib.import_module("run")
    budgets = importlib.import_module("ingestion.common.catalog_budget")
    folder = "to_landing" if activity.startswith("landing.") else "to_bronze"
    program = importlib.import_module(f"ingestion.{folder}.{source}")
    with (
        stand_in("ingestion.to_landing.patterns.http", enforce=lambda name: seen.append(f"rules of {name}")),
        stand_in("ingestion.common.robots", enforce=lambda: seen.append("robots.txt")),
        mock.patch.dict(program.ACTIVITIES, {activity: step}),
        mock.patch.object(budgets, "guard", lambda *_: budget),
        contextlib.redirect_stdout(io.StringIO()),
    ):
        code = run.main(["activity", "--source", source, "--activity", activity])
    return f"{code}: {', '.join(seen)}"


def only_there() -> str:
    """The step that loads, while the rules do start for the step that fetches."""
    if "rules" not in order("gus_dbw", "landing.extract"):
        return "the rules never start"
    return order("gus_dbw", "bronze.load")


def main() -> int:
    """All scenarios of OPER-039."""
    cases = Cases()
    one, two = "S-OPER-039-1", "S-OPER-039-2"
    first = "0: rules of gus_dbw, the step"
    cases.same(one, "gus_dbw, landing.extract", found=lambda: order("gus_dbw", "landing.extract"), expected=first)
    cases.same(one, "gus_dbw, landing.inspect", found=lambda: order("gus_dbw", "landing.inspect"), expected=first)

    def pages() -> str:
        found = order("zus_psz", "landing.extract")
        both = {"robots.txt", "rules of zus_psz"}
        right = found.endswith(", the step") and set(found[3:].split(", ")[:-1]) == both
        return "both, then the step" if right else found

    cases.same(one, "zus_psz, which reads pages", found=pages, expected="both, then the step")
    cases.same(two, "gus_dbw, bronze.load", found=only_there, expected="0: the step")
    refused = lambda: order("gus_dbw", "landing.extract", budget=False)  # noqa: E731
    cases.same(two, "no budget", found=refused, expected="3: ")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
