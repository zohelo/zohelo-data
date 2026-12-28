"""Scenario check of OPER-011: requests to the table catalogue are counted per source and step.

Written by the architect before the code. The file of the month and its form are described in
.assembly/agreed/ingestion/common/catalog_budget.py. It is written by catalog_budget.finish, in addition to the count of
the billing cycle, which stays as it is. The forecast is the sum so far / day of the month * days of the month; above
"goal_per_month" of catalog_budget.yaml one warning "catalogue requests of the month" says the forecast and the three
largest causes with their numbers:
    {"forecast": 820000, "goal": 600000, "largest": ["eurostat bronze.load 250,000", ...]}
A month file that cannot be written gives a warning; the step ends as it would have and the count of the cycle is kept.
"""

from __future__ import annotations

from contextlib import redirect_stdout
from datetime import UTC, datetime
import importlib
import io
import json
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.memory import Memory

PROVES = [
    "ingestion/common/catalog_budget.py",
    "ingestion/common/catalog_budget.yaml",
    "ingestion/common/budget_parts/*",
]
CYCLE = "_control/platform/catalog_operations.json"
DAY = datetime(2026, 11, 15, 12, tzinfo=UTC)
CAUSES = {
    "eurostat": {"bronze.load": 249_279, "gold.observations": 20_000},
    "gus_bdl": {"bronze.load": 100_000},
    "platform": {"silver_gold.build": 40_000},
}


def month(day: datetime = DAY) -> str:
    """The address of the file of this month."""
    return f"_control/cost/requests/{day:%Y-%m}.json"


def budget() -> Any:
    """The program under proof."""
    return importlib.import_module("ingestion.common.catalog_budget")


def finish(store: Memory, source: str, activity: str, count: int, day: datetime = DAY) -> str:
    """The end of a step that sent so many requests, two of them by DuckDB; gives what was printed."""
    from ingestion.common import r2

    printed = io.StringIO()
    with store, redirect_stdout(printed), mock.patch.multiple(r2, CATALOG_CALLS={}, DUCKDB_CATALOG_CALLS={}):
        r2.CATALOG_CALLS["GET"] = count - 2
        r2.DUCKDB_CATALOG_CALLS["GET"] = 2
        budget().finish(source, activity, now=day)
    return printed.getvalue()


def counted(*steps: tuple[str, str, int, int], part: str = "by_cause") -> str:
    """The file of November after these steps: source, step, requests and day."""
    store = Memory()
    for source, activity, count, day in steps:
        finish(store, source, activity, count, DAY.replace(day=day))
    return json.dumps(store.json(month())[part], separators=(",", ":"), sort_keys=True)


def two_months() -> str:
    """The end of November and the first of December, in one billing cycle."""
    store = Memory()
    finish(store, "nbp", "bronze.load", 10, datetime(2026, 11, 30, 23, tzinfo=UTC))
    finish(store, "nbp", "bronze.load", 5, datetime(2026, 12, 1, 1, tzinfo=UTC))
    counts = [store.json(f"_control/cost/requests/2026-{n}.json")["by_cause"]["nbp"]["bronze.load"] for n in (11, 12)]
    return f"{counts}, cycle {store.json(CYCLE)['total']}"


def disturbed(*, refusals: int, status: int) -> str:
    """The storage refuses the month file so many times."""
    store = Memory()
    finish(store, "nbp", "bronze.load", 100)
    refused = {"left": refusals}
    ask = store._answer

    def answer(name: str, given: dict[str, Any]) -> dict[str, Any]:
        if name == "PutObject" and given["Key"] == month() and refused["left"]:
            refused["left"] -= 1
            store.fail("PutObject", 1, status)
        return ask(name, given)

    with mock.patch.object(store, "_answer", answer):
        printed = finish(store, "nbp", "bronze.load", 50)
    warned = ", warned" if "[warning]" in printed else ""
    return f"{store.json(month())['by_cause']['nbp']['bronze.load']}, cycle {store.json(CYCLE)['total']}{warned}"


def forecast(count: int, day: datetime = DAY) -> str:
    """The warning after a step with so many requests, on top of CAUSES."""
    store = Memory({month(day): {"by_cause": CAUSES, "by_day": {}}})
    lines = finish(store, "eurostat", "bronze.load", count, day).splitlines()
    found = [line for line in lines if line.startswith("[warning] catalogue requests of the month: ")]
    if len(found) != 1:
        return f"{len(found)} warnings"
    told = json.loads(found[0].split(": ", 1)[1])
    return f"forecast {told['forecast']:,}, warning with {len(told['largest'])} causes: {', '.join(told['largest'])}"


def reached() -> str:
    """The count of the cycle stands at 900,000 when three steps want to start."""
    state = {"cycle_start": "2026-11-16", "free": 1_000_000, "refuse_at": 900_000, "total": 900_000}
    state |= {"pyiceberg": 0, "duckdb": 0, "by_activity": {}, "full_builds": []}
    store = Memory({CYCLE: state})
    now = datetime(2026, 11, 20, 12, tzinfo=UTC)
    with store, redirect_stdout(io.StringIO()):
        load = budget().guard("eurostat", "bronze.load", now=now)
        fetch = budget().guard("eurostat", "landing.extract", now=now)
    finish(store, "eurostat", "bronze.load", 10, now)
    kept = store.json(month())["by_cause"]
    words = f"bronze.load {'runs' if load else 'refused'}, landing.extract {'runs' if fetch else 'refused'}"
    return f"{words}; counted {kept}"


def main() -> int:
    """All scenarios of OPER-011."""
    cases = Cases()
    load = ("eurostat", "bronze.load")
    cases.same(
        "S-OPER-011-1",
        "721 requests",
        found=lambda: counted((*load, 721, 15)),
        expected='{"eurostat":{"bronze.load":721}}',
    )
    many = ((*load, 721, 15), (*load, 79, 16), ("eurostat", "gold.observations", 5, 16), ("nbp", "bronze.load", 4, 16))
    cases.same(
        "S-OPER-011-1",
        "several steps",
        found=lambda: counted(*many),
        expected='{"eurostat":{"bronze.load":800,"gold.observations":5},"nbp":{"bronze.load":4}}',
    )
    cases.same(
        "S-OPER-011-1",
        "by day",
        found=lambda: counted(*many, part="by_day"),
        expected='{"2026-11-15":{"eurostat":{"bronze.load":721}},"2026-11-16":{"eurostat":{"bronze.load":79,'
        '"gold.observations":5},"nbp":{"bronze.load":4}}}',
    )
    cases.same("S-OPER-011-1", "a new month", found=two_months, expected="[10, 5], cycle 15")
    cases.same(
        "S-OPER-011-1",
        "another job wrote at the same time",
        found=lambda: disturbed(refusals=2, status=412),
        expected="150, cycle 150",
    )
    cases.same(
        "S-OPER-011-1",
        "the file cannot be written",
        found=lambda: disturbed(refusals=100, status=403),
        expected="100, cycle 150, warned",
    )
    largest = "eurostat bronze.load 250,000, gus_bdl bronze.load 100,000, platform silver_gold.build 40,000"
    cases.same(
        "S-OPER-011-2",
        "410,000 on day 15 of 30",
        found=lambda: forecast(721),
        expected=f"forecast 820,000, warning with 3 causes: {largest}",
    )
    cases.same(
        "S-OPER-011-2",
        "410,000 on day 21 of 30",
        found=lambda: forecast(721, DAY.replace(day=21)),
        expected="0 warnings",
    )
    cases.same(
        "S-OPER-011-2",
        "410,000 on day 21 of 31",
        found=lambda: forecast(721, datetime(2026, 12, 21, tzinfo=UTC)),
        expected=f"forecast 605,238, warning with 3 causes: {largest}",
    )
    cases.same(
        "S-OPER-011-3",
        "900,000",
        found=reached,
        expected="bronze.load refused, landing.extract runs; counted {'eurostat': {'bronze.load': 10}}",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
