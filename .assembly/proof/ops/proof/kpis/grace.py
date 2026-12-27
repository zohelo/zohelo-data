"""Scenario check of KPI-014: a KPI that loses a condition gets 14 days.

Written by the architect before the code. The names of warehouse/kpi_rules/grace.py are agreed in
.assembly/agreed/warehouse/kpi_rules/grace.py. What the coder also has to know:

    grace()   before is {} for a KPI that was not published; then now counts as it is. A KPI that was published and is a
              draft now stays {"status": "published", "text": "will be hidden on 15 Jan: differs from the publisher",
              "failed": <as in now>, "since": <the day of the first failure>} on the days 0 to 13. since is today when
              before had no failed condition. The day in the text is since and 14 days, "15 Jan" without a 0 before a
              small number. From day 14 on now counts, with since today. When now is published, it counts and since is
              the one of before, or today when before had failed conditions.
              "held back" by the owner has no 14 days: now counts at once.
    status.py puts every answer of statuses() through grace(). reason is the reasons of the failed conditions, joined by
              " and ". Its main(), when the script decides, also writes "_control/state/kpi_status.json", from which the
              alerts are made: a list with {"source": "published", "table": "kpi:<kpi>", "state", "reason"} for every
              KPI
              that was published in FILE and is not any more ("failed", "hidden: differs from the publisher") and every
              one in its 14 days ("late", its text). A KPI hidden today is named on this one day.
"""

from __future__ import annotations

import contextlib
from datetime import date, timedelta
import importlib
import io
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.lists import kpi, lists, series
from ops.proof.small_files import bucket
from ops.proof.stand_in import stand_in

PROVES = ["warehouse/kpi_rules/grace.py", "warehouse/kpi_rules/status.py"]
FILE, STATE = "_control/kpi_status.json", "_control/state/kpi_status.json"
GOOD = {"status": "published", "text": "published", "failed": [], "since": "2026-12-01"}
DRAFT = {"status": "draft", "text": "draft: comparison", "failed": ["comparison"], "since": "2027-01-01"}
WHY = "differs from the publisher"


def later(before: dict[str, Any], now: dict[str, Any], today: str) -> dict[str, Any]:
    """The entry that counts."""
    return dict(importlib.import_module("warehouse.kpi_rules.grace").grace(before, now | {"since": today}, WHY, today))


def days(*bad: bool) -> tuple[dict[str, Any], list[Any]]:
    """The step on so many days from 1 January on; bad: the comparison fails on this day.
    The last file and the alerts."""
    root = lists(
        {"kpi": [kpi("a", status="published")], "kpi_measure": [series("a", "gus:a")]},
        {
            "warehouse/kpi_rules/held_back.yaml": {"decides": True, "held_back": {}},
            "warehouse/macros/value_range/gus.sql": "{% set bounds = [\n    ['a', '%', '0', '1e2'],\n] %}\n",
        },
    )
    result = {"now": "equal"}
    alerts = []
    with (
        bucket({FILE: {"a": GOOD}}) as held,
        stand_in("warehouse.kpi_rules.complete", missing=lambda *_: [], drafts=lambda *_: {}),
        stand_in(
            "warehouse.quality.publisher_check",
            kept=lambda _: {"result": result["now"]},
            good=lambda check: check["result"] == "equal",
        ),
        stand_in("ops.access.terms_for", terms_for=lambda *_, **__: {"key": "a"}),
        contextlib.redirect_stdout(io.StringIO()),
    ):
        module = importlib.import_module("warehouse.kpi_rules.status")
        with mock.patch.object(module, "ROOT", root):
            for number, wrong in enumerate(bad):
                result["now"] = "different" if wrong else "equal"
                module.main((date(2027, 1, 1) + timedelta(days=number)).isoformat())
                alerts.append([(entry["state"], entry["reason"]) for entry in held.json(STATE)])
        return held.json(FILE)["a"], alerts


def main() -> int:
    """All scenarios of KPI-014."""
    cases = Cases()
    warned = GOOD | {"text": f"will be hidden on 15 Jan: {WHY}", "failed": ["comparison"], "since": "2027-01-01"}

    def day_9() -> str:
        found = days(*[True] * 10)[0]
        return f'{found["status"]}, "{found["text"]}"'

    cases.same(
        "S-KPI-014-1",
        "day 9",
        found=day_9,
        expected='published, "will be hidden on 15 Jan: differs from the publisher"',
    )
    cases.same("S-KPI-014-1", "the first day", found=lambda: later(GOOD, DRAFT, "2027-01-01"), expected=warned)
    cases.same("S-KPI-014-1", "day 13", found=lambda: later(warned, DRAFT, "2027-01-14"), expected=warned)
    cases.same(
        "S-KPI-014-1",
        "the day in the text",
        found=lambda: later(GOOD, DRAFT, "2027-01-20")["text"],
        expected=f"will be hidden on 3 Feb: {WHY}",
    )

    def day_14() -> str:
        found, alerts = days(*[True] * 15)
        failed = [text for state, text in alerts[-1] if state == "failed"]
        return f"{found['status']}, {len(failed)} alert"

    cases.same("S-KPI-014-2", "day 14", found=day_14, expected="draft, 1 alert")
    cases.same(
        "S-KPI-014-2",
        "the alerts of day 13, 14 and 15",
        found=lambda: days(*[True] * 16)[1][-3:],
        expected=[[("late", f"will be hidden on 15 Jan: {WHY}")], [("failed", f"hidden: {WHY}")], []],
    )
    cases.same(
        "S-KPI-014-2",
        "the entry of day 14",
        found=lambda: later(warned, DRAFT, "2027-01-15"),
        expected=DRAFT | {"since": "2027-01-15"},
    )
    cases.same(
        "S-KPI-014-2",
        "a draft that was never published, and one held back by the owner",
        found=lambda: [
            later(before, now, "2027-01-02")["status"]
            for before, now in (({}, DRAFT), (DRAFT, DRAFT), (GOOD, DRAFT | {"failed": ["held back"]}))
        ],
        expected=["draft", "draft", "draft"],
    )

    def day_11() -> str:
        found, alerts = days(*[True] * 11, False)
        return (
            f"{found['status']}, {'no warning' if found['text'] == 'published' and not alerts[-1] else found['text']}"
        )

    cases.same("S-KPI-014-3", "good on day 11", found=day_11, expected="published, no warning")
    cases.same(
        "S-KPI-014-3",
        "a new failure later has 14 days of its own",
        found=lambda: days(*[True] * 11, False, True)[0]["text"],
        expected=f"will be hidden on 27 Jan: {WHY}",
    )
    cases.same(
        "S-KPI-014-3",
        "the entry when all is good",
        found=lambda: [later(before, GOOD, "2027-01-12")["since"] for before in (GOOD, warned)],
        expected=["2026-12-01", "2027-01-12"],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
