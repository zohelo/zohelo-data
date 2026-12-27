"""Scenario check of OPER-019: the days from the release of the publisher to our published value.

Written by the architect before the code. What the coder has to know:

    ops/runs/delay.py
    PROMISE = 95, DAYS = 8, FILE = "_control/delays.json"
    days(released: str, published: str) -> int      dates as "YYYY-MM-DD".
    month(releases: list[dict], not_measured: int, today: str) -> dict
        releases: {"kpi", "released", "file", "published"}, file and published "" while there is none. Gives {"percent",
        "late", "not_measured"}. A release that is not published counts as late once it is more than DAYS old on today,
        and is not counted before. A KPI with several releases counts once, with its slowest. percent: whole number,
        rounded down; None when nothing is counted. late: [{"kpi", "days", "step"}], the slowest first, then by name;
        days up to today when nothing is published. step is where most of the time went: "landing.extract" from the
        release to the file (also when there is no file, and when both took the same time), "gold.publish" from the file
        to the publishing.
    text(result: dict) -> list[str]
        "94 percent, promise 95", then one line "<kpi>: 11 days, gold.publish" for every late one, then
        "30 not measured"; the first line is "nothing released, promise 95" when percent is None.
    main(today: str = "")  today is the present day in UTC when it is not given. FILE in the bucket
        STORAGE_LAKEHOUSE_BUCKET_NAME keeps the releases of the last 400 days as the list above. The step
        adds every entry of ops.runs.releases.read() with a planned day up to today (one release is one kpi with one
        planned day; released is planned, file is real), fills file when it comes later, and fills published with the
        day of the end of the first good record (result "good") of the step gold.publish that ends on the day of the
        file or later: ops.runs.record.records(<oldest day it needs>). The entries of read() with the state "no date
        announced" are the ones not measured. It prints text() for the releases of the present month, and in the
        first 8 days of a month before it the text of the month before; the month is that of the day released.
    steps.yaml  runs.delay: {run: "ops.runs.delay:main", after: runs.releases}
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
from typing import Any

from ops.proof.cases import Cases
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in
from ops.proof.step_line import step_line

PROVES = ["ops/runs/delay.py", "ops/runs/steps.yaml"]
FILE = "_control/delays.json"


def delay() -> Any:
    """The module under proof."""
    return importlib.import_module("ops.runs.delay")


def release(kpi: str, released: str, file: str = "", published: str = "") -> dict[str, str]:
    """One release as FILE keeps it."""
    return {"kpi": kpi, "released": released, "file": file, "published": published}


def december() -> list[str]:
    """200 KPIs of which 188 are within 8 days: 7 wait for the file, 5 for the publishing."""
    releases = [release(f"good_{n:03}", "2026-12-01", "2026-12-02", "2026-12-09") for n in range(188)]
    releases += [release(f"file_{n}", "2026-12-01", "2026-12-10", "2026-12-11") for n in range(7)]
    releases += [release(f"build_{n}", "2026-12-01", "2026-12-02", "2026-12-12") for n in range(5)]
    return list(delay().text(delay().month(releases, 0, "2026-12-31")))


def named() -> str:
    """The result of December in the words of the issue."""
    lines = december()
    return f'"{lines[0]}", {len([line for line in lines if " days, " in line])} names'


def late(*releases: dict[str, str], today: str = "2026-12-31") -> Any:
    """Percent and late ones."""
    found = delay().month(list(releases), 0, today)
    return found["percent"], [(entry["kpi"], entry["days"], entry["step"]) for entry in found["late"]]


def step(today: str = "2026-12-27") -> tuple[Any, list[str]]:
    """The kept releases after a run, and what it printed. The records hold a failed publishing and two good ones."""

    def entry(kpi: str, planned: str, real: str, state: str) -> dict[str, str]:
        return {"kpi": kpi, "planned": planned, "real": real, "state": state}

    calendar = [
        entry("a", "2026-12-21", "2026-12-22", "arrived"),
        entry("b", "2026-12-15", "", "waiting 12 days"),
        entry("c", "", "", "no date announced"),
        entry("d", "2027-01-15", "", "planned"),
        entry("e", "2026-11-28", "2026-12-24", "arrived"),
    ]
    runs = [("gold.publish", "2026-12-23", "failed"), ("bronze.load", "2026-12-24", "good")]
    runs += [("gold.publish", day, "good") for day in ("2026-12-20", "2026-12-25", "2026-12-26")]
    records = [{"step": name, "end": f"{day}T10:00:00Z", "result": result} for name, day, result in runs]
    before = [
        release("e", "2026-11-28"),
        release("f", "2025-10-01", "2025-10-02", "2025-10-03"),
        release("g", "2026-12-01", "2026-12-02", "2026-12-04"),
    ]
    printed = io.StringIO()
    with (
        Memory({FILE: before}) as memory,
        stand_in("ops.runs.releases", read=lambda: calendar),
        stand_in("ops.runs.record", records=lambda since: records),
        redirect_stdout(printed),
    ):
        delay().main(today)
        kept = sorted(
            " ".join(row[name] for name in ("kpi", "released", "file", "published")) for row in memory.json(FILE)
        )
    return kept, printed.getvalue().splitlines()


def main() -> int:
    """All scenarios of OPER-019."""
    cases = Cases()
    cases.same(
        "S-OPER-019-1",
        "21 and 25 December",
        found=lambda: f"{delay().days('2026-12-21', '2026-12-25')} days",
        expected="4 days",
    )
    cases.same(
        "S-OPER-019-1",
        "the step keeps every release with its file and the first good publishing after it",
        found=lambda: step()[0],
        expected=[
            "a 2026-12-21 2026-12-22 2026-12-25",
            "b 2026-12-15  ",
            "e 2026-11-28 2026-12-24 2026-12-25",
            "g 2026-12-01 2026-12-02 2026-12-04",
        ],
    )
    cases.same(
        "S-OPER-019-1",
        "it runs after the calendar",
        found=lambda: step_line("ops/runs/steps.yaml", "runs.delay"),
        expected="ops.runs.delay:main, after: runs.releases",
    )
    cases.same("S-OPER-019-2", "188 of 200", found=named, expected='"94 percent, promise 95", 12 names')
    cases.same(
        "S-OPER-019-2",
        "the late ones with their step, the slowest first",
        found=lambda: december()[1:7],
        expected=[*(f"build_{n}: 11 days, gold.publish" for n in range(5)), "file_0: 10 days, landing.extract"],
    )
    cases.same(
        "S-OPER-019-2",
        "8 days are in time, 9 are late; rounded down; the slowest release counts",
        found=lambda: late(
            release("a", "2026-12-01", "2026-12-01", "2026-12-09"),
            release("b", "2026-12-01", "2026-12-01", "2026-12-02"),
            release("b", "2026-12-10", "2026-12-10", "2026-12-19"),
            release("c", "2026-12-01", "2026-12-01", "2026-12-01"),
        ),
        expected=(66, [("b", 9, "gold.publish")]),
    )
    cases.same(
        "S-OPER-019-2",
        "not published: late after 8 days, before that not counted",
        found=lambda: late(release("a", "2026-12-22"), release("b", "2026-12-23")),
        expected=(0, [("a", 9, "landing.extract")]),
    )
    cases.same(
        "S-OPER-019-2",
        "the step prints the month",
        found=lambda: step()[1],
        expected=["66 percent, promise 95", "b: 12 days, landing.extract", "1 not measured"],
    )
    cases.same(
        "S-OPER-019-2",
        "when the month has ended, it stands there once more",
        found=lambda: step("2027-01-02")[1],
        expected=[
            "66 percent, promise 95",
            "b: 18 days, landing.extract",
            "1 not measured",
            "nothing released, promise 95",
            "1 not measured",
        ],
    )
    cases.same(
        "S-OPER-019-3",
        "30 without a date",
        found=lambda: f'"{delay().text(delay().month([], 30, "2026-12-31"))[-1]}"',
        expected='"30 not measured"',
    )
    cases.same(
        "S-OPER-019-3",
        "they do not change the percentage",
        found=lambda: delay().month([release("a", "2026-12-01", "2026-12-01", "2026-12-02")], 30, "2026-12-31"),
        expected={"percent": 100, "late": [], "not_measured": 30},
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
