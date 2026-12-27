"""Scenario check of STORE-003: a day with unusual use is reported the same day.

Written by the architect before the code. ops/cost/unusual.py holds main() -> int. It takes days(31) of
ops/cost/report.py (agreed names; a stand-in here). When the last of them is today (UTC), it is compared with the usual
day: the median of the days before it, rounded. More than three times as many requests raise the alert "requests:day"
for the owner, since today, and print its text; otherwise the alert is closed. With fewer than 7 days before today it
prints "the usual day is not known yet", and without a number for today "no requests today"; both raise and close
nothing. It ends with 0. Numbers have a comma after the thousands.

ops/cost/steps.yaml starts main as cost.unusual with "when: hourly", so that the alert comes the same day; an alert with
a cause that is open already only gets a new line.
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime, timedelta
import importlib
import io
from typing import Any

from ops.proof.cases import Cases
from ops.proof.parts import Alerts, alerts, step
from ops.proof.stand_in import stand_in

PROVES = ["ops/cost/unusual.py", "ops/cost/steps.yaml"]
CAUSES = {"bronze.load": 15_000, "silver_gold.build": 25_000}
WEEK = [11_000, 12_000, 13_000, 12_000, 90_000, 12_000, 9_000]
TEXT = "40,000 requests today, usually 12,000. Largest: silver_gold.build 25,000"


ROWS: list[dict[str, Any]] = []


def days(count: int) -> list[dict[str, Any]]:
    """Stands in for ops/cost/report.py."""
    return ROWS[-count:]


def run(noted: Alerts, before: list[int], today: int | None) -> tuple[Any, ...]:
    """The step after these days: the alerts, whether one was closed, the last line, and how it ends."""
    noted.clear()
    now = datetime.now(UTC).date()
    numbers = [*before, *([] if today is None else [today])]
    first = now - timedelta(days=len(before))
    ROWS[:] = [
        {"date": (first + timedelta(days=place)).isoformat(), "requests": number, "by_cause": CAUSES}
        for place, number in enumerate(numbers)
    ]
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        ended = importlib.import_module("ops.cost.unusual").main()
    calls = [(call["cause"], call["what"], call["since"] == now.isoformat(), call["who"]) for call in noted.calls]
    return calls, noted.closed, printed.getvalue().strip().split("\n")[-1], ended


def scenarios(cases: Cases, noted: Alerts) -> None:
    """All scenarios of STORE-003."""
    one = "S-STORE-003-1"
    alert = [("requests:day", TEXT, True, "the owner")]
    found = lambda: run(noted, WEEK, 40_000)  # noqa: E731
    cases.same(one, "40,000 against 12,000", found=found, expected=(alert, [], TEXT, 0))
    cases.same(one, "one more than three times", found=lambda: len(run(noted, WEEK, 36_001)[0]), expected=1)
    hourly = "ops.cost.unusual:main, hourly"
    cases.same(one, "the step", found=lambda: step("ops/cost/steps.yaml", "cost.unusual"), expected=hourly)

    two = "S-STORE-003-2"
    words = lambda number: f"{len(run(noted, WEEK, number)[0])} alerts, closed {noted.closed}"  # noqa: E731
    cases.same(two, "30,000", found=lambda: words(30_000), expected="0 alerts, closed ['requests:day']")
    cases.same(two, "three times", found=lambda: words(36_000), expected="0 alerts, closed ['requests:day']")
    none = ([], [], "no requests today", 0)
    cases.same(two, "nothing today yet", found=lambda: run(noted, [*WEEK, 90_000], None), expected=none)

    three = "S-STORE-003-3"
    unknown = ([], [], "the usual day is not known yet", 0)
    cases.same(three, "3 days", found=lambda: run(noted, WEEK[:2], 40_000), expected=unknown)
    cases.same(three, "6 days before", found=lambda: run(noted, WEEK[:6], 400_000), expected=unknown)
    few = lambda: f'{len(run(noted, [], 5)[0])} alerts, "{run(noted, [], 5)[2][-13:]}"'  # noqa: E731
    cases.same(three, "the first day", found=few, expected='0 alerts, "not known yet"')


def main() -> int:
    """Runs them; no alert goes out."""
    cases = Cases()
    records = stand_in("ops.runs.record", records=lambda *_: [])
    with alerts() as noted, records, stand_in("ops.cost.report", days=days):
        scenarios(cases, noted)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
